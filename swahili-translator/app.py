import os
from datetime import datetime

import requests
from flask import Flask, render_template, request, jsonify, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, current_user, login_required, login_user, logout_user
from flask_sqlalchemy import SQLAlchemy
from PIL import Image
from PyPDF2 import PdfReader
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

try:
    import pytesseract
except ImportError:
    pytesseract = None

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev-secret-key')
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///translator.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'warning'

LIBRETRANSLATE_URL = 'https://libretranslate.com/translate'
MYMEMORY_URL = 'https://api.mymemory.translated.net/get'
GOOGLE_TRANSLATE_URL = 'https://translate.googleapis.com/translate_a/element.js'
ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg'}

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), nullable=False, unique=True)
    email = db.Column(db.String(120), nullable=False, unique=True)
    password_hash = db.Column(db.String(128), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    translations = db.relationship('TranslationHistory', backref='user', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class TranslationHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    original_text = db.Column(db.Text, nullable=False)
    translated_text = db.Column(db.Text, nullable=False)
    source_language = db.Column(db.String(20), nullable=True)
    target_language = db.Column(db.String(20), nullable=False, default='sw')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    original_text = db.Column(db.Text, nullable=False)
    translated_text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

with app.app_context():
    db.create_all()

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def extract_text_from_file(file_storage):
    filename = secure_filename(file_storage.filename)
    extension = filename.rsplit('.', 1)[1].lower()

    if extension == 'pdf':
        reader = PdfReader(file_storage.stream)
        parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                parts.append(page_text)
        return '\n'.join(parts).strip()

    if extension in {'png', 'jpg', 'jpeg'}:
        if pytesseract is None:
            raise RuntimeError('OCR support is not installed on the server.')
        image = Image.open(file_storage.stream)
        return pytesseract.image_to_string(image).strip()

    raise ValueError('Unsupported file type.')

def save_translation(original, translated, source_language=None, target_language='sw'):
    if current_user.is_authenticated:
        translation = TranslationHistory(
            user_id=current_user.id,
            original_text=original,
            translated_text=translated,
            source_language=source_language,
            target_language=target_language
        )
        db.session.add(translation)
        db.session.commit()

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'error')
            return redirect(url_for('register'))

        if User.query.filter((User.username == username) | (User.email == email)).first():
            flash('A user with that email or username already exists.', 'error')
            return redirect(url_for('register'))

        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash('Account created successfully.', 'success')
        return redirect(url_for('dashboard'))

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()

        if user is None or not user.check_password(password):
            flash('Invalid email or password.', 'error')
            return redirect(url_for('login'))

        login_user(user)
        flash('You are now logged in.', 'success')
        next_page = request.args.get('next')
        return redirect(next_page or url_for('dashboard'))

    return render_template('login.html')

@app.route('/logout')
def logout():
    logout_user()
    flash('You have been logged out.', 'success')
    return redirect(url_for('home'))

@app.route('/dashboard')
@login_required
def dashboard():
    translations = TranslationHistory.query.filter_by(user_id=current_user.id).order_by(TranslationHistory.created_at.desc()).limit(30).all()
    favorites = Favorite.query.filter_by(user_id=current_user.id).order_by(Favorite.created_at.desc()).all()
    return render_template('dashboard.html', translations=translations, favorites=favorites)

@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html', user=current_user)

@app.route('/favorite', methods=['POST'])
@login_required
def toggle_favorite():
    data = request.get_json(force=True)
    original = data.get('original', '').strip()
    translated = data.get('translated', '').strip()

    if not original or not translated:
        return jsonify({'error': 'Missing text.'}), 400

    existing = Favorite.query.filter_by(
        user_id=current_user.id,
        original_text=original,
        translated_text=translated
    ).first()

    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({'isFavorite': False})
    else:
        favorite = Favorite(
            user_id=current_user.id,
            original_text=original,
            translated_text=translated
        )
        db.session.add(favorite)
        db.session.commit()
        return jsonify({'isFavorite': True})

def translate_with_fallback(text):
    """Translate text using available APIs with fallback support"""
    if not text or len(text.strip()) == 0:
        return None
    
    try:
        # MyMemory API - simple, reliable, free
        params = {
            'q': text[:500],  # MyMemory has text length limits
            'langpair': 'en|sw'
        }
        response = requests.get(MYMEMORY_URL, params=params, timeout=10)
        response.raise_for_status()
        api_data = response.json()
        
        if api_data.get('responseStatus') == 200:
            translated = api_data.get('responseData', {}).get('translatedText', '')
            if translated and translated.lower() != 'null':
                return translated
    except Exception as e:
        print(f"MyMemory translation failed: {e}")
    
    return None

@app.route('/translate', methods=['POST'])
def translate():
    data = request.get_json(force=True)
    text = data.get('text', '').strip()
    if not text:
        return jsonify({'error': 'No text provided.'}), 400

    try:
        translated_text = translate_with_fallback(text)
        
        if not translated_text:
            return jsonify({'error': 'Translation unavailable. Please try again in a moment.'}), 502
        
        save_translation(text, translated_text)
        return jsonify({'translatedText': translated_text})
        
    except Exception as exc:
        return jsonify({'error': 'Translation service error.', 'details': str(exc)}), 502

@app.route('/translate-file', methods=['POST'])
def translate_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded.'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected.'}), 400

    if not allowed_file(file.filename):
        return jsonify({'error': 'Unsupported file type. Upload PDF or image.'}), 400

    try:
        extracted_text = extract_text_from_file(file)
        if not extracted_text:
            return jsonify({'error': 'Could not extract text from the file.'}), 400

        # Translate in chunks if text is too long
        max_chunk = 500
        translated_parts = []
        
        for i in range(0, len(extracted_text), max_chunk):
            chunk = extracted_text[i:i+max_chunk]
            translated_chunk = translate_with_fallback(chunk)
            if translated_chunk:
                translated_parts.append(translated_chunk)
            else:
                translated_parts.append(chunk)  # If translation fails, keep original
        
        translated_text = ' '.join(translated_parts)
        save_translation(extracted_text, translated_text)
        return jsonify({
            'translatedText': translated_text,
            'sourceText': extracted_text
        })
    except Exception as exc:
        return jsonify({'error': 'File translation failed.', 'details': str(exc)}), 500

if __name__ == '__main__':
    app.run(debug=True)
