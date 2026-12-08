// Auto-detects backend URL from the <script src=".../widget.js"> tag

(function() {
    // ---------- Auto-detect backend URL ----------
    const SCRIPT_ORIGIN = (() => {
        try {
            if (document.currentScript && document.currentScript.src) {
                return new URL(document.currentScript.src).origin;
            }
        } catch (e) {}
        return "";
    })();
    const IS_LOCAL = (
        window.location.hostname === "localhost" ||
        window.location.hostname === "127.0.0.1" ||
        window.location.protocol === "file:"
    );
    const BASE_URL = IS_LOCAL
        ? "http://127.0.0.1:8000"
        : (SCRIPT_ORIGIN && !SCRIPT_ORIGIN.startsWith("file:")
            ? SCRIPT_ORIGIN
            : window.location.origin);
    const API_URL = BASE_URL + "/chat/stream";
    const CONFIG_URL = BASE_URL + "/config";
    const LEAD_API_URL = BASE_URL + "/lead";


    let CLIENT_NAME = "Clinic Assistant";
    let QUICK_ACTIONS = ["Treatment Pricing", "Emergency Dentist", "Opening Hours"];
    let WELCOME_MESSAGE = "Hi! Ask me anything about our treatments, prices or opening hours.";
    let INSTANT_ANSWERS = {};
    let LEAD_FORM_TREATMENTS = [
        "General Check-up",
        "Emergency Appointment",
        "Other"
    ];

    const PRIMARY_COLOR = "#1A1A1A";
    const ACCENT_COLOR = "#C0A060";
    let BOT_AVATAR_LETTER = "C";
    let BOT_AVATAR_IMAGE_URL = "";
    const IS_DEMO = false;

    const CHAT_LOG_KEY = "ranfie_chat_log";
    const CALLBACK_OFFERED_KEY = "ranfie_callback_offered";
    const LEAD_SUBMITTED_KEY = "ranfie_lead_submitted";
    const CHAT_OPEN_KEY = "ranfie_chat_open";
    const NOTICE_ACCEPTED_KEY = "ranfie_notice_v2_accepted";

    function safeGet(store, key) {
        try { return store.getItem(key); } catch (e) { return null; }
    }
    function safeSet(store, key, val) {
        try { store.setItem(key, val); } catch (e) {}
    }
    function safeRemove(store, key) {
        try { store.removeItem(key); } catch (e) {}
    }

    let PRIVACY_URL = "";
    const CONSENT_VERSION = "v2";
    let BOOKING_URL = "";
    let callbackOffered = safeGet(localStorage, CALLBACK_OFFERED_KEY) === "true";

    let MAX_SESSION_LIMIT = 12;
    let MAX_DAILY_LIMIT = 8;
    let LIMIT_REACHED_MESSAGE = "Limit reached. Please call the clinic.";
    let sessionCount = 0;

    let chatLog = [];
    let conversationHistory = [];
    let isTypingGreeting = false;
    let leadSubmitted = safeGet(localStorage, LEAD_SUBMITTED_KEY) === "true";
    let isGenerating = false;
    let messageQueue = [];
    let activeAbortController = null;
    let generationEpoch = 0;

    const iconChat = `<svg viewBox="0 0 24 24" fill="currentColor" style="width:24px; height:24px;"><path d="M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z"/></svg>`;
    const iconClose = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" style="width:20px; height:20px; display:block;"><path d="M18 6L6 18M6 6l12 12"/></svg>`;
    const iconRefresh = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="width:18px; height:18px; display:block;"><path d="M21 12a9 9 0 1 1-9-9c2.52 0 4.93 1 6.74 2.74L21 8"></path><path d="M21 3v5h-5"></path></svg>`;
    const iconSend = `<svg viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" style="width:18px;height:18px;"><line x1="12" y1="19" x2="12" y2="5"></line><polyline points="5 12 12 5 19 12"></polyline></svg>`;
    const iconXSmall = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" style="width:18px; height:18px; display:block;"><path d="M18 6L6 18M6 6l12 12"/></svg>`;
    const iconTinyClose = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" style="width:11px; height:11px; display:block;"><path d="M18 6L6 18M6 6l12 12"/></svg>`;
    function getBotAvatarHtml() {
        if (BOT_AVATAR_IMAGE_URL) {
            return `<img class="lr-bot-avatar" src="${escapeHtml(BOT_AVATAR_IMAGE_URL)}" alt="" style="width:24px; height:24px; border-radius:50%; object-fit:cover; flex-shrink:0;" />`;
        }
        return `<div class="lr-bot-avatar" style="width:24px; height:24px; background:var(--lr-accent, #C0A060); border-radius:50%; display:flex; align-items:center; justify-content:center; color:white; font-size:12px; font-weight:bold; flex-shrink:0;">${escapeHtml(BOT_AVATAR_LETTER)}</div>`;
    }

    const style = document.createElement('style');
    style.innerHTML = `
        #lr-widget-container * {
            box-sizing: border-box;
            font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Roboto, sans-serif;
            -webkit-font-smoothing: antialiased;
            letter-spacing: normal;
            word-spacing: normal;
            -webkit-tap-highlight-color: transparent;
            outline: none;
        }

        #lr-chat-btn {
            position: fixed; bottom: 20px; right: 20px; width: 50px; height: 50px;
            background: var(--lr-primary, #1A1A1A); border-radius: 50%; border: 2px solid var(--lr-accent, #C0A060); cursor: pointer;
            box-shadow: 0 8px 24px rgba(0,0,0,0.3); display: flex; align-items: center; justify-content: center;
            transition: transform 0.2s cubic-bezier(0.2, 0.8, 0.2, 1), opacity 0.2s;
            z-index: 999999; color: var(--lr-accent, #C0A060);
        }
        #lr-chat-btn:active { transform: scale(0.92); opacity: 0.8; }
        #lr-chat-btn:hover { transform: scale(1.06) translateY(-2px); }
        #lr-chat-btn svg { transition: transform 0.3s ease; }
        #lr-chat-btn.lr-active svg { transform: rotate(90deg); }
        /* Hide the floating button while the chat is open (single close button = header ✕) */
        #lr-chat-btn.lr-hidden {
            opacity: 0;
            pointer-events: none;
            transform: scale(0.85) translateY(6px);
        }

        /* ---------- TEASER SPEECH BUBBLE ---------- */
        #lr-teaser-bubble {
            position: fixed; bottom: 25px; right: 82px;
            background: #ffffff; color: #1A1A1A;
            border: 1.5px solid var(--lr-accent, #C0A060); border-radius: 14px;
            padding: 8px 10px 8px 14px; display: flex; align-items: center; gap: 8px;
            box-shadow: 0 4px 18px rgba(0,0,0,0.12); cursor: pointer;
            z-index: 999997; font-size: 13px; font-weight: 500; line-height: 1.3;
            white-space: nowrap; user-select: none;
            opacity: 0; transform: translateX(8px) scale(0.96);
            visibility: hidden; pointer-events: none;
            transition: opacity 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s linear 0.28s;
        }
        #lr-teaser-bubble.lr-bubble-visible {
            opacity: 1; transform: translateX(0) scale(1);
            visibility: visible; pointer-events: auto;
            transition: opacity 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s;
        }
        #lr-teaser-bubble:hover {
            box-shadow: 0 6px 22px rgba(192, 160, 96, 0.25);
            border-color: var(--lr-accent, #C0A060);
        }
        #lr-teaser-bubble::after {
            content: ""; position: absolute; top: 50%; right: -6px;
            transform: translateY(-50%) rotate(45deg); width: 9px; height: 9px;
            background: inherit; border-top: 1.5px solid var(--lr-accent, #C0A060); border-right: 1.5px solid var(--lr-accent, #C0A060);
            pointer-events: none;
        }
        .lr-bubble-text { color: inherit; font-size: 13px; font-weight: 500; letter-spacing: -0.1px; }
        .lr-bubble-close {
            background: none; border: none; color: #888; cursor: pointer; padding: 3px;
            display: flex; align-items: center; justify-content: center; border-radius: 50%;
            line-height: 1; transition: color 0.15s, background 0.15s; flex-shrink: 0; margin-left: 2px;
        }
        .lr-bubble-close:hover { color: #1A1A1A; background: rgba(0,0,0,0.08); }
        .lr-bubble-close:active { transform: scale(0.9); }

        @media (prefers-color-scheme: dark) {
            #lr-teaser-bubble {
                background: #1A1A1A; color: #f3f4f6;
                box-shadow: 0 4px 18px rgba(0,0,0,0.45);
            }
            .lr-bubble-close { color: #aaa; }
            .lr-bubble-close:hover { color: #ffffff; background: rgba(255,255,255,0.12); }
        }

        /* Soft dark backdrop — mobile only */
        #lr-backdrop {
            position: fixed; inset: 0;
            background: rgba(0, 0, 0, 0.5);
            -webkit-backdrop-filter: blur(2px);
            backdrop-filter: blur(2px);
            z-index: 999998;
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.25s ease, visibility 0s linear 0.25s;
        }
        #lr-backdrop.lr-visible {
            opacity: 1;
            visibility: visible;
            pointer-events: auto;
            transition: opacity 0.25s ease, visibility 0s;
        }
        @media (min-width: 481px) {
            #lr-backdrop,
            .lr-picker-backdrop,
            .lr-picker-sheet { display: none !important; }
        }

        #lr-chat-window {
            position: fixed; bottom: 80px; right: 24px; width: 380px; height: 600px;
            max-height: calc(100vh - 110px); background: rgba(255, 255, 255, 0.98);
            -webkit-backdrop-filter: blur(24px);
            backdrop-filter: blur(24px);
            border-radius: 18px;
            box-shadow: 0 24px 48px -12px rgba(0,0,0,0.25);
            display: flex; flex-direction: column; overflow: hidden; z-index: 999999;
            /* Closed state — subtle rise + fade on desktop */
            opacity: 0;
            transform: translateY(30px);
            visibility: hidden;
            pointer-events: none;
            will-change: transform, opacity;
            transition:
                opacity 0.22s ease,
                transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1),
                visibility 0s linear 0.28s;
        }
        #lr-chat-window.lr-open {
            opacity: 1;
            transform: translateY(0);
            visibility: visible;
            pointer-events: auto;
            transition:
                opacity 0.22s ease,
                transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1),
                visibility 0s;
        }

        #lr-header {
            background: var(--lr-primary, #1A1A1A); color: var(--lr-accent, #C0A060); padding: 14px 16px; font-weight: 600;
            display: flex; justify-content: space-between; align-items: center; font-size: 15px;
            border-bottom: 2px solid var(--lr-accent, #C0A060);
            flex-shrink: 0;
        }

        .lr-header-actions { display: flex; gap: 12px; align-items: center; }
        #lr-reset, #lr-close { background: none; border: none; cursor: pointer; padding: 0; display: flex; align-items: center; justify-content: center; transition: opacity 0.2s, transform 0.2s; color: var(--lr-accent, #C0A060); }
        #lr-reset:active, #lr-close:active { transform: scale(0.9); }
        #lr-reset:hover, #lr-close:hover { opacity: 0.7; }

        #lr-messages {
            position: relative;
            flex: 1;
            padding: 16px 14px 16px 16px;
            overflow-y: auto;
            overflow-x: hidden;
            display: flex;
            flex-direction: column;
            gap: 12px;
            background: #f9f9f9;
            /* Stable scrollbar gutter: reserves space so scrollbar appearing never pushes content sideways */
            scrollbar-gutter: stable;
            overscroll-behavior: contain;
            -webkit-overflow-scrolling: touch;
        }

        /* Custom luxury scrollbar for WebKit / Chromium (Chrome, Edge, Safari, Opera) */
        #lr-messages::-webkit-scrollbar { width: 5px; }
        #lr-messages::-webkit-scrollbar-track { background: transparent; }
        #lr-messages::-webkit-scrollbar-thumb {
            background-color: rgba(0, 0, 0, 0.16);
            border-radius: 999px;
            transition: background-color 0.2s ease;
        }
        #lr-messages::-webkit-scrollbar-thumb:hover { background-color: rgba(0, 0, 0, 0.32); }
        #lr-messages::-webkit-scrollbar-button { display: none !important; width: 0 !important; height: 0 !important; }
        #lr-messages::-webkit-scrollbar-corner { background: transparent; }

        /* Firefox fallback: modern thin scrollbar without arrows */
        @supports not selector(::-webkit-scrollbar) {
            #lr-messages {
                scrollbar-width: thin;
                scrollbar-color: rgba(0, 0, 0, 0.18) transparent;
            }
        }

        .lr-msg-row { display: flex; align-items: flex-end; gap: 8px; width: 100%; }
        .lr-msg-row.user { justify-content: flex-end; }
        .lr-msg-row.bot { justify-content: flex-start; }

        .lr-system-msg-row { display: flex; justify-content: center; width: 100%; margin: 4px 0; }
        .lr-system-msg {
            background: #fef3c7; color: #b45309; font-size: 11px; padding: 8px 12px;
            border-radius: 8px; text-align: center; max-width: 90%; line-height: 1.4;
            font-weight: 500; box-shadow: 0 1px 2px rgba(0,0,0,0.05);
        }

        .lr-msg {
            position: relative; max-width: 85%; padding: 10px 14px 10px 14px; border-radius: 16px; font-size: 14px;
            line-height: 1.6; word-wrap: break-word; animation: lr-msgIn 0.2s ease-out;
            display: block; width: fit-content;
        }
        @keyframes lr-msgIn { from { opacity: 0; transform: translateY(5px); } to { opacity: 1; transform: translateY(0); } }

        .lr-msg.user { background: var(--lr-primary, #1A1A1A); color: white; border-bottom-right-radius: 4px; }
        .lr-msg.bot { background: white; color: #1d1d1f; border-bottom-left-radius: 4px; box-shadow: 0 2px 8px rgba(0,0,0,0.06); border: 1px solid #eaeaea; }

        .lr-msg-text { word-wrap: break-word; }

        .lr-pad { display: inline-block; width: 64px; height: 1px; }
        .lr-pad.lr-has-src { width: 120px; }

        .lr-msg.bot ul { margin: 6px 0 6px 0; padding-left: 18px; }
        .lr-msg.bot li { margin: 0 0 4px 0; line-height: 1.5; }
        .lr-msg a { color: var(--lr-accent, #C0A060); text-decoration: underline; word-break: break-word; }

        .lr-msg.lr-typing-bubble { padding: 12px 16px; display: flex; align-items: center; justify-content: center; width: fit-content; }
        .lr-luxury-thinking {
            font-size: 13.5px;
            font-style: italic;
            font-weight: 500;
            color: var(--lr-accent, #C0A060);
            animation: lrThinkingShimmer 1.5s infinite linear;
            background: linear-gradient(90deg, var(--lr-accent, #C0A060) 0%, #ffffff 50%, var(--lr-accent, #C0A060) 100%);
            background-size: 200% 100%;
            -webkit-background-clip: text;
            background-clip: text;
            -webkit-text-fill-color: transparent;
            display: inline-block;
        }
        @keyframes lrThinkingShimmer {
            0% { background-position: 200% 0; }
            100% { background-position: -200% 0; }
        }

        .lr-msg-footer {
            position: absolute; right: 12px; bottom: 7px;
            display: flex; align-items: center; gap: 8px;
            line-height: 1; margin: 0; width: auto;
        }
        .lr-timestamp { font-size: 10px; color: #aaa; flex-shrink: 0; }

        .lr-sources-details { position: relative; }
        .lr-sources-summary {
            background: none; border: none; padding: 0; margin: 0;
            color: #999; font-size: 11px; font-weight: 500;
            cursor: pointer; display: flex; align-items: center; gap: 4px;
            list-style: none; outline: none; user-select: none; transition: color 0.2s;
        }
        .lr-sources-summary:hover { color: #333; }
        .lr-sources-summary::-webkit-details-marker { display: none; }

        .lr-source-arrow { transition: transform 0.25s ease; width: 12px; height: 12px; }
        .lr-sources-details[open] .lr-source-arrow { transform: rotate(180deg); }

        .lr-sources-list {
            position: absolute; bottom: 100%; right: 0; margin-bottom: 6px;
            background: white; border: 1px solid #e5e5e5; padding: 8px 12px;
            border-radius: 8px; box-shadow: 0 8px 24px rgba(0,0,0,0.12);
            width: 240px; z-index: 99; animation: lr-msgIn 0.2s ease-out;
        }
        .lr-sources-list a, .lr-sources-list span {
            color: #777; font-size: 11px; text-decoration: none; display: block;
            margin-bottom: 6px; line-height: 1.4; word-wrap: break-word; white-space: normal;
        }
        .lr-sources-list a:last-child, .lr-sources-list span:last-child { margin-bottom: 0; }
        .lr-sources-list a:hover { color: #333; text-decoration: underline; }

        .lr-quick-actions {
            display: flex; flex-direction: column; align-items: flex-start; gap: 8px; margin-top: 8px; padding-left: 32px; box-sizing: border-box; width: 100%;
        }
        .lr-action-chip {
            background: white; border: 1.5px solid var(--lr-accent, #C0A060); color: var(--lr-primary, #1A1A1A);
            padding: 8px 14px; border-radius: 20px; font-size: 13px; font-weight: 500;
            cursor: pointer; transition: background-color 0.15s, border-color 0.15s, color 0.15s, transform 0.15s;
            box-shadow: 0 2px 4px rgba(0,0,0,0.02); display: flex; align-items: center; gap: 8px; width: fit-content;
        }
        .lr-action-chip:active {
            transform: scale(0.97);
        }
        .lr-action-chip.lr-chip-selected {
            background: var(--lr-accent, #C0A060);
            color: white;
            border-color: var(--lr-accent, #C0A060);
        }
        .lr-action-chip svg { width: 14px; height: 14px; stroke-width: 2.5; stroke: currentColor; flex-shrink: 0; }
        .lr-action-chip:hover {
            background: rgba(192, 160, 96, 0.05); border-color: var(--lr-accent, #C0A060);
            transform: translateY(-1.5px); box-shadow: 0 6px 16px rgba(192, 160, 96, 0.15); color: #000;
        }
        .lr-action-chip.lr-action-chip-primary { background: var(--lr-accent, #C0A060); border-color: var(--lr-accent, #C0A060); color: white; font-weight: 600; }
        .lr-action-chip.lr-action-chip-primary:hover { background: var(--lr-accent, #C0A060); color: white; filter: brightness(0.95); box-shadow: 0 6px 16px rgba(192, 160, 96, 0.3); }

        /* ---------- LEAD FORM ---------- */
        #lr-lead-form {
            display: none;
            padding: 18px 16px 16px;
            background: rgba(255, 255, 255, 0.94);
            -webkit-backdrop-filter: blur(20px);
            backdrop-filter: blur(20px);
            border-top: 1px solid rgba(192, 160, 96, 0.25);
            box-shadow: 0 -6px 24px rgba(0,0,0,0.08);
            max-height: 80vh;
            overflow-y: auto;
            overscroll-behavior: contain;
            -webkit-overflow-scrolling: touch;
        }
        #lr-lead-form.lr-visible { display: block; animation: lr-slideUp 0.35s cubic-bezier(0.2, 0.8, 0.2, 1); }
        @keyframes lr-slideUp { from { opacity: 0; transform: translateY(24px); } to { opacity: 1; transform: translateY(0); } }
        .lr-lead-form-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
        .lr-lead-form-title { font-size: 15px; font-weight: 700; color: #1d1d1f; }
        .lr-lead-close { background: none; border: none; cursor: pointer; color: #888; padding: 4px; display: flex; align-items: center; justify-content: center; border-radius: 50%; transition: background 0.15s; }
        .lr-lead-close:hover { background: rgba(0,0,0,0.06); }
        .lr-lead-form-subtitle { font-size: 12px; color: #666; margin-bottom: 12px; line-height: 1.4; }
        .lr-lead-input {
            display: block; width: 100%; padding: 10px 12px; margin-bottom: 10px;
            border: 1px solid #ddd; border-radius: 10px; font-size: 14px;
            background: rgba(255, 255, 255, 0.9); font-family: inherit; outline: none;
            transition: border-color 0.2s, box-shadow 0.2s;
        }
        .lr-lead-input:focus { border-color: var(--lr-accent, #C0A060); box-shadow: 0 0 0 3px rgba(192, 160, 96, 0.15); }
        select.lr-lead-input {
            appearance: none; -webkit-appearance: none;
            background-image: url("data:image/svg+xml;charset=UTF-8,%3csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%23888' stroke-width='2.5'%3e%3cpolyline points='6 9 12 15 18 9'/%3e%3c/svg%3e");
            background-repeat: no-repeat; background-position: right 12px center; padding-right: 32px; cursor: pointer;
        }

        /* ---------- TREATMENT CUSTOM PICKER ---------- */
        .lr-treatment-picker-wrap {
            position: relative;
            width: 100%;
            margin-bottom: 10px;
        }

        .lr-treatment-trigger {
            display: flex !important;
            align-items: center;
            justify-content: space-between;
            width: 100%;
            padding: 10px 12px;
            margin-bottom: 0 !important;
            border: 1px solid #ddd;
            border-radius: 10px;
            font-size: 14px;
            background: rgba(255, 255, 255, 0.9);
            font-family: inherit;
            outline: none;
            cursor: pointer;
            text-align: left;
            transition: border-color 0.2s, box-shadow 0.2s, background-color 0.2s;
            user-select: none;
            -webkit-user-select: none;
        }
        .lr-treatment-trigger:focus,
        .lr-treatment-trigger.lr-active {
            border-color: var(--lr-accent, #C0A060);
            box-shadow: 0 0 0 3px rgba(192, 160, 96, 0.15);
            background: #ffffff;
        }
        .lr-treatment-label {
            color: #1d1d1f;
            font-weight: 500;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
            padding-right: 8px;
            flex: 1;
        }
        .lr-treatment-label.lr-placeholder {
            color: #888;
            font-weight: normal;
        }
        .lr-treatment-chevron {
            flex-shrink: 0;
            transition: transform 0.22s cubic-bezier(0.2, 0.8, 0.2, 1);
        }
        .lr-treatment-trigger.lr-active .lr-treatment-chevron {
            transform: rotate(180deg);
            stroke: var(--lr-accent, #C0A060);
        }

        /* Desktop Dropdown */
        .lr-desktop-treatment-dropdown {
            position: absolute;
            top: calc(100% + 4px);
            left: 0;
            right: 0;
            background: #ffffff;
            border: 1.5px solid var(--lr-accent, #C0A060);
            border-radius: 12px;
            box-shadow: 0 12px 36px rgba(0,0,0,0.18), 0 2px 8px rgba(0,0,0,0.06);
            max-height: 220px;
            overflow-y: auto;
            overflow-x: hidden;
            display: none;
            padding: 4px;
            z-index: 120;
            scrollbar-width: thin;
            scrollbar-color: rgba(192, 160, 96, 0.4) transparent;
        }
        .lr-desktop-treatment-dropdown::-webkit-scrollbar { width: 5px; }
        .lr-desktop-treatment-dropdown::-webkit-scrollbar-track { background: transparent; }
        .lr-desktop-treatment-dropdown::-webkit-scrollbar-thumb {
            background-color: rgba(192, 160, 96, 0.4);
            border-radius: 999px;
        }
        .lr-desktop-treatment-dropdown.lr-open {
            display: block;
            animation: lr-dropdownIn 0.2s cubic-bezier(0.2, 0.8, 0.2, 1);
        }
        @keyframes lr-dropdownIn {
            from { opacity: 0; transform: translateY(-6px); }
            to { opacity: 1; transform: translateY(0); }
        }

        /* Options inside both desktop and mobile */
        .lr-treatment-option {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 9px 12px;
            border-radius: 8px;
            font-size: 13.5px;
            color: #1d1d1f;
            cursor: pointer;
            user-select: none;
            -webkit-user-select: none;
            transition: background-color 0.15s, color 0.15s;
        }
        .lr-treatment-option:hover {
            background: rgba(192, 160, 96, 0.08);
            color: #000;
        }
        .lr-treatment-option:active {
            background: rgba(192, 160, 96, 0.14);
        }
        .lr-treatment-option.lr-selected {
            background: rgba(192, 160, 96, 0.12);
            font-weight: 600;
            color: #1a1a1a;
        }
        .lr-option-name {
            flex: 1;
            padding-right: 8px;
        }
        .lr-option-tick {
            display: none;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            color: var(--lr-accent, #C0A060);
        }
        .lr-treatment-option.lr-selected .lr-option-tick {
            display: flex;
        }

        /* Mobile Picker Backdrop & Sheet */
        .lr-picker-backdrop {
            position: fixed;
            inset: 0;
            background: rgba(0, 0, 0, 0.5);
            -webkit-backdrop-filter: blur(2px);
            backdrop-filter: blur(2px);
            z-index: 1000000;
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.25s ease, visibility 0s linear 0.25s;
        }
        .lr-picker-backdrop.lr-visible {
            opacity: 1;
            visibility: visible;
            pointer-events: auto;
            transition: opacity 0.25s ease, visibility 0s;
        }

        .lr-picker-sheet {
            position: fixed;
            left: 0;
            right: 0;
            bottom: 0;
            width: 100vw;
            background: #ffffff;
            border-radius: 20px 20px 0 0;
            border-top: 1.5px solid var(--lr-accent, #C0A060);
            box-shadow: 0 -10px 40px rgba(0,0,0,0.25);
            z-index: 1000001;
            max-height: 75vh;
            max-height: 75dvh;
            display: flex;
            flex-direction: column;
            overflow: hidden;
            transform: translateY(100%);
            visibility: hidden;
            transition: transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s linear 0.28s;
        }
        .lr-picker-sheet.lr-open {
            transform: translateY(0);
            visibility: visible;
            transition: transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s;
        }
        .lr-picker-handle {
            width: 38px;
            height: 4px;
            background: #e0e0e0;
            border-radius: 2px;
            margin: 8px auto 2px;
            flex-shrink: 0;
        }
        .lr-picker-header {
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 10px 18px 12px;
            border-bottom: 1px solid #f0f0f0;
            flex-shrink: 0;
        }
        .lr-picker-title {
            font-size: 15px;
            font-weight: 700;
            color: #1d1d1f;
        }
        .lr-picker-close-btn {
            background: none;
            border: none;
            cursor: pointer;
            color: #888;
            padding: 4px;
            display: flex;
            align-items: center;
            justify-content: center;
            border-radius: 50%;
            transition: background 0.15s;
        }
        .lr-picker-close-btn:hover {
            background: rgba(0,0,0,0.06);
        }
        .lr-picker-sheet-list {
            flex: 1;
            overflow-y: auto;
            overscroll-behavior: contain;
            -webkit-overflow-scrolling: touch;
            padding: 4px 0 16px;
        }
        .lr-picker-sheet-list .lr-treatment-option {
            padding: 13px 18px;
            font-size: 15px;
            border-radius: 0;
            border-bottom: 1px solid #f6f6f6;
            min-height: 48px;
        }
        .lr-picker-sheet-list .lr-treatment-option:last-child {
            border-bottom: none;
        }
        
        /* FIXED: Textarea styling to hide ugly scrollbar and auto-grow cleanly */
        textarea.lr-lead-input {
            resize: none;
            min-height: 60px;
            max-height: 140px;
            line-height: 1.4;
            font-family: inherit;
            overflow-y: hidden; /* Hide until max height is reached */
            scrollbar-width: none; /* Firefox */
        }
        textarea.lr-lead-input::-webkit-scrollbar {
            display: none; /* Chrome/Safari/Edge */
        }

        .lr-lead-gdpr {
            display: flex; gap: 8px; align-items: flex-start; font-size: 11px;
            color: #555; margin: 4px 0 12px; line-height: 1.4; cursor: pointer;
        }
        .lr-lead-gdpr input[type="checkbox"] { margin-top: 2px; accent-color: var(--lr-accent, #C0A060); flex-shrink: 0; }
        .lr-lead-gdpr a { color: var(--lr-accent, #C0A060); text-decoration: underline; }
        .lr-lead-error { color: #dc2626; font-size: 12px; margin-bottom: 8px; line-height: 1.3; }
        .lr-lead-error:empty { display: none; margin-bottom: 0; }
        .lr-lead-submit {
            width: 100%; padding: 12px; border: none; border-radius: 10px;
            background: var(--lr-accent, #C0A060); color: white; font-size: 14px; font-weight: 700;
            cursor: pointer; transition: filter 0.15s, transform 0.1s; font-family: inherit;
        }
        .lr-lead-submit:hover { filter: brightness(0.95); }
        .lr-lead-submit:active { transform: scale(0.98); }
        .lr-lead-submit:disabled { opacity: 0.6; cursor: not-allowed; }

        #lr-legal-container { background: white; border-top: 1px solid #f0f0f0; padding: 20px 18px 16px; display: none; flex-shrink: 0; max-height: calc(100% - 88px); overflow-y: auto; }
        .lr-legal-title { font-size: 15px; font-weight: 600; letter-spacing: -0.01em; margin-bottom: 10px; color: #1d1d1f; }
        .lr-powered-badge { font-size: 11.5px; color: #64748b; background: #f8fafc; border: 1px solid #e2e8f0; padding: 7px 11px; border-radius: 8px; margin-bottom: 12px; font-weight: 600; }
        .lr-legal-text { font-size: 13px; color: #52525b; margin-bottom: 16px; line-height: 1.55; }
        #lr-inline-agree-btn {
            background: var(--lr-accent, #C0A060); color: white; border: none; padding: 12px 16px;
            border-radius: 10px; font-weight: 600; font-size: 14px; letter-spacing: 0.01em; cursor: pointer;
            width: 100%; margin-bottom: 12px; box-shadow: 0 2px 8px rgba(192, 160, 96, 0.22);
            transition: filter 0.2s, transform 0.1s;
        }
        #lr-inline-agree-btn:active { transform: scale(0.97); }
        #lr-inline-agree-btn:hover { filter: brightness(0.93); }
        .lr-terms-link { font-size: 11.5px; color: #86868b; text-align: center; display: block; }
        .lr-terms-link a { color: var(--lr-accent, #C0A060); text-decoration: underline; text-underline-offset: 2px; }

        #lr-action-buttons { display: flex; gap: 8px; padding: 10px 12px 4px 12px; background: white; border-top: 1px solid #eee; flex-shrink: 0; }
        .lr-action-btn { flex: 1; text-align: center; padding: 8px; border-radius: 8px; font-size: 12px; font-weight: 700; text-decoration: none; transition: all 0.2s; cursor: pointer; border: none; }
        .lr-btn-enquiry { background: #f0f0f0; color: #1d1d1f; border: 1px solid #ddd; }
        .lr-btn-enquiry:active { transform: scale(0.96); background: #e0e0e0; }
        .lr-btn-enquiry:hover { background: #e0e0e0; }
        .lr-btn-book { background: var(--lr-accent, #C0A060); color: white; }
        .lr-btn-book:active { transform: scale(0.96); }
        .lr-btn-book:hover { filter: brightness(0.9); }

        .lr-callback-offer { margin-top: 10px; }
        .lr-callback-offer-btn {
            display: inline-flex; align-items: center; justify-content: center;
            background: var(--lr-accent, #C0A060); color: white; border: none; border-radius: 8px;
            padding: 7px 14px; font-size: 13px; font-weight: 600; cursor: pointer;
            box-shadow: 0 2px 6px rgba(192, 160, 96, 0.25);
            transition: filter 0.15s, transform 0.1s; font-family: inherit;
        }
        .lr-callback-offer-btn:hover { filter: brightness(0.92); }
        .lr-callback-offer-btn:active { transform: scale(0.96); }
        .lr-booking-choices { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
        .lr-booking-choice-btn {
            display: inline-flex; align-items: center; justify-content: center;
            border-radius: 8px; padding: 7px 14px; font-size: 13px; font-weight: 600;
            cursor: pointer; text-decoration: none; font-family: inherit;
            transition: filter 0.15s, transform 0.1s, background-color 0.15s;
        }
        .lr-booking-choice-primary {
            background: var(--lr-accent, #C0A060); color: white; border: none;
            box-shadow: 0 2px 6px rgba(192, 160, 96, 0.25);
        }
        .lr-booking-choice-primary:hover { filter: brightness(0.92); }
        .lr-booking-choice-primary:active { transform: scale(0.96); }
        .lr-booking-choice-secondary {
            background: #f5f5f5; color: #1d1d1f; border: 1px solid #d4d4d4;
        }
        .lr-booking-choice-secondary:hover { background: #eaeaea; }
        .lr-booking-choice-secondary:active { transform: scale(0.96); }

        #lr-input-area { padding: 8px 12px 10px 12px; background: white; display: flex; align-items: flex-end; gap: 8px; flex-shrink: 0; }
        #lr-input {
            flex: 1; padding: 10px 14px; border: 1px solid #ccc; border-radius: 20px;
            outline: none; font-size: 14px; transition: border-color 0.2s, box-shadow 0.2s, background-color 0.2s; background: #f9f9f9;
            font-family: inherit; line-height: 1.4; max-height: 120px; min-height: 40px;
            overflow-y: auto; resize: none; scrollbar-width: none; color: #1d1d1f;
        }
        #lr-input::placeholder { color: #888; }
        #lr-input.lr-untapped {
            border-color: var(--lr-accent, #C0A060);
            box-shadow: 0 0 0 2px rgba(192, 160, 96, 0.25);
            background: white;
        }
        #lr-input:focus { background: white; border-color: var(--lr-accent, #C0A060); box-shadow: 0 0 0 3px rgba(192, 160, 96, 0.2); }
        #lr-input::-webkit-scrollbar { display: none; }
        #lr-send {
            background: var(--lr-accent, #C0A060); color: white; border: none; border-radius: 50%;
            width: 40px; height: 40px; cursor: pointer; display: flex; align-items: center; justify-content: center;
            flex-shrink: 0; margin-bottom: 2px; transition: transform 0.1s, opacity 0.2s;
        }
        #lr-send:active { transform: scale(0.9); opacity: 0.8; }
        #lr-send:disabled { opacity: 0.4; cursor: not-allowed; }
        .lr-msg-error { color: #dc2626; }
        #lr-queue-indicator {
            display: none; align-items: center; justify-content: space-between; gap: 8px;
            padding: 6px 14px; background: #faf6ee; border-top: 1px solid #efe6d4;
            font-size: 12px; color: #5c4b26; flex-shrink: 0;
        }
        #lr-queue-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; flex: 1; }
        #lr-queue-clear {
            background: none; border: none; color: #8c7340; cursor: pointer;
            font-size: 12px; font-weight: 600; padding: 2px 6px; border-radius: 4px; flex-shrink: 0;
        }
        #lr-queue-clear:hover { background: rgba(192, 160, 96, 0.15); }

        #lr-branding { text-align: center; font-size: 10px; color: #8e8e93; padding: 7px 12px; background: #fafafa; border-top: 1px solid #f0f0f0; letter-spacing: 0.01em; line-height: 1.3; flex-shrink: 0; }
        .lr-warning-text { color: #888; font-weight: 600; }

        #lr-confirm-modal {
            position: absolute; top: 0; left: 0; width: 100%; height: 100%;
            background: rgba(0,0,0,0.4);
            -webkit-backdrop-filter: blur(4px);
            backdrop-filter: blur(4px);
            display: none; align-items: center; justify-content: center;
            z-index: 50; border-radius: inherit;
        }
        .lr-modal-content { background: white; padding: 24px; border-radius: 16px; width: 85%; max-width: 320px; text-align: center; box-shadow: 0 10px 30px rgba(0,0,0,0.2); animation: lr-msgIn 0.2s ease-out; }
        .lr-modal-title { font-size: 16px; font-weight: 600; margin-bottom: 8px; color: #1d1d1f; }
        .lr-modal-text { font-size: 13px; color: #666; margin-bottom: 20px; line-height: 1.5; }
        .lr-modal-actions { display: flex; gap: 10px; }
        .lr-modal-btn { flex: 1; padding: 10px; border-radius: 8px; font-size: 13px; font-weight: 600; cursor: pointer; border: none; transition: all 0.2s; }
        .lr-btn-cancel { background: #f0f0f0; color: #333; }
        .lr-btn-cancel:active { background: #e0e0e0; transform: scale(0.96); }
        .lr-btn-confirm { background: #ef4444; color: white; }
        .lr-btn-confirm:active { background: #dc2626; transform: scale(0.96); }

        /* ---------- MOBILE FULLSCREEN ---------- */
        @media (max-width: 480px) {
            #lr-chat-window {
                top: 0;
                left: 0;
                right: 0;
                bottom: 0;
                width: 100%;
                height: 100%;
                height: 100dvh;
                max-height: none;
                border-radius: 0;
                /* Full slide-up from bottom of the screen (overrides the subtle desktop rise) */
                opacity: 1;
                transform: translateY(100%);
                transition: transform 0.3s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s linear 0.3s;
            }
            #lr-chat-window.lr-open {
                transform: translateY(0);
                transition: transform 0.3s cubic-bezier(0.2, 0.8, 0.2, 1), visibility 0s;
            }
            #lr-header {
                padding-top: calc(14px + env(safe-area-inset-top, 0px));
            }
            #lr-chat-window.lr-keyboard-open #lr-action-buttons,
            #lr-chat-window.lr-keyboard-open #lr-branding {
                display: none !important;
            }
            #lr-chat-window.lr-keyboard-open #lr-input-area {
                border-top: 1px solid #eee;
                padding-bottom: 8px;
            }
            #lr-chat-btn { width: 46px; height: 46px; bottom: 16px; right: 16px; }
            .lr-msg { max-width: 88%; }
            #lr-action-buttons { padding: 6px 10px 4px 10px; gap: 6px; }
            .lr-action-btn { padding: 7px 6px; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
            #lr-legal-container { padding: 16px 16px 14px; }
            .lr-legal-title { font-size: 15px; margin-bottom: 6px; }
            .lr-legal-text { font-size: 12.5px; line-height: 1.5; margin-bottom: 14px; }
            #lr-inline-agree-btn { min-height: 44px; padding: 11px 14px; margin-bottom: 8px; }
            .lr-terms-link a { display: inline-block; padding: 6px 10px; font-size: 12px; }
            #lr-input-area { padding: 6px 10px 8px 10px; gap: 6px; }
            #lr-input { font-size: 16px; min-height: 38px; padding: 8px 12px; }
            #lr-send { width: 38px; height: 38px; }
            #lr-branding { padding: 6px 10px calc(10px + env(safe-area-inset-bottom, 0px)) 10px; font-size: 9.5px; }
            .lr-lead-input { font-size: 16px; }
            #lr-confirm-modal { border-radius: 0; }
            .lr-quick-actions { padding-left: 0; align-items: flex-start; gap: 8px; margin-top: 8px; }
            .lr-action-chip { padding: 6px 12px; font-size: 12px; }
            #lr-teaser-bubble {
                bottom: 20px; right: 70px;
                padding: 6px 8px 6px 12px; font-size: 12px; border-radius: 12px;
                max-width: calc(100vw - 84px); gap: 6px;
            }
            .lr-bubble-text { font-size: 12px; overflow: hidden; text-overflow: ellipsis; }
            #lr-teaser-bubble::after { width: 8px; height: 8px; right: -5px; }
            .lr-desktop-treatment-dropdown { display: none !important; }
            .lr-treatment-trigger { font-size: 16px; }
        }

        /* ---------- REDUCED MOTION ---------- */
        @media (prefers-reduced-motion: reduce) {
            #lr-chat-window,
            #lr-chat-window.lr-open {
                opacity: 0 !important;
                transform: none !important;
                transition: opacity 0.2s ease, visibility 0s linear 0.2s !important;
            }
            #lr-chat-window.lr-open {
                opacity: 1 !important;
                transition: opacity 0.2s ease, visibility 0s !important;
            }
            #lr-chat-btn.lr-hidden {
                transform: none !important;
            }
            #lr-teaser-bubble {
                transform: none !important;
                transition: opacity 0.2s ease, visibility 0.2s !important;
            }
            #lr-backdrop,
            #lr-backdrop.lr-visible,
            .lr-picker-backdrop,
            .lr-picker-backdrop.lr-visible {
                transition: opacity 0.2s ease, visibility 0s linear 0.2s !important;
            }
            #lr-backdrop.lr-visible,
            .lr-picker-backdrop.lr-visible {
                transition: opacity 0.2s ease, visibility 0s !important;
            }
            .lr-desktop-treatment-dropdown,
            .lr-picker-sheet,
            .lr-picker-sheet.lr-open {
                transform: none !important;
                transition: opacity 0.2s ease, visibility 0s !important;
            }
            .lr-msg, .lr-lead-form, .lr-quick-actions { animation: none !important; }
        }
    `;
    document.head.appendChild(style);

    const container = document.createElement('div');
    container.id = "lr-widget-container";
    container.innerHTML = `
        <div id="lr-teaser-bubble" role="button" aria-label="Open Chat">
            <span class="lr-bubble-text" id="lr-bubble-text">Have a question? Ask me</span>
            <button id="lr-bubble-close" class="lr-bubble-close" aria-label="Dismiss">${iconTinyClose}</button>
        </div>
        <button id="lr-chat-btn" aria-label="Open Chat">${iconChat}</button>
        <div id="lr-backdrop"></div>
        <div id="lr-chat-window">
            <div id="lr-header">
                <span id="lr-client-name-display">${CLIENT_NAME}</span>
                <div class="lr-header-actions">
                    <button id="lr-reset" title="Start again">${iconRefresh}</button>
                    <button id="lr-close">${iconClose}</button>
                </div>
            </div>
            <div id="lr-messages"></div>
            <div id="lr-lead-form">
                <div class="lr-lead-form-header">
                    <span class="lr-lead-form-title">Request an appointment</span>
                    <button id="lr-lead-close" class="lr-lead-close" aria-label="Close">${iconXSmall}</button>
                </div>
                <div class="lr-lead-form-subtitle">This is a booking request. The clinic will contact you to confirm your appointment time.</div>
                <input type="text" id="lr-lead-name" class="lr-lead-input" placeholder="First name" maxlength="80" autocomplete="given-name" />
                <input type="text" id="lr-lead-contact" class="lr-lead-input" placeholder="Phone or email" maxlength="120" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" />
                <div class="lr-treatment-picker-wrap">
                    <button type="button" id="lr-lead-treatment-btn" class="lr-lead-input lr-treatment-trigger" aria-haspopup="listbox" aria-expanded="false" aria-label="Treatment (optional)">
                        <span id="lr-lead-treatment-label" class="lr-treatment-label lr-placeholder">Treatment (optional)</span>
                        <svg class="lr-treatment-chevron" viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="#888" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                            <polyline points="6 9 12 15 18 9"></polyline>
                        </svg>
                    </button>
                    <input type="hidden" id="lr-lead-treatment" value="" />
                    <div id="lr-desktop-treatment-dropdown" class="lr-desktop-treatment-dropdown" role="listbox" aria-label="Select Treatment">
                        <div id="lr-desktop-treatment-options" class="lr-treatment-options-container"></div>
                    </div>
                </div>
                <textarea id="lr-lead-notes" class="lr-lead-input" placeholder="Anything else? (optional)" rows="2" maxlength="500"></textarea>
                <label class="lr-lead-gdpr">
                    <input type="checkbox" id="lr-lead-consent" />
                    <span>I agree to be contacted about my enquiry. See our <a href="${PRIVACY_URL}" class="lr-privacy-link" target="_blank" rel="noopener">Privacy Policy</a>.</span>
                </label>
                <div id="lr-lead-error" class="lr-lead-error"></div>
                <button id="lr-lead-submit" class="lr-lead-submit">Send request</button>
            </div>
            <div id="lr-confirm-modal">
                <div class="lr-modal-content">
                    <div class="lr-modal-title">Start over?</div>
                    <div class="lr-modal-text">This clears the chat history from this browser only.</div>
                    <div class="lr-modal-actions">
                        <button id="lr-confirm-cancel" class="lr-modal-btn lr-btn-cancel">Cancel</button>
                        <button id="lr-confirm-yes" class="lr-modal-btn lr-btn-confirm">Yes, start over</button>
                    </div>
                </div>
            </div>
            <div id="lr-legal-container">
                <div class="lr-legal-title">Before we start</div>
                <div class="lr-powered-badge" id="lr-powered-badge">Powered by RanFie</div>
                <div class="lr-legal-text" id="lr-legal-text">
                    AI assistant, not medical advice. Please don't share personal or health details.
                </div>
                <button id="lr-inline-agree-btn">Start chat</button>
                <div class="lr-terms-link"><a href="${PRIVACY_URL}" class="lr-privacy-link" target="_blank" rel="noopener">Privacy Policy</a></div>
            </div>
            <div id="lr-action-buttons">
                <button class="lr-action-btn lr-btn-book" id="btn-book-appointment">Book Appointment</button>
            </div>
            <div id="lr-queue-indicator">
                <span id="lr-queue-text"></span>
                <button type="button" id="lr-queue-clear" title="Cancel queued">Cancel</button>
            </div>
            <div id="lr-input-area">
                <textarea id="lr-input" class="lr-untapped" placeholder="Ask me anything..." rows="1"></textarea>
                <button id="lr-send" aria-label="Send">${iconSend}</button>
            </div>
            <div id="lr-branding">
                AI assistant &middot; Confirm prices with clinic
            </div>
        </div>
        <div id="lr-mobile-picker-backdrop" class="lr-picker-backdrop"></div>
        <div id="lr-mobile-picker-sheet" class="lr-picker-sheet" role="dialog" aria-modal="true" aria-label="Select Treatment">
            <div class="lr-picker-handle"></div>
            <div class="lr-picker-header">
                <span class="lr-picker-title">Select Treatment</span>
                <button type="button" id="lr-mobile-picker-close" class="lr-picker-close-btn" aria-label="Close">${iconXSmall}</button>
            </div>
            <div id="lr-mobile-treatment-options" class="lr-picker-sheet-list" role="listbox"></div>
        </div>
    `;
    document.body.appendChild(container);

    const btn = document.getElementById('lr-chat-btn');
    const bubbleEl = document.getElementById('lr-teaser-bubble');
    const bubbleCloseBtn = document.getElementById('lr-bubble-close');
    const win = document.getElementById('lr-chat-window');
    const backdrop = document.getElementById('lr-backdrop');
    const closeBtn = document.getElementById('lr-close');
    const resetBtn = document.getElementById('lr-reset');
    const input = document.getElementById('lr-input');
    const sendBtn = document.getElementById('lr-send');
    const messages = document.getElementById('lr-messages');
    const bookApptBtn = document.getElementById('btn-book-appointment');
    function updatePrivacyLinks() {
        const url = (PRIVACY_URL && PRIVACY_URL.trim() !== "")
            ? PRIVACY_URL.trim()
            : "#";
        document.querySelectorAll('.lr-privacy-link').forEach(link => {
            link.href = url;
        });
    }
    updatePrivacyLinks();
    const legalContainer = document.getElementById('lr-legal-container');
    const actionButtons = document.getElementById('lr-action-buttons');
    const queueIndicator = document.getElementById('lr-queue-indicator');
    const queueTextEl = document.getElementById('lr-queue-text');
    const queueClearBtn = document.getElementById('lr-queue-clear');
    const inputArea = document.getElementById('lr-input-area');
    const confirmModal = document.getElementById('lr-confirm-modal');
    const confirmCancel = document.getElementById('lr-confirm-cancel');
    const confirmYes = document.getElementById('lr-confirm-yes');

    const leadForm = document.getElementById('lr-lead-form');
    const leadNameEl = document.getElementById('lr-lead-name');
    const leadContactEl = document.getElementById('lr-lead-contact');
    const leadTreatmentEl = document.getElementById('lr-lead-treatment');
    const leadNotesEl = document.getElementById('lr-lead-notes');
    const leadConsentEl = document.getElementById('lr-lead-consent');
    const leadErrorEl = document.getElementById('lr-lead-error');
    const leadSubmitBtn = document.getElementById('lr-lead-submit');
    const leadCloseBtn = document.getElementById('lr-lead-close');

    // Custom Treatment Picker Elements
    const leadTreatmentTriggerBtn = document.getElementById('lr-lead-treatment-btn');
    const leadTreatmentLabel = document.getElementById('lr-lead-treatment-label');
    const desktopTreatmentDropdown = document.getElementById('lr-desktop-treatment-dropdown');
    const desktopTreatmentOptions = document.getElementById('lr-desktop-treatment-options');
    const mobilePickerBackdrop = document.getElementById('lr-mobile-picker-backdrop');
    const mobilePickerSheet = document.getElementById('lr-mobile-picker-sheet');
    const mobilePickerCloseBtn = document.getElementById('lr-mobile-picker-close');
    const mobileTreatmentOptions = document.getElementById('lr-mobile-treatment-options');

    const goldTickSvg = `<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="var(--lr-accent, #C0A060)" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><polyline points="20 6 9 17 4 12"></polyline></svg>`;

    function escapeHtml(str) {
        if (!str) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#39;');
    }

    function dismissKeyboard() {
        if (document.activeElement && typeof document.activeElement.blur === 'function') {
            document.activeElement.blur();
        }
        if (leadNameEl) leadNameEl.blur();
        if (leadContactEl) leadContactEl.blur();
        if (leadNotesEl) leadNotesEl.blur();
        if (input) input.blur();
    }

    function selectTreatment(val) {
        leadTreatmentEl.value = val || "";
        if (val) {
            leadTreatmentLabel.textContent = val;
            leadTreatmentLabel.classList.remove('lr-placeholder');
        } else {
            leadTreatmentLabel.textContent = "Treatment (optional)";
            leadTreatmentLabel.classList.add('lr-placeholder');
        }

        // Update selected class and ticks
        const allOptions = document.querySelectorAll('.lr-treatment-option');
        allOptions.forEach(opt => {
            const optVal = opt.getAttribute('data-value') || "";
            const isMatch = optVal === (val || "");
            if (isMatch) {
                opt.classList.add('lr-selected');
                opt.setAttribute('aria-selected', 'true');
            } else {
                opt.classList.remove('lr-selected');
                opt.setAttribute('aria-selected', 'false');
            }
        });

        closeTreatmentPicker();
    }

    function resetTreatmentPicker() {
        selectTreatment("");
    }

    function alignMobileSheet() {
        if (!isMobileView()) return;
        if (!mobilePickerSheet || !mobilePickerSheet.classList.contains('lr-open')) return;
        if (window.visualViewport) {
            const vv = window.visualViewport;
            const bottomGap = Math.max(0, window.innerHeight - (vv.offsetTop + vv.height));
            mobilePickerSheet.style.bottom = bottomGap + 'px';
        } else {
            mobilePickerSheet.style.bottom = '0px';
        }
    }

    function isTreatmentPickerOpen() {
        const isDesktopOpen = desktopTreatmentDropdown && desktopTreatmentDropdown.classList.contains('lr-open');
        const isMobileOpen = mobilePickerSheet && mobilePickerSheet.classList.contains('lr-open');
        return Boolean(isDesktopOpen || isMobileOpen);
    }

    function openTreatmentPicker() {
        const wasOpen = isTreatmentPickerOpen();
        // Keyboard should never cover it: dismiss virtual keyboard immediately
        dismissKeyboard();
        resetChatViewport();

        leadTreatmentTriggerBtn.classList.add('lr-active');
        leadTreatmentTriggerBtn.setAttribute('aria-expanded', 'true');

        if (isMobileView()) {
            mobilePickerBackdrop.classList.add('lr-visible');
            mobilePickerSheet.classList.add('lr-open');
            alignMobileSheet();
            const selectedOpt = mobileTreatmentOptions ? mobileTreatmentOptions.querySelector('.lr-treatment-option.lr-selected') : null;
            if (selectedOpt) {
                setTimeout(() => {
                    try { selectedOpt.scrollIntoView({ block: 'nearest' }); } catch (e) {}
                }, 60);
            }
        } else {
            desktopTreatmentDropdown.classList.add('lr-open');
            const selectedOpt = desktopTreatmentOptions ? desktopTreatmentOptions.querySelector('.lr-treatment-option.lr-selected') : null;
            if (selectedOpt) {
                setTimeout(() => {
                    try { selectedOpt.scrollIntoView({ block: 'nearest' }); } catch (e) {}
                }, 60);
            }
        }
        if (!wasOpen) pushHistoryLayer('picker');
    }

    function closeTreatmentPicker(fromPopstate) {
        const wasOpen = isTreatmentPickerOpen();
        if (leadTreatmentTriggerBtn) {
            leadTreatmentTriggerBtn.classList.remove('lr-active');
            leadTreatmentTriggerBtn.setAttribute('aria-expanded', 'false');
        }
        if (desktopTreatmentDropdown) desktopTreatmentDropdown.classList.remove('lr-open');
        if (mobilePickerSheet) mobilePickerSheet.classList.remove('lr-open');
        if (mobilePickerBackdrop) mobilePickerBackdrop.classList.remove('lr-visible');
        if (wasOpen && fromPopstate !== true) {
            popHistoryLayers(1);
        }
    }

    function toggleTreatmentPicker() {
        if (isTreatmentPickerOpen()) {
            closeTreatmentPicker();
        } else {
            openTreatmentPicker();
        }
    }

    function populateTreatmentDropdown() {
        const items = [
            { label: "Treatment (optional)", value: "" },
            ...LEAD_FORM_TREATMENTS.map(t => ({ label: t, value: t }))
        ];

        const currentVal = leadTreatmentEl ? (leadTreatmentEl.value || "") : "";

        function createOptionHtml(item) {
            const isSelected = item.value === currentVal;
            return `
                <div class="lr-treatment-option ${isSelected ? 'lr-selected' : ''}" data-value="${escapeHtml(item.value)}" role="option" aria-selected="${isSelected ? 'true' : 'false'}" tabindex="0">
                    <span class="lr-option-name">${escapeHtml(item.label)}</span>
                    <span class="lr-option-tick">${goldTickSvg}</span>
                </div>
            `;
        }

        const optionsHtml = items.map(createOptionHtml).join('');
        if (desktopTreatmentOptions) desktopTreatmentOptions.innerHTML = optionsHtml;
        if (mobileTreatmentOptions) mobileTreatmentOptions.innerHTML = optionsHtml;

        const bindOptions = (container) => {
            if (!container) return;
            container.querySelectorAll('.lr-treatment-option').forEach(opt => {
                opt.addEventListener('click', (e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    const val = opt.getAttribute('data-value') || "";
                    selectTreatment(val);
                });
                opt.addEventListener('keydown', (e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                        e.preventDefault();
                        e.stopPropagation();
                        const val = opt.getAttribute('data-value') || "";
                        selectTreatment(val);
                    }
                });
            });
        };

        bindOptions(desktopTreatmentOptions);
        bindOptions(mobileTreatmentOptions);
    }

    if (leadTreatmentTriggerBtn) {
        leadTreatmentTriggerBtn.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            toggleTreatmentPicker();
        });
    }

    if (mobilePickerCloseBtn) {
        mobilePickerCloseBtn.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeTreatmentPicker();
        });
    }

    if (mobilePickerBackdrop) {
        mobilePickerBackdrop.addEventListener('click', (e) => {
            e.preventDefault();
            e.stopPropagation();
            closeTreatmentPicker();
        });
    }

    document.addEventListener('click', (e) => {
        if (!desktopTreatmentDropdown || !desktopTreatmentDropdown.classList.contains('lr-open')) return;
        if (!desktopTreatmentDropdown.contains(e.target) && !leadTreatmentTriggerBtn.contains(e.target)) {
            closeTreatmentPicker();
        }
    });

    document.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeTreatmentPicker();
        }
    });

    if (leadNameEl) leadNameEl.addEventListener('focus', closeTreatmentPicker);
    if (leadContactEl) leadContactEl.addEventListener('focus', closeTreatmentPicker);
    if (leadNotesEl) leadNotesEl.addEventListener('focus', closeTreatmentPicker);

    if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', alignMobileSheet);
        window.visualViewport.addEventListener('scroll', alignMobileSheet);
    }

    // Populate treatment options immediately with default list
    populateTreatmentDropdown();

    let isOpen = false;
    let _maxVvHeight = 0;
    let lrHistoryDepth = 0;
    let ignoringPopstateCount = 0;

    function pushHistoryLayer(layer) {
        lrHistoryDepth++;
        try {
            history.pushState({ __lrWidget: true, layer: layer, depth: lrHistoryDepth }, '');
        } catch (e) {}
    }

    function popHistoryLayers(count = 1) {
        if (count <= 0 || lrHistoryDepth <= 0) return;
        const toPop = Math.min(count, lrHistoryDepth);
        lrHistoryDepth -= toPop;
        ignoringPopstateCount++;
        try {
            history.go(-toPop);
        } catch (e) {
            ignoringPopstateCount = Math.max(0, ignoringPopstateCount - 1);
        }
    }

    function openConfirmModal() {
        if (!confirmModal || confirmModal.style.display === 'flex') return;
        confirmModal.style.display = 'flex';
        pushHistoryLayer('confirm');
    }

    function closeConfirmModal(fromPopstate) {
        if (!confirmModal || confirmModal.style.display !== 'flex') return;
        confirmModal.style.display = 'none';
        if (fromPopstate !== true) {
            popHistoryLayers(1);
        }
    }

    window.addEventListener('popstate', () => {
        if (ignoringPopstateCount > 0) {
            ignoringPopstateCount--;
            return;
        }
        if (lrHistoryDepth <= 0) return;
        lrHistoryDepth--;

        if (isTreatmentPickerOpen()) {
            closeTreatmentPicker(true);
        } else if (confirmModal && confirmModal.style.display === 'flex') {
            closeConfirmModal(true);
        } else if (leadForm && leadForm.classList.contains('lr-visible')) {
            hideLeadForm(true);
        } else if (isOpen) {
            closeChat(true);
        }
    });

    fetch(CONFIG_URL)
        .then(res => res.json())
        .then(data => {
            if (data.client_name) { CLIENT_NAME = data.client_name; document.getElementById('lr-client-name-display').innerText = CLIENT_NAME; }
            if (data.primary_color) { container.style.setProperty('--lr-primary', data.primary_color); }
            if (data.accent_color) { container.style.setProperty('--lr-accent', data.accent_color); }
            if (typeof data.bot_avatar_image_url !== 'undefined') { BOT_AVATAR_IMAGE_URL = (data.bot_avatar_image_url || "").trim(); }
            if (data.bot_avatar_letter) {
                BOT_AVATAR_LETTER = data.bot_avatar_letter;
                if (!BOT_AVATAR_IMAGE_URL) {
                    container.querySelectorAll('.lr-bot-avatar').forEach(el => {
                        if (el.tagName === 'DIV') el.textContent = BOT_AVATAR_LETTER;
                    });
                }
            }
            if (data.teaser_bubble_text) {
                const bubbleTextEl = document.getElementById('lr-bubble-text');
                if (bubbleTextEl) bubbleTextEl.textContent = data.teaser_bubble_text;
            }
            if (data.powered_by_text) {
                const poweredEl = document.getElementById('lr-powered-badge');
                if (poweredEl) poweredEl.textContent = data.powered_by_text;
            }
            if (data.legal_notice_text) {
                const legalEl = document.getElementById('lr-legal-text');
                if (legalEl) legalEl.textContent = data.legal_notice_text;
            }
            if (data.footer_notice_text) {
                const footerEl = document.getElementById('lr-branding');
                if (footerEl) footerEl.textContent = data.footer_notice_text;
            }
            if (data.quick_actions && Array.isArray(data.quick_actions)) {
                QUICK_ACTIONS = data.quick_actions.filter(a => a.toLowerCase() !== "book appointment");
            }
            if (data.welcome_message) WELCOME_MESSAGE = data.welcome_message;
            if (data.instant_answers) INSTANT_ANSWERS = data.instant_answers;
            if (typeof data.booking_url !== 'undefined') {
                BOOKING_URL = (data.booking_url || "").trim();
            }
            if (typeof data.privacy_url !== 'undefined' && (data.privacy_url || "").trim() !== "") {
                PRIVACY_URL = data.privacy_url.trim();
                updatePrivacyLinks();
            }
            if (data.lead_form_treatments && Array.isArray(data.lead_form_treatments)) {
                LEAD_FORM_TREATMENTS = data.lead_form_treatments;
                populateTreatmentDropdown();
            }
            if (typeof data.max_session_limit === 'number') MAX_SESSION_LIMIT = data.max_session_limit;
            if (typeof data.max_daily_limit === 'number') MAX_DAILY_LIMIT = data.max_daily_limit;
            if (data.limit_reached_message) LIMIT_REACHED_MESSAGE = data.limit_reached_message;
            checkLimits();
        })
        .catch(err => console.log("Using default config", err));

    // Auto-resize function for the lead notes textarea (like the chat input)
    leadNotesEl.addEventListener('input', function() {
        this.style.height = '60px'; // Reset to base height
        this.style.height = Math.min(this.scrollHeight, 140) + 'px'; // Grow up to 140px
        // If it hits max height, allow scrolling (though scrollbar is hidden, it'll scroll smoothly)
        if (this.scrollHeight > 140) {
            this.style.overflowY = 'auto';
        } else {
            this.style.overflowY = 'hidden';
        }
    });

    function checkLimits(pendingCount = 0) {
        const today = new Date().toISOString().split('T')[0];
        let limitData = {};
        try { limitData = JSON.parse(safeGet(localStorage, "ranfie_limit_data") || "{}"); } catch (e) { limitData = {}; }
        if (limitData.date !== today) { limitData = { date: today, count: 0 }; safeSet(localStorage, "ranfie_limit_data", JSON.stringify(limitData)); }
        if ((limitData.count || 0) + pendingCount >= MAX_DAILY_LIMIT || sessionCount + pendingCount >= MAX_SESSION_LIMIT) {
            input.disabled = true; sendBtn.disabled = true;
            input.placeholder = LIMIT_REACHED_MESSAGE;
            return false;
        }
        return true;
    }

    function incrementLimits() {
        sessionCount++;
        const today = new Date().toISOString().split('T')[0];
        let limitData = {};
        try { limitData = JSON.parse(safeGet(localStorage, "ranfie_limit_data") || "{}"); } catch (e) { limitData = {}; }
        limitData.count = (limitData.count || 0) + 1;
        safeSet(localStorage, "ranfie_limit_data", JSON.stringify(limitData));
        checkLimits();
    }

    // ---------- SCROLL HELPERS ----------

    // Returns true if the user is scrolled to within 150px of the bottom.
    // Used to decide whether auto-scrolling is appropriate — if the user
    // has intentionally scrolled up to read earlier messages, we leave them there.
    function isUserNearBottom() {
        const threshold = 150;
        return (messages.scrollHeight - messages.scrollTop - messages.clientHeight) < threshold;
    }

    function scrollToBottom(smooth = true) {
        requestAnimationFrame(() => {
            if (smooth) {
                messages.scrollTo({ top: messages.scrollHeight, behavior: 'smooth' });
            } else {
                messages.scrollTop = messages.scrollHeight;
            }
        });
    }

    // Conditionally scroll to bottom — only if the user hasn't scrolled up.
    function scrollToBottomIfNear(smooth = true) {
        if (isUserNearBottom()) {
            scrollToBottom(smooth);
        }
    }

    function scrollMessageIntoView(msgRow) {
        if (!msgRow) return;
        requestAnimationFrame(() => {
            const containerHeight = messages.clientHeight;
            const msgTop = msgRow.offsetTop;
            const msgBottom = msgTop + msgRow.offsetHeight;
            const maxScroll = Math.max(0, messages.scrollHeight - containerHeight);

            // Position user's message comfortably in view with ~160px visible below it
            // for the bot's response, exactly matching the position shown in Photo 2.
            const targetScroll = Math.max(0, msgBottom - containerHeight + 160);

            if (targetScroll > 0) {
                const finalScroll = Math.min(targetScroll, maxScroll);
                messages.scrollTo({
                    top: finalScroll,
                    behavior: 'smooth'
                });
            } else if (messages.scrollTop > msgTop) {
                messages.scrollTo({
                    top: Math.max(0, msgTop - 12),
                    behavior: 'smooth'
                });
            }
            // If message is already fully in view (e.g. initial questions), no scrolling needed!
        });
    }

    // Conditionally scroll message into view — only if the user hasn't scrolled up.
    function scrollMessageIntoViewIfNear(msgRow) {
        if (isUserNearBottom()) {
            scrollMessageIntoView(msgRow);
        }
    }

    // ---------- MOBILE DETECTION & BODY SCROLL LOCK ----------
    function isMobileView() {
        return window.innerWidth <= 480;
    }

    function lockBodyScroll() {
        if (!isMobileView()) return;
        if (document.body.style.position === 'fixed') return;
        const scrollY = window.scrollY || window.pageYOffset || 0;
        document.body.dataset.lrScrollY = String(scrollY);
        document.body.style.position = 'fixed';
        document.body.style.top = `-${scrollY}px`;
        document.body.style.left = '0';
        document.body.style.right = '0';
        document.body.style.width = '100%';
    }

    function unlockBodyScroll() {
        if (!isMobileView()) return;
        const hasLock = document.body.dataset.lrScrollY !== undefined;
        const scrollY = parseInt(document.body.dataset.lrScrollY || '0', 10);
        document.body.style.position = '';
        document.body.style.top = '';
        document.body.style.left = '';
        document.body.style.right = '';
        document.body.style.width = '';
        delete document.body.dataset.lrScrollY;
        if (hasLock) window.scrollTo(0, scrollY);
    }

    // ---------- KEYBOARD-AWARE SIZING (mobile) ----------
    function adjustChatForViewport() {
        if (!isOpen) return;
        if (!isMobileView()) return;
        const vv = window.visualViewport;
        if (!vv) return;

        // Track the tallest viewport seen in this session to detect keyboard reliably
        if (!_maxVvHeight) _maxVvHeight = vv.height;
        _maxVvHeight = Math.max(_maxVvHeight, vv.height);
        const isKeyboardOpen = (_maxVvHeight - vv.height) > 150;

        if (isKeyboardOpen) {
            win.classList.add('lr-keyboard-open');
            win.style.top = vv.offsetTop + 'px';
            win.style.bottom = 'auto';
            win.style.height = vv.height + 'px';
            win.style.maxHeight = 'none';
            setTimeout(() => { scrollToBottomIfNear(false); }, 20);
        } else {
            resetChatViewport();
        }
    }

    function resetChatViewport() {
        win.classList.remove('lr-keyboard-open');
        win.style.top = '';
        win.style.bottom = '';
        win.style.height = '';
        win.style.maxHeight = '';
    }

    if (window.visualViewport) {
        window.visualViewport.addEventListener('resize', adjustChatForViewport);
        window.visualViewport.addEventListener('scroll', adjustChatForViewport);
    }

    const BUBBLE_SHOWN_KEY = "lr_bubble_shown";
    let bubbleShowTimer = null;
    let bubbleHideTimer = null;

    function dismissBubble() {
        if (!bubbleEl) return;
        bubbleEl.classList.remove('lr-bubble-visible');
        if (bubbleHideTimer) {
            clearTimeout(bubbleHideTimer);
            bubbleHideTimer = null;
        }
    }

    function initTeaserBubble() {
        if (!bubbleEl) return;
        // Only shows once per visit
        if (sessionStorage.getItem(BUBBLE_SHOWN_KEY) === "true") return;

        bubbleShowTimer = setTimeout(() => {
            // Never shows while the chat is open
            if (isOpen) return;

            sessionStorage.setItem(BUBBLE_SHOWN_KEY, "true");
            bubbleEl.classList.add('lr-bubble-visible');

            // Fades away on its own after about 8 seconds
            bubbleHideTimer = setTimeout(() => {
                dismissBubble();
            }, 8000);
        }, 4000);
    }

    // ---------- OPEN / CLOSE ----------
    function openChat() {
        if (isOpen) return;
        if (bubbleShowTimer) {
            clearTimeout(bubbleShowTimer);
            bubbleShowTimer = null;
        }
        dismissBubble();
        sessionStorage.setItem(BUBBLE_SHOWN_KEY, "true");
        isOpen = true;
        safeSet(sessionStorage, CHAT_OPEN_KEY, "true");
        if (history.state && history.state.__lrWidget) {
            lrHistoryDepth = 1;
            try { history.replaceState({ __lrWidget: true, layer: 'chat', depth: 1 }, ''); } catch (e) {}
        } else {
            pushHistoryLayer('chat');
        }
        win.classList.add('lr-open');
        btn.classList.add('lr-hidden');

        if (isMobileView()) {
            lockBodyScroll();
            backdrop.classList.add('lr-visible');
        }

        const isAgreed = safeGet(localStorage, NOTICE_ACCEPTED_KEY) === "true";
        const hasAssistantMsg = chatLog.some(m => m.role === 'assistant');
        if (isAgreed && !hasAssistantMsg && !isTypingGreeting) {
            isTypingGreeting = true;
            simulateBotTyping(WELCOME_MESSAGE, true);
        }

        updateTimestamps();

        // Bring the latest message into view once the open animation settles
        setTimeout(() => {
            scrollToBottom(false);
            if (isMobileView()) adjustChatForViewport();
        }, 320);
    }

    function closeChat(fromPopstate) {
        if (!isOpen) return;
        isOpen = false;
        safeSet(sessionStorage, CHAT_OPEN_KEY, "false");
        closeTreatmentPicker(true);
        closeConfirmModal(true);
        hideLeadForm(true);
        win.classList.remove('lr-open');
        btn.classList.remove('lr-hidden');

        if (isMobileView()) {
            backdrop.classList.remove('lr-visible');
            unlockBodyScroll();
        }

        resetChatViewport();

        if (document.activeElement === input) input.blur();
        if (fromPopstate !== true && lrHistoryDepth > 0) {
            popHistoryLayers(lrHistoryDepth);
        }
    }

    btn.onclick = (e) => { e.stopPropagation(); if (isOpen) { closeChat(); } else { openChat(); } };
    if (bubbleEl) {
        bubbleEl.onclick = (e) => {
            e.stopPropagation();
            dismissBubble();
            openChat();
        };
    }
    if (bubbleCloseBtn) {
        bubbleCloseBtn.onclick = (e) => {
            e.stopPropagation();
            dismissBubble();
        };
    }
    closeBtn.onclick = closeChat;
    // Clicking anywhere outside the window closes it (on desktop this is the "click-outside" behaviour;
    // on mobile this is the "tap the dark backdrop" behaviour — same handler, no duplication).
    document.addEventListener('click', (e) => {
        if (isOpen && !win.contains(e.target) && !btn.contains(e.target) && !backdrop.contains(e.target)) {
            // backdrop click is handled here too since it's outside the window
            closeChat();
        } else if (isOpen && backdrop.contains(e.target)) {
            closeChat();
        }
    });
    win.addEventListener('click', (e) => e.stopPropagation());

    function resizeInput() { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 120) + 'px'; }
    input.addEventListener('input', resizeInput);
    input.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage(); } });
    sendBtn.onclick = sendMessage;

    function getTime() {
        return Date.now();
    }

    function formatExactTime(ts) {
        try {
            const d = new Date(ts);
            return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
        } catch (e) {
            return '';
        }
    }

    function formatRelativeTime(ts) {
        if (typeof ts !== 'number' || !Number.isFinite(ts)) {
            return (typeof ts === 'string' && ts.trim()) ? ts : 'Just now';
        }
        const nowMs = Date.now();
        const diffSec = Math.max(0, Math.floor((nowMs - ts) / 1000));
        if (diffSec < 60) return 'Just now';
        const diffMin = Math.floor(diffSec / 60);
        if (diffMin === 1) return '1 min ago';
        if (diffMin < 60) return `${diffMin} mins ago`;

        const now = new Date(nowMs);
        const sent = new Date(ts);
        const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
        const yesterdayStart = todayStart - 86400000;

        if (ts >= todayStart) {
            const diffHr = Math.floor(diffMin / 60);
            return diffHr === 1 ? '1 hour ago' : `${diffHr} hours ago`;
        }
        if (ts >= yesterdayStart) {
            return 'Yesterday';
        }
        const sentDayStart = new Date(sent.getFullYear(), sent.getMonth(), sent.getDate()).getTime();
        const diffDays = Math.max(2, Math.round((todayStart - sentDayStart) / 86400000));
        if (diffDays < 7) return `${diffDays} days ago`;
        return sent.toLocaleDateString([], { month: 'short', day: 'numeric' });
    }

    function updateTimestamps() {
        if (!messages) return;
        const els = messages.querySelectorAll('.lr-timestamp[data-ts]');
        els.forEach(el => {
            const ts = Number(el.getAttribute('data-ts'));
            if (!Number.isFinite(ts)) return;
            const nextText = formatRelativeTime(ts);
            if (el.textContent !== nextText) {
                el.textContent = nextText;
            }
        });
    }

    setInterval(updateTimestamps, 15000);
    document.addEventListener('visibilitychange', () => {
        if (!document.hidden) updateTimestamps();
    });

    function formatText(text) {
        if (!text) return "";
        let cleanText = text.replace(/<[^>]*>?/gm, function(match) { if (match.includes('<li>')) return '- '; return ''; });
        let html = cleanText.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
        html = html.replace(/\[([^\]]+)\]\(([^)]*)\)?/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
        html = html.replace(/^\s*[-*•]\s*(.*)$/gm, "<li>$1</li>");
        html = html.replace(/([£$€]\s?[\d,]+(?:\.\d{1,2})?)/g, '<strong>$1</strong>');
        html = html.replace(/([a-zA-Z0-9._-]+@[a-zA-Z0-9._-]+\.[a-zA-Z0-9_-]+)/g, '<strong>$1</strong>');
        html = html.replace(/\b(0\d{2,4}[\s-]?\d{3,4}[\s-]?\d{3,4})\b/g, '<strong>$1</strong>');
        html = html.replace(/\*\*([^*]+)(?:\*\*|$)/g, "<strong>$1</strong>");
        html = html.replace(/(?:^|[^\*])\*([^*]+)(?:\*|$)/g, "<em>$1</em>");
        html = html.replace(/<strong><strong>(.*?)<\/strong><\/strong>/g, '<strong>$1</strong>');
        html = html.replace(/\n/g, "<br>");
        html = html.replace(/(<br>){2,}/g, "<br>");
        html = html.replace(/<\/li>\s*(?:<br>\s*)*<li>/g, "</li><li>");
        html = html.replace(/<li><\/li>/g, "<li>&#8203;</li>");
        html = html.replace(/(?:<li>.*?<\/li>)+/gs, (m) => `<ul>${m}</ul>`);
        html = html.replace(/(?:<br>\s*)*<ul>/g, "<ul>");
        html = html.replace(/<\/ul>(?:\s*<br>)*/g, "</ul><br>");
        return html;
    }

    function buildBubbleInner(role, text, time, sources, hasCallbackOffer = false, isError = false, hasBookingChoice = false) {
        const hasSrc = role === 'bot' && sources && sources.length > 0;
        let html = `<div class="lr-msg-text${isError ? ' lr-msg-error' : ''}">${formatText(text)}`;
        if (hasCallbackOffer) {
            html += `<div class="lr-callback-offer"><button type="button" class="lr-callback-offer-btn">Request a callback</button></div>`;
        }
        if (hasBookingChoice && BOOKING_URL && BOOKING_URL.trim() !== "") {
            html += `<div class="lr-booking-choices"><a href="${escapeHtml(BOOKING_URL.trim())}" target="_blank" rel="noopener noreferrer" class="lr-booking-choice-btn lr-booking-choice-primary">Book online</a>`;
            if (!leadSubmitted) {
                html += `<button type="button" class="lr-booking-choice-btn lr-booking-choice-secondary">Ask the clinic to contact me</button>`;
            }
            html += `</div>`;
        }
        html += `<span class="lr-pad ${hasSrc ? 'lr-has-src' : ''}"></span></div>`;
        html += `<div class="lr-msg-footer">`;
        if (hasSrc) {
            const formatted = sources.map(s => {
                const url = s.split(' ')[0];
                return url.startsWith("http") ? `<a href="${url}" target="_blank">${s}</a>` : `<span>${s}</span>`;
            }).join("");
            html += `<details class="lr-sources-details"><summary class="lr-sources-summary">Sources <svg class="lr-source-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 12 15 18 9"></polyline></svg></summary><div class="lr-sources-list">${formatted}</div></details>`;
        }
        const tsAttr = (typeof time === 'number' && Number.isFinite(time))
            ? ` data-ts="${time}" title="${escapeHtml(formatExactTime(time))}"`
            : '';
        html += `<div class="lr-timestamp"${tsAttr}>${escapeHtml(formatRelativeTime(time))}</div></div>`;
        return html;
    }

    function renderMessage(role, text, time, sources = [], hasCallbackOffer = false, isError = false, hasBookingChoice = false) {
        if (role === 'system') {
            const row = document.createElement('div');
            row.className = 'lr-system-msg-row';
            row.innerHTML = `<div class="lr-system-msg">${text}</div>`;
            messages.appendChild(row);
            return row;
        }
        const uiRole = role === 'user' ? 'user' : 'bot';
        const row = document.createElement('div');
        row.className = `lr-msg-row ${uiRole}`;
        const avatar = uiRole === 'user' ? '' : getBotAvatarHtml();
        row.innerHTML = avatar + `<div class="lr-msg ${uiRole}">${buildBubbleInner(uiRole, text, time, sources, hasCallbackOffer, isError, hasBookingChoice)}</div>`;
        messages.appendChild(row);

        if (hasCallbackOffer) {
            const cbBtn = row.querySelector('.lr-callback-offer-btn');
            if (cbBtn) {
                cbBtn.onclick = () => showLeadForm("Request a callback");
            }
        }
        if (hasBookingChoice) {
            const contactBtn = row.querySelector('.lr-booking-choice-secondary');
            if (contactBtn) {
                contactBtn.onclick = () => showLeadForm("Request an appointment");
            }
        }
        return row;
    }

    function saveChat() { safeSet(localStorage, CHAT_LOG_KEY, JSON.stringify(chatLog)); }

    function rebuildConversationHistory() {
        conversationHistory = chatLog
            .filter(m => m.role !== 'system' && !m.isError)
            .map(msg => ({ role: msg.role, content: msg.content }));
    }

    const svgIcons = {
        "book appointment": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>`,
        "book visit": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect><line x1="16" y1="2" x2="16" y2="6"></line><line x1="8" y1="2" x2="8" y2="6"></line><line x1="3" y1="10" x2="21" y2="10"></line></svg>`,
        "treatment pricing": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path></svg>`,
        "emergency dentist": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><path d="M19 8h-2v3h-3v2h3v3h2v-3h3v-2h-3V8z"></path><path d="M12 22H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v10"></path></svg>`,
        "opening hours": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>`,
        "default": `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"></polyline></svg>`
    };

    function renderQuickActions() {
        if (QUICK_ACTIONS.length === 0 || document.getElementById('lr-initial-chips')) return;
        const chipsRow = document.createElement('div');
        chipsRow.className = 'lr-quick-actions';
        chipsRow.id = 'lr-initial-chips';
        QUICK_ACTIONS.forEach((action) => {
            const chip = document.createElement('button');
            chip.className = 'lr-action-chip';
            const lowerAction = action.toLowerCase();
            const iconSvg = svgIcons[lowerAction] || svgIcons["default"];
            chip.innerHTML = `${iconSvg} <span>${action}</span>`;
            chip.onclick = () => {
                const existingChips = document.getElementById('lr-initial-chips');
                if (existingChips) existingChips.remove();
                let instantResponse = null;
                if (INSTANT_ANSWERS && Object.keys(INSTANT_ANSWERS).length > 0) {
                    for (const key in INSTANT_ANSWERS) {
                        const data = INSTANT_ANSWERS[key];
                        if (data.keywords.some(kw => lowerAction.includes(kw))) { instantResponse = data.response; break; }
                    }
                }
                let showBookingChoice = false;
                if (lowerAction.includes("book appointment") || lowerAction.includes("book visit")) {
                    if (BOOKING_URL && BOOKING_URL.trim() !== "") {
                        instantResponse = "How would you like to book? You can book online or ask the clinic to contact you.";
                        showBookingChoice = true;
                    } else {
                        instantResponse = "I've opened the booking request form below. Please enter your details and the clinic will contact you to confirm your appointment time.";
                        showLeadForm("Request an appointment");
                    }
                } else if (!instantResponse) {
                    // Fall through to backend RAG / fast-path if config hasn't loaded yet
                }
                if (instantResponse) {
                    const t = getTime();
                    const userRow = renderMessage('user', action, t);
                    chatLog.push({ role: 'user', content: action, time: t });
                    const bt = getTime();
                    renderMessage('bot', instantResponse, bt, [], false, false, showBookingChoice);
                    chatLog.push({ role: 'assistant', content: instantResponse, time: bt, hasBookingChoice: showBookingChoice });
                    saveChat();
                    rebuildConversationHistory();
                    scrollMessageIntoView(userRow);
                    incrementLimits();
                } else {
                    input.value = action;
                    sendMessage();
                }
            };
            chipsRow.appendChild(chip);
        });
        messages.appendChild(chipsRow);
    }

    function simulateBotTyping(text, showQuickActions = false) {
        const timeNow = getTime();
        chatLog.push({ role: 'assistant', content: text, time: timeNow });
        saveChat();
        rebuildConversationHistory();
        const botRow = document.createElement('div');
        botRow.className = 'lr-msg-row bot';
        const botDiv = document.createElement('div');
        botDiv.className = 'lr-msg bot lr-typing-bubble';
        botDiv.innerHTML = '<div class="lr-luxury-thinking">Thinking...</div>';
        botRow.innerHTML = getBotAvatarHtml();
        botRow.appendChild(botDiv);
        messages.appendChild(botRow);

        setTimeout(() => {
            botDiv.classList.remove('lr-typing-bubble');
            botDiv.innerHTML = buildBubbleInner('bot', text, timeNow, []);
            if (showQuickActions) renderQuickActions();
        }, 300);
    }

    // ---------- LEAD FORM LOGIC ----------
    const EMAIL_RE = /^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$/;

    function detectContactType(val) {
        val = (val || '').trim();
        if (EMAIL_RE.test(val)) return 'email';
        const digits = val.replace(/\D/g, '');
        if (digits.length >= 7 && digits.length <= 15 && /^[\d\s\-+()]+$/.test(val)) return 'phone';
        return null;
    }

    function showLeadForm(title = "Request an appointment") {
        if (leadSubmitted) return;
        const titleEl = document.querySelector('.lr-lead-form-title');
        if (titleEl) titleEl.textContent = title;
        if (leadForm.classList.contains('lr-visible')) return;
        leadForm.classList.add('lr-visible');
        pushHistoryLayer('form');
        actionButtons.style.display = 'none';
        inputArea.style.display = 'none';
        leadErrorEl.textContent = "";
        setTimeout(() => {
            if (!isMobileView()) {
                try { leadNameEl.focus(); } catch (e) {}
            }
            scrollToBottomIfNear(true);
        }, 100);
    }

    function hideLeadForm(fromPopstate) {
        if (!leadForm.classList.contains('lr-visible')) return;
        const pickerWasOpen = isTreatmentPickerOpen();
        closeTreatmentPicker(true);
        leadForm.classList.remove('lr-visible');
        actionButtons.style.display = (leadSubmitted && !(BOOKING_URL && BOOKING_URL.trim() !== "")) ? 'none' : 'flex';
        inputArea.style.display = 'flex';
        if (fromPopstate !== true) {
            popHistoryLayers(pickerWasOpen ? 2 : 1);
        }
    }

    leadCloseBtn.onclick = hideLeadForm;

    if (bookApptBtn) {
        bookApptBtn.onclick = () => {
            if (BOOKING_URL && BOOKING_URL.trim() !== "") {
                const bt = getTime();
                const choiceMsg = "How would you like to book? You can book online or ask the clinic to contact you.";
                renderMessage('bot', choiceMsg, bt, [], false, false, true);
                chatLog.push({ role: 'assistant', content: choiceMsg, time: bt, hasBookingChoice: true });
                saveChat();
                rebuildConversationHistory();
                scrollToBottom(true);
            } else {
                showLeadForm("Request an appointment");
            }
        };
    }

    leadSubmitBtn.onclick = async () => {
        const name = leadNameEl.value.trim();
        const contact = leadContactEl.value.trim();
        const treatment = leadTreatmentEl.value;
        const notes = leadNotesEl.value.trim();
        const consent = leadConsentEl.checked;
        leadErrorEl.textContent = "";
        if (!name) { leadErrorEl.textContent = "Please enter your first name."; return; }
        if (!contact) { leadErrorEl.textContent = "Please enter your phone or email."; return; }
        const contactType = detectContactType(contact);
        if (!contactType) { leadErrorEl.textContent = "Please enter a valid phone number or email."; return; }
        if (!consent) { leadErrorEl.textContent = "Please tick the consent box to continue."; return; }

        leadSubmitBtn.disabled = true;
        leadSubmitBtn.textContent = "Sending...";
        try {
            const res = await fetch(LEAD_API_URL, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ first_name: name, contact, contact_type: contactType, treatment: treatment || null, notes: notes || null, consent, consent_version: CONSENT_VERSION })
            });
            if (!res.ok) {
                if (res.status === 429) leadErrorEl.textContent = "Too many submissions. Please try again in a few minutes.";
                else { const data = await res.json().catch(() => ({})); leadErrorEl.textContent = data.detail || "Something went wrong. Please call us directly."; }
                leadSubmitBtn.disabled = false;
                leadSubmitBtn.textContent = "Send request";
                return;
            }
            leadSubmitted = true;
            safeSet(localStorage, LEAD_SUBMITTED_KEY, "true");
            leadSubmitBtn.disabled = false;
            leadSubmitBtn.textContent = "Send request";
            hideLeadForm();
            const t = getTime();
            const msg = `Thank you, ${name}. We've sent your booking request to the clinic, and they'll contact you to confirm your appointment time.`;
            renderMessage('bot', msg, t);
            chatLog.push({ role: 'assistant', content: msg, time: t });
            saveChat();
            scrollToBottom(true);
            leadNameEl.value = "";
            leadContactEl.value = "";
            resetTreatmentPicker();
            leadNotesEl.value = "";
            leadNotesEl.style.height = '60px'; // Reset textarea height
            leadConsentEl.checked = false;
        } catch (e) {
            leadErrorEl.textContent = "Connection error. Please call us directly.";
            leadSubmitBtn.disabled = false;
            leadSubmitBtn.textContent = "Send request";
        }
    };

    function clearInputHighlight() {
        input.classList.remove('lr-untapped');
        input.removeEventListener('focus', clearInputHighlight);
        input.removeEventListener('pointerdown', clearInputHighlight);
    }

    function setupInputHighlight() {
        input.classList.add('lr-untapped');
        input.removeEventListener('focus', clearInputHighlight);
        input.removeEventListener('pointerdown', clearInputHighlight);
        input.addEventListener('focus', clearInputHighlight, { once: true });
        input.addEventListener('pointerdown', clearInputHighlight, { once: true });
    }

    function updateQueueIndicator() {
        if (!queueIndicator || !queueTextEl) return;
        if (messageQueue.length === 0) {
            queueIndicator.style.display = 'none';
            queueTextEl.textContent = '';
            return;
        }
        queueIndicator.style.display = 'flex';
        if (messageQueue.length === 1) {
            queueTextEl.textContent = `Queued: "${messageQueue[0]}"`;
        } else {
            queueTextEl.textContent = `Queued (${messageQueue.length}): "${messageQueue[0]}"`;
        }
    }

    if (queueClearBtn) {
        queueClearBtn.onclick = () => {
            messageQueue = [];
            updateQueueIndicator();
            checkLimits();
        };
    }

    function loadChat() {
        messages.innerHTML = "";
        const isAgreed = safeGet(localStorage, NOTICE_ACCEPTED_KEY) === "true";
        const saved = safeGet(localStorage, CHAT_LOG_KEY);
        if (!isAgreed) {
            input.disabled = true; sendBtn.disabled = true;
            legalContainer.style.display = "block";
            actionButtons.style.display = "none";
            inputArea.style.display = "none";
            chatLog = [];
            conversationHistory = [];
        } else {
            legalContainer.style.display = "none";
            actionButtons.style.display = (leadSubmitted && !(BOOKING_URL && BOOKING_URL.trim() !== "")) ? 'none' : 'flex';
            inputArea.style.display = "flex";
            input.disabled = false; sendBtn.disabled = false;
            let parsedLog = null;
            if (saved) {
                try {
                    const parsed = JSON.parse(saved);
                    if (Array.isArray(parsed) && parsed.length > 0) parsedLog = parsed;
                } catch (e) { parsedLog = null; }
            }
            if (parsedLog) {
                chatLog = parsedLog;
                rebuildConversationHistory();
                sessionCount = chatLog.filter(m => m.role === 'user').length;
                chatLog.forEach(msg => renderMessage(msg.role, msg.content, msg.time, msg.sources, msg.hasCallbackOffer && !leadSubmitted, Boolean(msg.isError), Boolean(msg.hasBookingChoice)));
                if (!chatLog.some(m => m.role === 'user') && chatLog.some(m => m.role === 'assistant')) {
                    renderQuickActions();
                }
                scrollToBottom(false);
                checkLimits();
                if (chatLog.some(m => m.role === 'user')) {
                    clearInputHighlight();
                } else {
                    setupInputHighlight();
                }
            } else {
                chatLog = [];
                checkLimits();
                setupInputHighlight();
            }
        }
    }

    document.getElementById('lr-inline-agree-btn').onclick = () => {
        safeSet(localStorage, NOTICE_ACCEPTED_KEY, "true");
        legalContainer.style.display = "none";
        actionButtons.style.display = "flex";
        inputArea.style.display = "flex";
        input.disabled = false; sendBtn.disabled = false;
        messages.innerHTML = "";
        chatLog = [];
        isTypingGreeting = true;
        simulateBotTyping(WELCOME_MESSAGE, true);
        checkLimits();
        setupInputHighlight();
    };

    loadChat();
    if (safeGet(sessionStorage, CHAT_OPEN_KEY) === "true") {
        openChat();
    }
    initTeaserBubble();

    resetBtn.onclick = openConfirmModal;
    confirmCancel.onclick = () => closeConfirmModal();
    confirmModal.addEventListener('click', (e) => { if (e.target === confirmModal) closeConfirmModal(); });
    confirmYes.onclick = () => {
        closeConfirmModal();
        generationEpoch++;
        messageQueue = [];
        updateQueueIndicator();
        isGenerating = false;
        if (activeAbortController) {
            try { activeAbortController.abort(); } catch (e) {}
            activeAbortController = null;
        }
        safeRemove(localStorage, CHAT_LOG_KEY);
        safeRemove(localStorage, CALLBACK_OFFERED_KEY);
        safeRemove(localStorage, LEAD_SUBMITTED_KEY);
        callbackOffered = false;
        chatLog = []; conversationHistory = []; sessionCount = 0; isTypingGreeting = false;
        leadSubmitted = false; hideLeadForm();
        actionButtons.style.display = 'flex';
        resetTreatmentPicker();
        loadChat();
        isTypingGreeting = true;
        simulateBotTyping(WELCOME_MESSAGE, true);
        input.value = ""; input.style.height = 'auto';
        setupInputHighlight();
    };

    function sendMessage() {
        clearInputHighlight();
        const text = input.value.trim();
        if (!text) return;
        if (!checkLimits(messageQueue.length)) return;
        input.value = ""; input.style.height = '40px';
        if (isMobileView() && document.activeElement === input) {
            input.blur();
        }

        if (isGenerating) {
            messageQueue.push(text);
            updateQueueIndicator();
            return;
        }
        processMessage(text);
    }

    async function processMessage(text) {
        if (!checkLimits()) return;
        const myEpoch = generationEpoch;
        isGenerating = true;
        incrementLimits();
        const timeNow = getTime();
        const existingChips = document.getElementById('lr-initial-chips');
        if (existingChips) existingChips.remove();

        const userRow = renderMessage('user', text, timeNow);
        chatLog.push({ role: 'user', content: text, time: timeNow });
        saveChat();

        const botRow = document.createElement('div');
        botRow.className = 'lr-msg-row bot';
        const botDiv = document.createElement('div');
        botDiv.className = 'lr-msg bot lr-typing-bubble';
        botDiv.innerHTML = '<div class="lr-luxury-thinking">Thinking...</div>';
        botRow.innerHTML = getBotAvatarHtml();
        botRow.appendChild(botDiv);
        messages.appendChild(botRow);

        scrollMessageIntoView(userRow);

        let accumulatedText = "";
        let currentSources = [];
        let meta = { emergency: false, booking_intent: false, has_booking_link: false };
        let shouldOfferCallback = false;
        let isFirstChunk = true;

        let textQueue = [];
        let isTypingAnimationActive = false;
        let streamDone = false;
        let streamTextNode = null;
        let typedTextSoFar = "";
        let finalized = false;
        let charBudget = 0;
        let lastFrameTime = 0;

        function finalizeTurn() {
            if (finalized) return;
            finalized = true;
            isGenerating = false;
            activeAbortController = null;
            if (myEpoch !== generationEpoch) return;
            checkLimits();
            if (messageQueue.length > 0 && !leadForm.classList.contains('lr-visible')) {
                const nextText = messageQueue.shift();
                updateQueueIndicator();
                processMessage(nextText);
            }
        }

        function startTypewriter(targetNode) {
            if (isTypingAnimationActive) return;
            isTypingAnimationActive = true;
            lastFrameTime = performance.now();
            charBudget = 0;

            function step(now) {
                if (!isTypingAnimationActive || myEpoch !== generationEpoch) {
                    isTypingAnimationActive = false;
                    return;
                }

                const dt = Math.min(now - lastFrameTime, 50);
                lastFrameTime = now;

                if (textQueue.length > 0) {
                    let charsPerSec = 70;
                    if (streamDone) {
                        charsPerSec = Math.max(120, Math.min(260, textQueue.length * 4));
                    } else if (textQueue.length > 40) {
                        charsPerSec = 125;
                    } else if (textQueue.length > 15) {
                        charsPerSec = 85;
                    } else if (textQueue.length <= 6) {
                        charsPerSec = 42;
                    }

                    charBudget += (charsPerSec * dt) / 1000;
                    const count = Math.min(textQueue.length, Math.floor(charBudget));
                    if (count > 0) {
                        charBudget -= count;
                        const chars = textQueue.splice(0, count).join('');
                        typedTextSoFar += chars;
                        if (targetNode) {
                            targetNode.innerHTML = formatText(typedTextSoFar);
                        }
                    }
                    requestAnimationFrame(step);
                } else if (!streamDone) {
                    requestAnimationFrame(step);
                } else {
                    isTypingAnimationActive = false;
                    finishStreaming();
                }
            }

            requestAnimationFrame(step);
        }

        function finishStreaming() {
            if (myEpoch !== generationEpoch) return;
            const timeBot = getTime();

            let finalText = accumulatedText.trim() === "" ? "I'm not sure about that. Please contact the clinic directly." : accumulatedText;

            const isUnknownAnswer = (
                shouldOfferCallback ||
                finalText.toLowerCase().includes("not sure") ||
                finalText.toLowerCase().includes("don't have that information") ||
                accumulatedText.trim() === ""
            );

            let displayOfferBtn = false;
            if (isUnknownAnswer) {
                if (!meta.emergency && !leadSubmitted && !callbackOffered) {
                    displayOfferBtn = true;
                    callbackOffered = true;
                    safeSet(localStorage, CALLBACK_OFFERED_KEY, "true");
                    finalText = "I'm not sure about that. Would you like someone from our clinic to call you back?";
                } else if (!displayOfferBtn && (finalText.toLowerCase().includes("don't have that information") || accumulatedText.trim() === "")) {
                    finalText = "I'm not sure about that. Please contact the clinic directly.";
                }
            }

            // Callback & Booking intent:
            // When a visitor asks for callback or booking, offer booking choice (if link exists) or open the form
            const lowerUserText = text.toLowerCase();
            const isCallbackReq = Boolean(meta.callback_intent || /\b(call\s*back|call\s+me(\s+back)?|request\s+a\s+call\s*back|speak\s+to\s+someone|leave\s+(my\s+)?details|contact\s+me)\b/i.test(lowerUserText));
            const isBookingReq = Boolean(meta.booking_intent || /\b(wanna\s+book|want\s+to\s+book|book\s+(an?\s+)?appointment|book\s+(a\s+)?visit|book\s+online|book\s+now|make\s+an?\s+appointment|schedule\s+an?\s+appointment)\b/i.test(lowerUserText));
            const hasBookingUrl = Boolean(BOOKING_URL && BOOKING_URL.trim() !== "");
            const showBookingChoice = !meta.emergency && !isCallbackReq && isBookingReq && hasBookingUrl;

            chatLog.push({ role: 'assistant', content: finalText, time: timeBot, sources: currentSources, hasCallbackOffer: displayOfferBtn, hasBookingChoice: showBookingChoice });
            saveChat();
            rebuildConversationHistory();

            botDiv.innerHTML = buildBubbleInner('bot', finalText, timeBot, currentSources, displayOfferBtn, false, showBookingChoice);
            if (displayOfferBtn) {
                const cbBtn = botDiv.querySelector('.lr-callback-offer-btn');
                if (cbBtn) {
                    cbBtn.onclick = () => showLeadForm("Request a callback");
                }
            }
            if (showBookingChoice) {
                const contactBtn = botDiv.querySelector('.lr-booking-choice-secondary');
                if (contactBtn) {
                    contactBtn.onclick = () => showLeadForm("Request an appointment");
                }
            }

            if (!meta.emergency && !leadSubmitted) {
                if (isCallbackReq) {
                    showLeadForm("Request a callback");
                } else if (isBookingReq && !hasBookingUrl) {
                    showLeadForm("Request an appointment");
                }
            }
            finalizeTurn();
        }

        try {
            activeAbortController = new AbortController();
            const res = await fetch(API_URL, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ message: text, history: conversationHistory, callback_offered: callbackOffered }),
                signal: activeAbortController.signal
            });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const reader = res.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let buffer = "";
            while (true) {
                const { done, value } = await reader.read();
                if (myEpoch !== generationEpoch) return;
                if (done) { streamDone = true; break; }
                buffer += decoder.decode(value, { stream: true });
                const parts = buffer.split("\n\n");
                buffer = parts.pop();
                for (const part of parts) {
                    if (!part.startsWith("data: ")) continue;
                    const dataString = part.slice(6).trim();
                    if (!dataString) continue;
                    const event = JSON.parse(dataString);
                    if (event.type === "meta") { meta = event.data; }
                    else if (event.type === "sources") { currentSources = event.data; }
                    else if (event.type === "offer_callback") { shouldOfferCallback = Boolean(event.data); }
                    else if (event.type === "reset") {
                        accumulatedText = "";
                        textQueue = [];
                        typedTextSoFar = "";
                        charBudget = 0;
                        if (streamTextNode) streamTextNode.innerHTML = "";
                    }
                    else if (event.type === "token") {
                        if (isFirstChunk) {
                            botDiv.classList.remove('lr-typing-bubble');
                            botDiv.innerHTML = '<div class="lr-msg-text" style="width: 100%; max-width: 100%;"></div>';
                            streamTextNode = botDiv.querySelector('.lr-msg-text');
                            isFirstChunk = false;
                            scrollMessageIntoViewIfNear(userRow);
                        }
                        accumulatedText += event.data;
                        textQueue.push(...event.data.split(''));
                        startTypewriter(streamTextNode);
                    }
                }
            }
            if (!isTypingAnimationActive) finishStreaming();
        } catch (error) {
            if (myEpoch !== generationEpoch) return;
            isTypingAnimationActive = false;
            const timeErr = getTime();
            const errMsg = "Sorry, I am having trouble connecting right now.";
            botDiv.classList.remove('lr-typing-bubble');
            botDiv.innerHTML = buildBubbleInner('bot', errMsg, timeErr, [], false, true);
            chatLog.push({ role: 'assistant', content: errMsg, time: timeErr, isError: true });
            saveChat();
            finalizeTurn();
        }
    }
})();