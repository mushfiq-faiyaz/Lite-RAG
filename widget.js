(function() {
    // ==========================================
    // CONFIGURATION
    // ==========================================
    const API_URL = "http://127.0.0.1:8000/chat/stream"; // Change to your Render URL when deploying
    const AUTH_TOKEN = "my_secret_token_123";
    const CLIENT_NAME = "Pall Mall Dental";
    const PRIMARY_COLOR = "#2563eb"; 
    
    const IS_DEMO = true; 
    const TERMS_URL = "https://your-terms-link.com"; 

    let conversationHistory = [];

    const iconChat = `<svg viewBox="0 0 24 24" fill="white"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/></svg>`;
    const iconClose = `<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>`;

    const style = document.createElement('style');
    style.innerHTML = `
        #lr-widget-container * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        
        /* Premium Chat Button */
        #lr-chat-btn {
            position: fixed; bottom: 24px; right: 24px; width: 60px; height: 60px;
            background: ${PRIMARY_COLOR}; border-radius: 50%; border: none; cursor: pointer;
            box-shadow: 0 8px 24px rgba(37, 99, 235, 0.3); display: flex; align-items: center; justify-content: center;
            transition: transform 0.25s cubic-bezier(0.2, 0.8, 0.2, 1), box-shadow 0.25s; 
            z-index: 999999;
        }
        #lr-chat-btn:hover { transform: scale(1.05) translateY(-2px); box-shadow: 0 12px 28px rgba(37, 99, 235, 0.4); }
        #lr-chat-btn svg { width: 28px; height: 28px; transition: transform 0.2s; }
        #lr-chat-btn.lr-active svg { transform: rotate(90deg); }

        /* Premium Chat Window */
        #lr-chat-window {
            position: fixed; bottom: 95px; right: 24px; width: 380px; height: 600px;
            max-height: calc(100vh - 120px); background: #ffffff; border-radius: 18px; 
            box-shadow: 0 12px 48px rgba(0,0,0,0.15), 0 4px 12px rgba(0,0,0,0.08);
            display: none; flex-direction: column; overflow: hidden; border: 1px solid rgba(0,0,0,0.05);
            z-index: 999999; transform-origin: bottom right;
        }
        
        #lr-chat-window.lr-open { display: flex; animation: lr-popIn 0.3s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards; }
        @keyframes lr-popIn { 
            0% { opacity: 0; transform: scale(0.95) translateY(15px); } 
            100% { opacity: 1; transform: scale(1) translateY(0); } 
        }

        /* Header */
        #lr-header {
            background: ${PRIMARY_COLOR}; color: white; padding: 18px 20px; font-weight: 600;
            display: flex; justify-content: space-between; align-items: center; font-size: 16px;
            border-bottom: 1px solid rgba(0,0,0,0.1); box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }
        #lr-close { background: none; border: none; color: white; font-size: 24px; cursor: pointer; opacity: 0.8; transition: opacity 0.2s; }
        #lr-close:hover { opacity: 1; }

        /* Legal Overlay */
        #lr-legal-overlay {
            position: absolute; top: 0; left: 0; width: 100%; height: 100%;
            background: rgba(255, 255, 255, 0.98); display: flex; flex-direction: column; align-items: center; justify-content: center;
            padding: 30px; text-align: center; z-index: 10; backdrop-filter: blur(4px);
        }
        #lr-legal-overlay.hidden { display: none; }
        .lr-legal-title { font-size: 20px; font-weight: 700; margin-bottom: 12px; color: #1f2937; }
        .lr-legal-text { font-size: 13px; color: #4b5563; margin-bottom: 24px; line-height: 1.6; }
        
        .lr-demo-warning {
            font-size: 11px; color: #b45309; background: #fef3c7; padding: 8px 12px; 
            border-radius: 6px; margin-bottom: 16px; font-weight: 600; display: none; width: 100%;
        }
        
        #lr-agree-btn {
            background: ${PRIMARY_COLOR}; color: white; border: none; padding: 14px 20px;
            border-radius: 10px; font-weight: 600; font-size: 15px; cursor: pointer; width: 100%; margin-bottom: 16px;
            transition: background 0.2s;
        }
        #lr-agree-btn:hover { filter: brightness(0.9); }
        
        .lr-terms-link { font-size: 12px; color: #6b7280; }
        .lr-terms-link a { color: #6b7280; text-decoration: underline; }

        /* Messages Area */
        #lr-messages {
            flex: 1; padding: 20px; overflow-y: auto; display: flex; flex-direction: column; gap: 16px; background: #f9fafb;
            scrollbar-width: thin; scrollbar-color: #cbd5e1 transparent;
        }
        #lr-messages::-webkit-scrollbar { width: 6px; }
        #lr-messages::-webkit-scrollbar-thumb { background-color: #cbd5e1; border-radius: 10px; }

        /* Message Bubbles */
        .lr-msg { max-width: 88%; padding: 12px 16px; border-radius: 18px; font-size: 14.5px; line-height: 1.5; word-wrap: break-word; animation: lr-msgIn 0.2s ease-out; }
        @keyframes lr-msgIn { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }
        
        .lr-msg.user { background: ${PRIMARY_COLOR}; color: white; align-self: flex-end; border-bottom-right-radius: 4px; box-shadow: 0 2px 8px rgba(37, 99, 235, 0.2); }
        .lr-msg.bot { background: white; color: #1f2937; align-self: flex-start; border-bottom-left-radius: 4px; border: 1px solid #e5e7eb; box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
        
        .lr-msg.bot ul { margin: 8px 0; padding-left: 20px; }
        .lr-msg.bot li { margin-bottom: 6px; }

        .lr-sources { font-size: 11.5px; color: #6b7280; margin-top: 10px; padding-top: 10px; border-top: 1px dashed #e5e7eb; }
        .lr-sources strong { color: #4b5563; }

        /* Input Area */
        #lr-input-area { padding: 16px; background: white; border-top: 1px solid #e5e7eb; display: flex; gap: 10px; }
        #lr-input { flex: 1; padding: 12px 18px; border: 1px solid #d1d5db; border-radius: 24px; outline: none; font-size: 15px; transition: border 0.2s; background: #f9fafb; color: #1f2937; }
        #lr-input:focus { border-color: ${PRIMARY_COLOR}; background: white; }
        #lr-send { background: ${PRIMARY_COLOR}; color: white; border: none; border-radius: 24px; padding: 0 20px; cursor: pointer; font-weight: 600; transition: transform 0.1s, filter 0.2s; display: flex; align-items: center; justify-content: center; }
        #lr-send:hover { filter: brightness(0.9); }
        #lr-send:active { transform: scale(0.96); }
        #lr-send:disabled { opacity: 0.5; cursor: not-allowed; }

        /* Modern 3-Dot Typing Indicator */
        .lr-typing { display: flex; gap: 5px; padding: 16px; background: white; border-radius: 18px; border: 1px solid #e5e7eb; align-self: flex-start; align-items: center; height: 48px; box-shadow: 0 2px 8px rgba(0,0,0,0.03); }
        .lr-typing span { width: 6px; height: 6px; background: #9ca3af; border-radius: 50%; animation: lr-bounce 1.4s infinite ease-in-out both; }
        .lr-typing span:nth-child(1) { animation-delay: -0.32s; }
        .lr-typing span:nth-child(2) { animation-delay: -0.16s; }
        @keyframes lr-bounce { 0%, 80%, 100% { transform: scale(0); opacity: 0.5; } 40% { transform: scale(1); opacity: 1; } }

        /* Footer Branding */
        #lr-branding {
            text-align: center; font-size: 11px; color: #9ca3af; padding: 10px; background: white;
            border-top: 1px solid #f3f4f6; letter-spacing: 0.3px; line-height: 1.5;
        }
        .lr-brand-text {
            font-weight: 700; color: ${PRIMARY_COLOR}; display: inline-block;
            animation: lr-pulse-glow 2.5s infinite; cursor: pointer; text-decoration: none;
        }
        @keyframes lr-pulse-glow {
            0% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
            50% { transform: scale(1.05); text-shadow: 0 0 10px rgba(37, 99, 235, 0.3); }
            100% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
        }
    `;
    document.head.appendChild(style);

    const container = document.createElement('div');
    container.id = "lr-widget-container";
    container.innerHTML = `
        <button id="lr-chat-btn" aria-label="Open Chat">
            ${iconChat}
        </button>
        <div id="lr-chat-window">
            <div id="lr-header">
                <span>${CLIENT_NAME}</span>
                <button id="lr-close">&times;</button>
            </div>
            
            <div id="lr-legal-overlay">
                <div class="lr-legal-title">Before we start</div>
                <div class="lr-demo-warning" id="lr-demo-warning">
                    Unofficial demo prepared by RanFie from the clinic's public website.
                </div>
                <div class="lr-legal-text">
                    This is an AI assistant, not medical advice. Answers may be incomplete, so please confirm important information with the clinic directly. <strong>In an emergency, call 999.</strong>
                </div>
                <button id="lr-agree-btn">I Agree</button>
                <div class="lr-terms-link"><a href="${TERMS_URL}" target="_blank">Terms of Service</a></div>
            </div>

            <div id="lr-messages">
                <div class="lr-msg bot">Hi! How can I help you today?</div>
            </div>
            <div id="lr-input-area">
                <input type="text" id="lr-input" placeholder="Type your message...">
                <button id="lr-send">Send</button>
            </div>
            
            <div id="lr-branding">
                AI assistant, not medical advice. Emergency? Call 999.<br>
                Powered by <a href="https://ranfie.com" target="_blank" class="lr-brand-text">RanFie</a>
            </div>
        </div>
    `;
    document.body.appendChild(container);

    const btn = document.getElementById('lr-chat-btn');
    const win = document.getElementById('lr-chat-window');
    const closeBtn = document.getElementById('lr-close');
    const input = document.getElementById('lr-input');
    const sendBtn = document.getElementById('lr-send');
    const messages = document.getElementById('lr-messages');
    const legalOverlay = document.getElementById('lr-legal-overlay');
    const agreeBtn = document.getElementById('lr-agree-btn');
    const demoWarning = document.getElementById('lr-demo-warning');

    let isOpen = false;

    if (IS_DEMO) demoWarning.style.display = "block";
    if (localStorage.getItem("ranfie_agreed") === "true") legalOverlay.classList.add("hidden");

    agreeBtn.onclick = () => {
        localStorage.setItem("ranfie_agreed", "true");
        legalOverlay.classList.add("hidden");
        input.focus();
    };

    function openChat() {
        isOpen = true;
        win.classList.add('lr-open');
        btn.innerHTML = iconClose;
        btn.classList.add('lr-active');
        if (window.innerWidth > 768) input.focus(); // Desktop only focus
    }

    function closeChat() {
        isOpen = false;
        win.classList.remove('lr-open');
        btn.innerHTML = iconChat;
        btn.classList.remove('lr-active');
    }

    btn.onclick = (e) => { 
        e.stopPropagation(); 
        if (isOpen) { closeChat(); } else { openChat(); }
    };
    
    closeBtn.onclick = closeChat;

    document.addEventListener('click', (e) => {
        if (isOpen && !win.contains(e.target) && !btn.contains(e.target)) {
            closeChat();
        }
    });
    win.addEventListener('click', (e) => e.stopPropagation()); 

    input.addEventListener('keypress', (e) => { if (e.key === 'Enter') sendMessage(); });
    sendBtn.onclick = sendMessage;

    function formatText(text) {
        let html = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        html = html.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
        html = html.replace(/\*(.*?)\*/g, "<em>$1</em>");
        html = html.replace(/^\s*[-*]\s+(.*)$/gm, "<li>$1</li>");
        html = html.replace(/(<li>.*<\/li>)/s, "<ul>$1</ul>");
        html = html.replace(/\n/g, "<br>");
        html = html.replace(/<br><ul>/g, "<ul>").replace(/<\/ul><br>/g, "</ul>");
        html = html.replace(/<li><\/li>/g, ""); 
        html = html.replace(/<br><li>/g, "<li>").replace(/<\/li><br>/g, "</li>"); 
        return html;
    }

    async function sendMessage() {
        const text = input.value.trim();
        if (!text) return;

        messages.innerHTML += `<div class="lr-msg user">${text}</div>`;
        input.value = "";
        messages.scrollTop = messages.scrollHeight;

        const botDiv = document.createElement('div');
        botDiv.className = 'lr-msg bot';
        botDiv.innerHTML = '<div class="lr-typing"><span></span><span></span><span></span></div>';
        messages.appendChild(botDiv);
        messages.scrollTop = messages.scrollHeight;

        input.disabled = true;
        sendBtn.disabled = true;

        let accumulatedText = "";
        let currentSources = [];
        let isFirstChunk = true;
        let textQueue = []; 
        let isTyping = false;

        function typeWriter() {
            if (textQueue.length === 0) {
                isTyping = false;
                if (currentSources.length > 0) {
                    botDiv.innerHTML += `<div class="lr-sources"><strong>Sources:</strong><br>${currentSources.join("<br>")}</div>`;
                }
                return;
            }
            isTyping = true;
            const char = textQueue.shift();
            accumulatedText += char;
            botDiv.innerHTML = formatText(accumulatedText);
            messages.scrollTop = messages.scrollHeight;
            setTimeout(typeWriter, 15);
        }

        try {
            const res = await fetch(API_URL, {
                method: 'POST',
                headers: { 
                    'Content-Type': 'application/json',
                    'X-Auth-Token': AUTH_TOKEN
                },
                body: JSON.stringify({ message: text, history: conversationHistory })
            });

            const reader = res.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let buffer = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                
                buffer += decoder.decode(value, { stream: true });
                const parts = buffer.split("\n\n");
                buffer = parts.pop(); 

                for (const part of parts) {
                    if (!part.startsWith("data: ")) continue;
                    const dataString = part.slice(6).trim();
                    if (!dataString) continue;
                    
                    const event = JSON.parse(dataString);
                    if (event.type === "sources") {
                        currentSources = event.data;
                    } else if (event.type === "token") {
                        if (isFirstChunk) {
                            botDiv.innerHTML = ""; 
                            isFirstChunk = false;
                        }
                        for (let i = 0; i < event.data.length; i++) {
                            textQueue.push(event.data[i]);
                        }
                        if (!isTyping) typeWriter();
                    }
                }
            }

            const waitForTyping = setInterval(() => {
                if (!isTyping && textQueue.length === 0) {
                    clearInterval(waitForTyping);
                    conversationHistory.push({ role: "user", content: text });
                    conversationHistory.push({ role: "assistant", content: accumulatedText });
                    if (conversationHistory.length > 6) conversationHistory = conversationHistory.slice(-6);
                    
                    input.disabled = false;
                    sendBtn.disabled = false;
                    // NO input.focus() here - this fixes the mobile keyboard issue!
                }
            }, 100);

        } catch (error) {
            botDiv.innerHTML = "Sorry, I am having trouble connecting right now.";
            input.disabled = false;
            sendBtn.disabled = false;
        }
    }
})();