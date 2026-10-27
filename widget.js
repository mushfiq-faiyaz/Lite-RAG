(function() {
    // ==========================================
    // CONFIGURATION
    // ==========================================
    const API_URL = "https://lite-rag.onrender.com/chat"; // Your Render URL
    const AUTH_TOKEN = "my_secret_token_123";
    const CLIENT_NAME = "Pall Mall Dental";
    const PRIMARY_COLOR = "#2563eb"; 
    
    // LEGAL CONFIGURATION
    const IS_DEMO = true; // Set to false when you sell it to a real client
    const TERMS_URL = "https://your-terms-link.com"; // Put a Google Doc link here

    let conversationHistory = [];

    const style = document.createElement('style');
    style.innerHTML = `
        #lr-widget-container * { box-sizing: border-box; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        
        #lr-chat-btn {
            position: fixed; bottom: 20px; right: 20px; width: 60px; height: 60px;
            background: ${PRIMARY_COLOR}; border-radius: 50%; border: none; cursor: pointer;
            box-shadow: 0 4px 12px rgba(0,0,0,0.15); display: flex; align-items: center; justify-content: center;
            transition: transform 0.2s; z-index: 999999;
        }
        #lr-chat-btn:hover { transform: scale(1.05); }
        #lr-chat-btn svg { width: 30px; height: 30px; fill: white; }

        #lr-chat-window {
            position: fixed; bottom: 90px; right: 20px; width: 350px; height: 520px;
            background: white; border-radius: 12px; box-shadow: 0 8px 24px rgba(0,0,0,0.15);
            display: none; flex-direction: column; overflow: hidden; border: 1px solid #e5e7eb;
            z-index: 999999;
        }
        #lr-chat-window.lr-open { display: flex; animation: lr-slideUp 0.3s ease; }
        @keyframes lr-slideUp { from { opacity: 0; transform: translateY(20px); } to { opacity: 1; transform: translateY(0); } }

        #lr-header {
            background: ${PRIMARY_COLOR}; color: white; padding: 16px; font-weight: 600;
            display: flex; justify-content: space-between; align-items: center; font-size: 16px;
        }
        #lr-close { background: none; border: none; color: white; font-size: 20px; cursor: pointer; }

        /* LEGAL MODAL STYLES */
        #lr-legal-overlay {
            position: absolute; top: 0; left: 0; width: 100%; height: 100%;
            background: white; display: flex; flex-direction: column; align-items: center; justify-content: center;
            padding: 24px; text-align: center; z-index: 10;
        }
        #lr-legal-overlay.hidden { display: none; }
        .lr-legal-title { font-size: 18px; font-weight: 700; margin-bottom: 10px; color: #1f2937; }
        .lr-legal-text { font-size: 13px; color: #4b5563; margin-bottom: 20px; line-height: 1.5; }
        
        .lr-demo-warning {
            font-size: 11px; color: #d97706; background: #fef3c7; padding: 6px; 
            border-radius: 4px; margin-bottom: 16px; font-weight: 600; display: none;
        }
        
        #lr-agree-btn {
            background: ${PRIMARY_COLOR}; color: white; border: none; padding: 12px 20px;
            border-radius: 8px; font-weight: 600; cursor: pointer; width: 100%; margin-bottom: 12px;
        }
        
        .lr-terms-link { font-size: 11px; color: #6b7280; text-decoration: underline; }
        .lr-terms-link a { color: #6b7280; }

        #lr-messages {
            flex: 1; padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; background: #f9fafb;
        }
        .lr-msg { max-width: 85%; padding: 10px 14px; border-radius: 12px; font-size: 14px; line-height: 1.4; word-wrap: break-word; }
        .lr-msg.user { background: ${PRIMARY_COLOR}; color: white; align-self: flex-end; border-bottom-right-radius: 2px; }
        .lr-msg.bot { background: white; color: #1f2937; align-self: flex-start; border-bottom-left-radius: 2px; border: 1px solid #e5e7eb; }
        
        .lr-msg.bot ul { margin: 8px 0; padding-left: 20px; }
        .lr-msg.bot li { margin-bottom: 4px; }

        .lr-sources { font-size: 11px; color: #6b7280; margin-top: 8px; padding-top: 8px; border-top: 1px dashed #d1d5db; }
        .lr-sources strong { color: #4b5563; }

        #lr-input-area { padding: 12px; background: white; border-top: 1px solid #e5e7eb; display: flex; gap: 8px; }
        #lr-input { flex: 1; padding: 10px 14px; border: 1px solid #d1d5db; border-radius: 20px; outline: none; font-size: 14px; }
        #lr-input:focus { border-color: ${PRIMARY_COLOR}; }
        #lr-send { background: ${PRIMARY_COLOR}; color: white; border: none; border-radius: 20px; padding: 0 16px; cursor: pointer; font-weight: 600; }
        #lr-send:disabled { opacity: 0.5; cursor: not-allowed; }

        .lr-typing { display: flex; gap: 4px; padding: 12px 16px; background: white; border-radius: 12px; border: 1px solid #e5e7eb; align-self: flex-start; }
        .lr-typing span { width: 6px; height: 6px; background: #9ca3af; border-radius: 50%; animation: lr-bounce 1.4s infinite ease-in-out both; }
        .lr-typing span:nth-child(1) { animation-delay: -0.32s; }
        .lr-typing span:nth-child(2) { animation-delay: -0.16s; }
        @keyframes lr-bounce { 0%, 80%, 100% { transform: scale(0); } 40% { transform: scale(1); } }

        #lr-branding {
            text-align: center; font-size: 11px; color: #4b5563; padding: 8px; background: #ffffff;
            border-top: 1px solid #e5e7eb; letter-spacing: 0.5px; line-height: 1.4;
        }
        .lr-brand-text {
            font-weight: 700; color: #2563eb; display: inline-block;
            animation: lr-pulse-glow 2.5s infinite; cursor: pointer; text-decoration: none;
        }
        @keyframes lr-pulse-glow {
            0% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
            50% { transform: scale(1.05); text-shadow: 0 0 10px rgba(37, 99, 235, 0.5); }
            100% { transform: scale(1); text-shadow: 0 0 0 rgba(37, 99, 235, 0); }
        }
    `;
    document.head.appendChild(style);

    const container = document.createElement('div');
    container.id = "lr-widget-container";
    container.innerHTML = `
        <button id="lr-chat-btn" aria-label="Open Chat">
            <svg viewBox="0 0 24 24"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/></svg>
        </button>
        <div id="lr-chat-window">
            <div id="lr-header">
                <span>${CLIENT_NAME}</span>
                <button id="lr-close">&times;</button>
            </div>
            
            <!-- LEGAL POP-UP -->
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
            
            <!-- FOOTER DISCLAIMER -->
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

    // Show demo warning if IS_DEMO is true
    if (IS_DEMO) {
        demoWarning.style.display = "block";
    }

    // Check if they already agreed in this browser session
    if (localStorage.getItem("ranfie_agreed") === "true") {
        legalOverlay.classList.add("hidden");
    }

    agreeBtn.onclick = () => {
        localStorage.setItem("ranfie_agreed", "true");
        legalOverlay.classList.add("hidden");
        input.focus();
    };

    btn.onclick = () => { win.classList.add('lr-open'); input.focus(); };
    closeBtn.onclick = () => win.classList.remove('lr-open');

    input.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });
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

        const typing = document.createElement('div');
        typing.className = 'lr-typing';
        typing.innerHTML = '<span></span><span></span><span></span>';
        messages.appendChild(typing);
        messages.scrollTop = messages.scrollHeight;

        input.disabled = true;
        sendBtn.disabled = true;

        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 30000);

        try {
            const res = await fetch(API_URL, {
                method: 'POST',
                headers: { 
                    'Content-Type': 'application/json',
                    'X-Auth-Token': AUTH_TOKEN
                },
                body: JSON.stringify({ 
                    message: text,
                    history: conversationHistory 
                }),
                signal: controller.signal 
            });
            
            clearTimeout(timeoutId); 
            const data = await res.json();
            messages.removeChild(typing);

            let sourcesHtml = "";
            if (data.sources && data.sources.length > 0) {
                sourcesHtml = `<div class="lr-sources"><strong>Sources:</strong><br>${data.sources.join("<br>")}</div>`;
            }

            const formattedAnswer = formatText(data.answer);
            messages.innerHTML += `<div class="lr-msg bot">${formattedAnswer}${sourcesHtml}</div>`;

            conversationHistory.push({ role: "user", content: text });
            conversationHistory.push({ role: "assistant", content: data.answer });
            if (conversationHistory.length > 6) {
                conversationHistory = conversationHistory.slice(-6);
            }

        } catch (error) {
            clearTimeout(timeoutId);
            messages.removeChild(typing);
            if (error.name === 'AbortError') {
                messages.innerHTML += `<div class="lr-msg bot" style="color: red;">The server is taking too long to wake up. Please try again.</div>`;
            } else {
                messages.innerHTML += `<div class="lr-msg bot" style="color: red;">Sorry, I am having trouble connecting right now.</div>`;
            }
        } finally {
            input.disabled = false;
            sendBtn.disabled = false;
            input.focus();
            messages.scrollTop = messages.scrollHeight;
        }
    }
})();