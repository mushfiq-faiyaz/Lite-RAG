(function() {
    // ==========================================
    // CONFIGURATION
    // ==========================================
    const API_URL = "https://lite-rag.onrender.com/"; // Change to your Render URL when deploying
    const AUTH_TOKEN = "my_secret_token_123";
    const CLIENT_NAME = "Pall Mall Dental";
    const PRIMARY_COLOR = "#2563eb"; 
    
    const IS_DEMO = true; 
    const TERMS_URL = "https://your-terms-link.com"; 

    let conversationHistory = [];

    const iconChat = `<svg viewBox="0 0 24 24" fill="white"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/></svg>`;
    const iconClose = `<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round"><path d="M18 6L6 18M6 6l12 12"/></svg>`;
    const iconSend = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="width:16px;height:16px;"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>`;

    const style = document.createElement('style');
    style.innerHTML = `
        /* MacOS Typography */
        #lr-widget-container * { 
            box-sizing: border-box; 
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif; 
            -webkit-font-smoothing: antialiased;
        }
        
        /* Premium Floating Action Button (SMALLER) */
        #lr-chat-btn {
            position: fixed; bottom: 20px; right: 20px; width: 48px; height: 48px;
            background: ${PRIMARY_COLOR}; border-radius: 50%; border: none; cursor: pointer;
            box-shadow: 0 8px 24px rgba(37, 99, 235, 0.3), inset 0 -2px 4px rgba(0,0,0,0.1); 
            display: flex; align-items: center; justify-content: center;
            transition: transform 0.3s cubic-bezier(0.2, 0.8, 0.2, 1), box-shadow 0.3s; 
            z-index: 999999;
        }
        #lr-chat-btn:hover { transform: scale(1.06) translateY(-2px); box-shadow: 0 12px 28px rgba(37, 99, 235, 0.4); }
        #lr-chat-btn svg { width: 20px; height: 20px; transition: transform 0.3s ease; }
        #lr-chat-btn.lr-active svg { transform: rotate(90deg); }

        /* MacOS Frosted Glass Chat Window */
        #lr-chat-window {
            position: fixed; bottom: 80px; right: 24px; width: 370px; height: 580px;
            max-height: calc(100vh - 110px); 
            background: rgba(255, 255, 255, 0.95); 
            backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
            border-radius: 18px; 
            box-shadow: 0 24px 48px -12px rgba(0,0,0,0.15), 0 0 0 1px rgba(0,0,0,0.05);
            display: none; flex-direction: column; overflow: hidden; 
            z-index: 999999; transform-origin: bottom right;
        }
        
        #lr-chat-window.lr-open { display: flex; animation: lr-popIn 0.4s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards; }
        @keyframes lr-popIn { 
            0% { opacity: 0; transform: scale(0.92) translateY(20px); } 
            100% { opacity: 1; transform: scale(1) translateY(0); } 
        }

        /* Solid Blue Header */
        #lr-header {
            background: ${PRIMARY_COLOR}; color: white; padding: 14px 16px; font-weight: 600;
            display: flex; justify-content: space-between; align-items: center; font-size: 15px;
            border-bottom: none;
        }
        #lr-close { background: rgba(255,255,255,0.2); border: none; border-radius: 50%; width: 24px; height: 24px; display: flex; align-items: center; justify-content: center; color: white; font-size: 14px; cursor: pointer; transition: all 0.2s; }
        #lr-close:hover { background: rgba(255,255,255,0.3); }

        /* Legal Overlay */
        #lr-legal-overlay {
            position: absolute; top: 0; left: 0; width: 100%; height: 100%;
            background: rgba(255, 255, 255, 0.95); backdrop-filter: blur(10px); 
            display: flex; flex-direction: column; align-items: center; justify-content: center;
            padding: 24px; text-align: center; z-index: 10;
        }
        #lr-legal-overlay.hidden { display: none; }
        .lr-legal-title { font-size: 18px; font-weight: 600; margin-bottom: 10px; color: #1d1d1f; }
        .lr-legal-text { font-size: 13px; color: #86868b; margin-bottom: 20px; line-height: 1.5; }
        
        .lr-demo-warning {
            font-size: 11px; color: #b45309; background: #fef3c7; padding: 6px 10px; 
            border-radius: 6px; margin-bottom: 12px; font-weight: 600; display: none; width: 100%;
        }
        
        #lr-agree-btn {
            background: ${PRIMARY_COLOR}; color: white; border: none; padding: 12px 20px;
            border-radius: 10px; font-weight: 600; font-size: 14px; cursor: pointer; width: 100%; margin-bottom: 12px;
            transition: background 0.2s;
        }
        #lr-agree-btn:hover { filter: brightness(0.9); }
        
        .lr-terms-link { font-size: 11px; color: #86868b; }
        .lr-terms-link a { color: #86868b; text-decoration: underline; }

        /* Messages Area */
        #lr-messages {
            flex: 1; padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; 
            scrollbar-width: thin; scrollbar-color: #d1d1d6 transparent;
        }
        #lr-messages::-webkit-scrollbar { width: 6px; }
        #lr-messages::-webkit-scrollbar-thumb { background-color: #d1d1d6; border-radius: 10px; }

        /* Tighter iMessage Style Bubbles */
        .lr-msg { 
            max-width: 85%; padding: 8px 12px; border-radius: 16px; font-size: 13.5px; line-height: 1.4; 
            word-wrap: break-word; animation: lr-msgIn 0.2s ease-out; white-space: pre-wrap; 
        }
        @keyframes lr-msgIn { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }
        
        .lr-msg.user { background: ${PRIMARY_COLOR}; color: white; align-self: flex-end; border-bottom-right-radius: 4px; box-shadow: 0 2px 8px rgba(37, 99, 235, 0.2); }
        .lr-msg.bot { background: #e9e9eb; color: #1d1d1f; align-self: flex-start; border-bottom-left-radius: 4px; border: none; }
        
        .lr-msg.bot ul { margin: 4px 0; padding-left: 16px; }
        .lr-msg.bot li { margin-bottom: 2px; }

        .lr-sources { font-size: 11px; color: #86868b; margin-top: 6px; padding-top: 6px; border-top: 1px solid rgba(0,0,0,0.08); }
        .lr-sources strong { color: #1d1d1f; }

        /* MacOS Input Area */
        #lr-input-area { padding: 12px; background: rgba(255, 255, 255, 0.8); border-top: 1px solid rgba(0,0,0,0.06); display: flex; align-items: center; gap: 8px; }
        #lr-input { 
            flex: 1; padding: 8px 12px; border: 1px solid rgba(0,0,0,0.1); border-radius: 20px; outline: none; 
            font-size: 13.5px; transition: all 0.2s; background: #f2f2f7; color: #1d1d1f; height: 34px;
        }
        #lr-input:focus { background: white; border-color: ${PRIMARY_COLOR}; box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.15); }
        
        /* Circular Send Button */
        #lr-send { 
            background: ${PRIMARY_COLOR}; color: white; border: none; border-radius: 50%; 
            width: 34px; height: 34px; cursor: pointer; display: flex; align-items: center; justify-content: center; 
            transition: transform 0.1s, filter 0.2s, opacity 0.2s; flex-shrink: 0;
        }
        #lr-send:hover { filter: brightness(0.9); }
        #lr-send:active { transform: scale(0.92); }
        #lr-send:disabled { opacity: 0.4; cursor: not-allowed; background: #86868b; }

        /* MICROSCOPIC 3-Dot Typing Indicator */
        .lr-typing { 
            display: inline-flex; gap: 3px; padding: 0; background: transparent; 
            align-items: center; height: 16px; vertical-align: middle; margin: 4px 0;
        }
        .lr-typing span { width: 4px; height: 4px; background: #86868b; border-radius: 50%; animation: lr-bounce 1.4s infinite ease-in-out both; }
        .lr-typing span:nth-child(1) { animation-delay: -0.32s; }
        .lr-typing span:nth-child(2) { animation-delay: -0.16s; }
        @keyframes lr-bounce { 0%, 80%, 100% { transform: scale(0); opacity: 0.5; } 40% { transform: scale(1); opacity: 1; } }

        /* Footer Branding & Disclaimers */
        #lr-branding {
            text-align: center; font-size: 10px; color: #86868b; padding: 8px; background: rgba(255, 255, 255, 0.8);
            border-top: 1px solid rgba(0,0,0,0.04); letter-spacing: 0.3px; line-height: 1.4;
        }
        .lr-warning-text {
            color: #d97706; font-weight: 600; display: block; margin-bottom: 2px;
        }
        .lr-brand-text {
            font-weight: 600; color: ${PRIMARY_COLOR}; display: inline-block;
            animation: lr-pulse-glow 2.5s infinite; cursor: pointer; text-decoration: none;
        }
        @keyframes lr-pulse-glow {
            0% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
            50% { transform: scale(1.05); text-shadow: 0 0 10px rgba(37, 99, 235, 0.3); }
            100% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
        }

        /* MOBILE RESPONSIVENESS FIXES */
        @media (max-width: 480px) {
            #lr-chat-window {
                width: calc(100vw - 24px);
                right: 12px;
                bottom: 75px; /* Slightly lower since button is smaller */
                height: calc(100dvh - 100px);
                max-height: none;
                border-radius: 16px;
            }
            #lr-chat-btn {
                width: 44px; height: 44px;
                bottom: 16px; right: 16px;
            }
            #lr-chat-btn svg { width: 18px; height: 18px; }
            #lr-input { font-size: 16px; }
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
                <button id="lr-send" aria-label="Send">${iconSend}</button>
            </div>
            
            <!-- UPDATED FOOTER WITH WARNING -->
            <div id="lr-branding">
                <span class="lr-warning-text">⚠️ Always confirm prices & details with the clinic.</span>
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
        if (window.innerWidth > 768) input.focus(); 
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
        
        const textSpan = document.createElement('span');
        textSpan.innerHTML = '<div class="lr-typing"><span></span><span></span><span></span></div>';
        
        const sourcesDiv = document.createElement('div');
        sourcesDiv.className = 'lr-sources';
        sourcesDiv.style.display = 'none';

        botDiv.appendChild(textSpan);
        botDiv.appendChild(sourcesDiv);
        messages.appendChild(botDiv);
        messages.scrollTop = messages.scrollHeight;

        input.disabled = true;
        sendBtn.disabled = true;

        let accumulatedText = "";
        let currentSources = [];
        let isFirstChunk = true;
        let textQueue = []; 
        let isTyping = false;
        
        // This prevents the race condition!
        let streamComplete = false; 

        function typeWriter() {
            if (textQueue.length === 0) {
                isTyping = false;
                if (streamComplete && currentSources.length > 0) {
                    sourcesDiv.innerHTML = `<strong>Sources:</strong><br>${currentSources.join("<br>")}`;
                    sourcesDiv.style.display = 'block';
                    
                    setTimeout(() => {
                        messages.scrollTop = messages.scrollHeight;
                    }, 50);
                }
                return;
            }
            isTyping = true;
            const char = textQueue.shift();
            accumulatedText += char;
            textSpan.innerHTML = formatText(accumulatedText); 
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
                if (done) {
                    streamComplete = true; // Stream is officially finished
                    break;
                }
                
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
                            textSpan.innerHTML = ""; 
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
                // Only finalize if the stream is COMPLETE and text queue is empty
                if (streamComplete && !isTyping && textQueue.length === 0) {
                    clearInterval(waitForTyping);
                    
                    if (accumulatedText.trim() === "") {
                        textSpan.innerHTML = "I don't have that information. Please contact the clinic.";
                    }

                    conversationHistory.push({ role: "user", content: text });
                    conversationHistory.push({ role: "assistant", content: accumulatedText });
                    if (conversationHistory.length > 6) conversationHistory = conversationHistory.slice(-6);
                    
                    input.disabled = false;
                    sendBtn.disabled = false;
                    
                    messages.scrollTop = messages.scrollHeight;
                }
            }, 100);

        } catch (error) {
            textSpan.innerHTML = "Sorry, I am having trouble connecting right now.";
            input.disabled = false;
            sendBtn.disabled = false;
        }
    }
})();