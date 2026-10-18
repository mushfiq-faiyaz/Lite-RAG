(function() {
    // ==========================================
    // CONFIGURATION (Change these for deployment)
    // ==========================================
    const API_URL = "https://lite-rag.onrender.com/chat"; 
    const AUTH_TOKEN = "my_secret_token_123";
    const CLIENT_NAME = "Acme Support";
    const PRIMARY_COLOR = "#2563eb"; // Blue

    // ==========================================
    // 1. INJECT CSS
    // ==========================================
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
            position: fixed; bottom: 90px; right: 20px; width: 350px; height: 500px;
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

        #lr-messages {
            flex: 1; padding: 16px; overflow-y: auto; display: flex; flex-direction: column; gap: 12px; background: #f9fafb;
        }
        .lr-msg { max-width: 85%; padding: 10px 14px; border-radius: 12px; font-size: 14px; line-height: 1.4; word-wrap: break-word; }
        .lr-msg.user { background: ${PRIMARY_COLOR}; color: white; align-self: flex-end; border-bottom-right-radius: 2px; }
        .lr-msg.bot { background: white; color: #1f2937; align-self: flex-start; border-bottom-left-radius: 2px; border: 1px solid #e5e7eb; }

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
    `;
    document.head.appendChild(style);

    // ==========================================
    // 2. INJECT HTML
    // ==========================================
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
            <div id="lr-messages">
                <div class="lr-msg bot">Hi! How can I help you today?</div>
            </div>
            <div id="lr-input-area">
                <input type="text" id="lr-input" placeholder="Type your message...">
                <button id="lr-send">Send</button>
            </div>
        </div>
    `;
    document.body.appendChild(container);

    // ==========================================
    // 3. LOGIC
    // ==========================================
    const btn = document.getElementById('lr-chat-btn');
    const win = document.getElementById('lr-chat-window');
    const closeBtn = document.getElementById('lr-close');
    const input = document.getElementById('lr-input');
    const sendBtn = document.getElementById('lr-send');
    const messages = document.getElementById('lr-messages');

    // Toggle window
    btn.onclick = () => { win.classList.add('lr-open'); input.focus(); };
    closeBtn.onclick = () => win.classList.remove('lr-open');

    // Send on Enter
    input.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendMessage();
    });
    sendBtn.onclick = sendMessage;

    // Basic Markdown to HTML (Bold and Newlines)
    function formatText(text) {
        let html = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        html = html.replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>");
        html = html.replace(/\*(.*?)\*/g, "<em>$1</em>");
        html = html.replace(/\n/g, "<br>");
        return html;
    }

    async function sendMessage() {
        const text = input.value.trim();
        if (!text) return;

        // Add user message
        messages.innerHTML += `<div class="lr-msg user">${text}</div>`;
        input.value = "";
        messages.scrollTop = messages.scrollHeight;

        // Show typing indicator
        const typing = document.createElement('div');
        typing.className = 'lr-typing';
        typing.innerHTML = '<span></span><span></span><span></span>';
        messages.appendChild(typing);
        messages.scrollTop = messages.scrollHeight;

        // Disable input
        input.disabled = true;
        sendBtn.disabled = true;

        try {
            const res = await fetch(API_URL, {
                method: 'POST',
                headers: { 
                    'Content-Type': 'application/json',
                    'X-Auth-Token': AUTH_TOKEN
                },
                body: JSON.stringify({ message: text })
            });

            const data = await res.json();
            
            // Remove typing indicator
            messages.removeChild(typing);

            // Format sources
            let sourcesHtml = "";
            if (data.sources && data.sources.length > 0) {
                sourcesHtml = `<div class="lr-sources"><strong>Sources:</strong><br>${data.sources.join("<br>")}</div>`;
            }

            // Add bot message
            const formattedAnswer = formatText(data.answer);
            messages.innerHTML += `<div class="lr-msg bot">${formattedAnswer}${sourcesHtml}</div>`;

        } catch (error) {
            messages.removeChild(typing);
            messages.innerHTML += `<div class="lr-msg bot" style="color: red;">Sorry, I am having trouble connecting right now.</div>`;
        } finally {
            input.disabled = false;
            sendBtn.disabled = false;
            input.focus();
            messages.scrollTop = messages.scrollHeight;
        }
    }
})();