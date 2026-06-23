// Chemistry Chatbot - Frontend JavaScript

const API_BASE = '';

let sessionId = null;
let course = null;
let timerInterval = null;
let timeRemaining = 300;
let predefinedQuestions = {}; // Store questions for lookup

// DOM Elements
const welcomeScreen = document.getElementById('welcome-screen');
const emailScreen = document.getElementById('email-screen');
const chatArea = document.getElementById('chat-area');
const inputArea = document.getElementById('input-area');
const messagesDiv = document.getElementById('messages');
const faqListDiv = document.getElementById('faq-list');
const userInput = document.getElementById('user-input');
const emailInput = document.getElementById('email-input');
const timerDisplay = document.getElementById('timer');
const promptSpan = document.getElementById('prompt');

// Initialize
document.addEventListener('DOMContentLoaded', () => {
    // Course button handlers
    document.querySelectorAll('.course-btn').forEach(btn => {
        btn.addEventListener('click', () => selectCourse(btn.dataset.course));
    });
    
    // Email input handler
    emailInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') {
            startSession(emailInput.value.trim() || null);
        }
    });
    
    // Chat input handler
    userInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && userInput.value.trim()) {
            sendMessage(userInput.value.trim());
            userInput.value = '';
            userInput.blur();
        }
    });
});

// Send button for mobile
function submitFromButton() {
    if (userInput.value.trim()) {
        sendMessage(userInput.value.trim());
        userInput.value = '';
        userInput.blur();
    }
}

// Select course
function selectCourse(selectedCourse) {
    course = selectedCourse;
    welcomeScreen.style.display = 'none';
    emailScreen.style.display = 'block';
    emailInput.focus();
}

// Start session
async function startSession(email) {
    try {
        const response = await fetch(`${API_BASE}/api/session/start`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ course, email })
        });
        
        const data = await response.json();
        sessionId = data.session_id;
        timeRemaining = data.time_remaining;
        
        // Update UI
        emailScreen.style.display = 'none';
        chatArea.style.display = 'block';
        inputArea.style.display = 'flex';
        const isMobile = window.innerWidth <= 480;
        promptSpan.textContent = isMobile ? `${course.toLowerCase()} % ` : `student@${course.toLowerCase()} ~ % `;
        
        // Show welcome message
        addMessage('system', `Session started for ${course}. You have 5 minutes.`);
        addMessage('info', 'Type a number to select a quick question, or type your own question.');
        
        // Display FAQ list
        displayFAQ(data.predefined_questions);
        
        // Start timer
        startTimer();
        
        // Focus input
        userInput.focus();
        
    } catch (error) {
        console.error('Error starting session:', error);
        addMessage('error', 'Failed to start session. Please refresh and try again.');
    }
}

// Display FAQ list
function displayFAQ(questions) {
    if (!questions || questions.length === 0) {
        faqListDiv.style.display = 'none';
        return;
    }
    
    // Store questions for lookup when user selects a number
    predefinedQuestions = {};
    questions.forEach(q => {
        predefinedQuestions[q.number.toString()] = q.question;
    });
    
    // Main FAQ list (shown initially at top)
    let html = '<div class="faq-header">Frequently Asked Questions</div>';
    questions.forEach(q => {
        html += `<div class="faq-item" onclick="sendMessage('${q.number}')">
            <span class="number">[${q.number}]</span> ${q.question}
        </div>`;
    });
    faqListDiv.innerHTML = html;
    
    // Also populate the popup FAQ
    const popupContent = document.getElementById('faq-popup-content');
    if (popupContent) {
        let popupHtml = '';
        questions.forEach(q => {
            popupHtml += `<div class="faq-item" onclick="selectFAQFromPopup('${q.number}')">
                <span class="number">[${q.number}]</span> ${q.question}
            </div>`;
        });
        popupContent.innerHTML = popupHtml;
    }
}

// Toggle FAQ popup
function toggleFAQPopup() {
    const popup = document.getElementById('faq-popup');
    if (popup) {
        popup.style.display = popup.style.display === 'none' ? 'block' : 'none';
    }
}

// Select FAQ from popup and send message
function selectFAQFromPopup(number) {
    toggleFAQPopup();
    userInput.blur();
    sendMessage(number);
}

// Send message
async function sendMessage(message) {
    if (!sessionId) return;
    
    // Hide main FAQ list after first message (popup button is always available)
    if (faqListDiv && faqListDiv.style.display !== 'none') {
        faqListDiv.style.display = 'none';
    }
    
    // Check if this is a predefined question number
    const questionText = predefinedQuestions[message.toString()];
    
    if (questionText) {
        // Show the question text so user knows what they asked
        addMessage('question', `Q${message}: ${questionText}`);
    } else {
        // Add user message for custom questions
        addMessage('user', message);
    }
    
    // Show loading
    const loadingId = addMessage('assistant', '<span class="loading">Thinking</span>');
    
    try {
        const response = await fetch(`${API_BASE}/api/chat`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ session_id: sessionId, message })
        });
        
        const data = await response.json();
        
        // Remove loading
        document.getElementById(loadingId)?.remove();
        
        if (data.session_expired) {
            showSessionExpired();
            return;
        }
        
        // Update timer
        timeRemaining = data.time_remaining;
        
        // Add response
        addMessage('assistant', data.response);
        
        // Scroll to bottom
        scrollToBottom();
        
    } catch (error) {
        console.error('Error sending message:', error);
        document.getElementById(loadingId)?.remove();
        addMessage('error', 'Failed to get response. Please try again.');
    }
}

