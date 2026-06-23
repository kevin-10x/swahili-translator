const inputText = document.getElementById('inputText');
const outputText = document.getElementById('outputText');
const translateBtn = document.getElementById('translateBtn');
const voiceBtn = document.getElementById('voiceBtn');
const speakBtn = document.getElementById('speakBtn');
const copyBtn = document.getElementById('copyBtn');
const favoriteBtn = document.getElementById('favoriteBtn');
const fileInput = document.getElementById('fileInput');
const uploadBtn = document.getElementById('uploadBtn');
const historyList = document.getElementById('historyList');
const clearHistoryBtn = document.getElementById('clearHistoryBtn');
const statusMessage = document.getElementById('statusMessage');
const themeToggle = document.getElementById('themeToggle');

const HISTORY_KEY = 'swahiliTranslatorHistory';
let translationHistory = [];
let recognition = null;
let isTranslatorPage = inputText !== null;

function initSpeechRecognition() {
    if (!voiceBtn) return;

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        voiceBtn.disabled = true;
        voiceBtn.title = 'Speech recognition is not supported in this browser.';
        return;
    }

    recognition = new SpeechRecognition();
    recognition.lang = 'en-US';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        if (inputText) inputText.value = transcript;
        setStatus('Voice input captured.');
    };

    recognition.onerror = (event) => {
        setStatus(`Voice input error: ${event.error}`, true);
    };

    recognition.onend = () => {
        setStatus('Voice input ended.');
    };
}

function startVoiceInput() {
    if (!recognition) {
        setStatus('Speech recognition is not available.', true);
        return;
    }

    try {
        recognition.start();
        setStatus('Listening for speech...');
    } catch (error) {
        setStatus('Unable to start voice input.', true);
    }
}

async function translateDocument() {
    if (!fileInput || !fileInput.files[0]) {
        setStatus('Select a PDF or image before uploading.', true);
        return;
    }

    const file = fileInput.files[0];
    const formData = new FormData();
    formData.append('file', file);

    setStatus('Uploading document...');
    if (uploadBtn) uploadBtn.disabled = true;

    try {
        const response = await fetch('/translate-file', {
            method: 'POST',
            body: formData
        });

        const data = await response.json();
        if (!response.ok) {
            setStatus(data.error || 'Document translation failed.', true);
            return;
        }

        if (outputText) outputText.value = data.translatedText || '';
        if (data.sourceText && inputText) {
            inputText.value = data.sourceText;
        }

        saveHistory(data.sourceText || file.name, data.translatedText || '');
        setStatus('Document translated successfully.');
    } catch (error) {
        setStatus('Document translation request failed.', true);
        console.error(error);
    } finally {
        if (uploadBtn) uploadBtn.disabled = false;
    }
}

function setStatus(message, isError = false) {
    if (!statusMessage) return;
    statusMessage.textContent = message;
    statusMessage.style.color = isError ? '#e11d48' : '';
}

function loadHistory() {
    if (!historyList) return;
    const stored = localStorage.getItem(HISTORY_KEY);
    translationHistory = stored ? JSON.parse(stored) : [];
    renderHistory();
}

function saveHistory(original, translated) {
    if (!original || !translated) return;
    translationHistory.unshift({ original, translated, createdAt: new Date().toLocaleString() });
    translationHistory = translationHistory.slice(0, 10);
    localStorage.setItem(HISTORY_KEY, JSON.stringify(translationHistory));
    renderHistory();
}

function renderHistory() {
    if (!historyList) return;
    historyList.innerHTML = '';
    if (!translationHistory.length) {
        historyList.innerHTML = '<li>No translations yet.</li>';
        return;
    }

    translationHistory.forEach(item => {
        const li = document.createElement('li');
        li.innerHTML = `<strong>Source:</strong> ${escapeHtml(item.original)}<br><strong>Swahili:</strong> ${escapeHtml(item.translated)}<br><small>${item.createdAt}</small>`;
        historyList.appendChild(li);
    });
}

function escapeHtml(text) {
    const element = document.createElement('div');
    element.textContent = text;
    return element.innerHTML;
}

async function translateText() {
    if (!inputText || !outputText) return;

    const text = inputText.value.trim();
    if (!text) {
        setStatus('Please enter text before translating.', true);
        return;
    }

    setStatus('Translating...', false);
    if (translateBtn) translateBtn.disabled = true;

    try {
        const response = await fetch('/translate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text })
        });

        const data = await response.json();
        if (!response.ok) {
            setStatus(data.error || 'Translation failed. Please try again.', true);
            return;
        }

        outputText.value = data.translatedText || '';
        saveHistory(text, data.translatedText || '');
        setStatus('Translation completed.');
    } catch (error) {
        setStatus('Unable to call the translation service.', true);
        console.error(error);
    } finally {
        if (translateBtn) translateBtn.disabled = false;
    }
}

function speakTranslation() {
    if (!outputText) return;

    const text = outputText.value.trim();
    if (!text) {
        setStatus('No translated text to speak.', true);
        return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'sw-KE';
    speechSynthesis.speak(utterance);
    setStatus('Speaking Swahili output.');
}

function copyTranslation() {
    if (!outputText) return;

    const text = outputText.value.trim();
    if (!text) {
        setStatus('Nothing to copy.', true);
        return;
    }

    navigator.clipboard.writeText(text)
        .then(() => setStatus('Copied translation to clipboard.'))
        .catch(() => setStatus('Copy failed. Please try again.', true));
}

function clearHistory() {
    if (!historyList) return;

    translationHistory = [];
    localStorage.removeItem(HISTORY_KEY);
    renderHistory();
    setStatus('History cleared.');
}

async function saveFavorite() {
    if (!inputText || !outputText) return;

    const original = inputText.value.trim();
    const translated = outputText.value.trim();

    if (!original || !translated) {
        setStatus('Translate text first before saving as favorite.', true);
        return;
    }

    try {
        const response = await fetch('/favorite', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ original, translated })
        });

        const data = await response.json();
        if (!response.ok) {
            setStatus(data.error || 'Could not save favorite.', true);
            return;
        }

        setStatus(data.isFavorite ? '❤️ Saved to favorites!' : 'Removed from favorites.');
        if (favoriteBtn) {
            favoriteBtn.textContent = data.isFavorite ? '❤️ Saved' : '❤️ Save';
        }
    } catch (error) {
        setStatus('Failed to save favorite.', true);
        console.error(error);
    }
}

function toggleTheme() {
    if (!themeToggle) return;

    const currentTheme = document.documentElement.getAttribute('data-theme');
    const nextTheme = currentTheme === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', nextTheme);
    themeToggle.textContent = nextTheme === 'dark' ? 'Light mode' : 'Dark mode';
    localStorage.setItem('swahiliTranslatorTheme', nextTheme);
}

function restoreTheme() {
    const storedTheme = localStorage.getItem('swahiliTranslatorTheme');
    if (storedTheme) {
        document.documentElement.setAttribute('data-theme', storedTheme);
        if (themeToggle) {
            themeToggle.textContent = storedTheme === 'dark' ? 'Light mode' : 'Dark mode';
        }
    }
}

if (isTranslatorPage) {
    if (translateBtn) translateBtn.addEventListener('click', translateText);
    if (voiceBtn) voiceBtn.addEventListener('click', startVoiceInput);
    if (speakBtn) speakBtn.addEventListener('click', speakTranslation);
    if (copyBtn) copyBtn.addEventListener('click', copyTranslation);
    if (favoriteBtn) favoriteBtn.addEventListener('click', saveFavorite);
    if (uploadBtn) uploadBtn.addEventListener('click', translateDocument);
    if (clearHistoryBtn) clearHistoryBtn.addEventListener('click', clearHistory);
}

if (themeToggle) {
    themeToggle.addEventListener('click', toggleTheme);
}

window.addEventListener('DOMContentLoaded', () => {
    if (isTranslatorPage) {
        loadHistory();
        initSpeechRecognition();
    }
    restoreTheme();
});