// Add message to chat
function addMessage(type, content) {
    const id = 'msg-' + Date.now() + Math.random().toString(36).substr(2, 9);
    
    const messageDiv = document.createElement('div');
    messageDiv.id = id;
    messageDiv.className = `output ${type}`;
    
    let formattedContent = formatMessage(content);
    
    if (type === 'user') {
        formattedContent = `<span style="color: #4cd964;">❯</span> ${formattedContent}`;
    }
    
    messageDiv.innerHTML = formattedContent;
    messagesDiv.appendChild(messageDiv);
    
    scrollToBottom();
    return id;
}

// Timer functions
function startTimer() {
    updateTimerDisplay();
    timerInterval = setInterval(() => {
        timeRemaining--;
        updateTimerDisplay();
        
        if (timeRemaining <= 0) {
            clearInterval(timerInterval);
            showSessionExpired();
        }
    }, 1000);
}

function updateTimerDisplay() {
    const minutes = Math.floor(timeRemaining / 60);
    const seconds = timeRemaining % 60;
    timerDisplay.textContent = `${minutes}:${seconds.toString().padStart(2, '0')}`;
    
    if (timeRemaining <= 60) {
        timerDisplay.classList.add('warning');
    } else {
        timerDisplay.classList.remove('warning');
    }
}

// Session expired
function showSessionExpired() {
    clearInterval(timerInterval);
    sessionId = null;
    
    inputArea.style.display = 'none';
    faqListDiv.style.display = 'none';
    
    const expiredDiv = document.createElement('div');
    expiredDiv.className = 'session-expired';
    expiredDiv.innerHTML = `
        <div class="icon">⏰</div>
        <div class="output system">Session Expired</div>
        <div class="output info">Your 5-minute session has ended.</div>
        <button class="restart-btn" onclick="location.reload()">Start New Session</button>
    `;
    messagesDiv.appendChild(expiredDiv);
    scrollToBottom();
}

// Format message content with markdown tables, formulas, bold, code, lists
function formatMessage(content) {
    const lines = content.split('\n');
    const result = [];
    let i = 0;

    while (i < lines.length) {
        // Detect markdown table (line with pipes and a separator line with dashes)
        if (i + 1 < lines.length && lines[i].includes('|') && /^\|[\s\-:|]+\|$/.test(lines[i + 1].trim())) {
            const tableLines = [];
            let j = i;
            while (j < lines.length && lines[j].trim().startsWith('|') && lines[j].trim().endsWith('|')) {
                tableLines.push(lines[j]);
                j++;
            }
            if (tableLines.length >= 3) {
                result.push(buildTable(tableLines));
                i = j;
                continue;
            }
        }
        result.push(lines[i]);
        i++;
    }

    let formatted = result.join('\n');

    // Render $$...$$ LaTeX blocks with KaTeX
    if (typeof katex !== 'undefined') {
        formatted = formatted.replace(/\$\$([\s\S]*?)\$\$/g, (match, tex) => {
            try {
                return '<div class="math-block">' + katex.renderToString(tex.trim(), { displayMode: true, throwOnError: false }) + '</div>';
            } catch (e) {
                return match;
            }
        });
    }

    // Bold
    formatted = formatted.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
    // Inline code
    formatted = formatted.replace(/`(.*?)`/g, '<code>$1</code>');
    // Numbered lists
    formatted = formatted.replace(
        /^([1-9][0-9]?)\.\s/gm,
        '<span class="list-number">$1.</span> '
    );
    // Bullet points
    formatted = formatted.replace(
        /^([-•●►▸])\s/gm,
        '<span class="list-number">$1</span> '
    );

    return formatted;
}

// Build an HTML table from markdown pipe-table lines
function buildTable(lines) {
    const parseRow = line => line.split('|').slice(1, -1).map(c => c.trim());
    const headers = parseRow(lines[0]);
    const dataRows = lines.slice(2).map(parseRow);

    let html = '<div class="table-wrap"><table class="md-table"><thead><tr>';
    headers.forEach(h => {
        html += `<th>${h.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')}</th>`;
    });
    html += '</tr></thead><tbody>';

    dataRows.forEach(row => {
        const isDropped = row.some(c => /dropped/i.test(c));
        html += `<tr class="${isDropped ? 'row-dropped' : ''}">`;
        row.forEach(cell => {
            let c = cell.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
            if (/^dropped$/i.test(cell)) c = `<span class="status-dropped">${cell}</span>`;
            else if (/^kept$/i.test(cell)) c = `<span class="status-kept">${cell}</span>`;
            html += `<td>${c}</td>`;
        });
        html += '</tr>';
    });

    html += '</tbody></table></div>';
    return html;
}

// Utility
function scrollToBottom() {
    const terminal = document.getElementById('terminal');
    const lastMessage = messagesDiv.lastElementChild;
    if (lastMessage) {
        lastMessage.scrollIntoView({ behavior: 'smooth', block: 'end' });
    }
}

// Mobile keyboard handling - scroll input into view when focused
if ('visualViewport' in window) {
    window.visualViewport.addEventListener('resize', () => {
        document.querySelector('.terminal-input')?.scrollIntoView({ block: 'end' });
    });
}

userInput.addEventListener('focus', () => {
    setTimeout(() => {
        scrollToBottom();
        userInput.scrollIntoView({ block: 'end', behavior: 'smooth' });
    }, 300);
});
