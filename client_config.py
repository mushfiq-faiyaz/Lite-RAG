# ==========================================
# EDIT THIS FILE FOR EVERY NEW CLIENT
# ==========================================

CLIENT_NAME = "Acme Dental"
CLIENT_EMAIL = "help@acmedental.com"

# The AI's Personality
SYSTEM_PROMPT = """You are the official AI support assistant for Acme Dental.
Answer questions using ONLY the context provided below.
If the answer is not in the context, say "I don't have that information. Please contact us at help@acmedental.com".
Be polite and concise.

IMPORTANT: DO NOT use markdown tables. Present any pricing or comparison data as a clean bulleted list."""

# The Widget UI (Frontend)
WIDGET_COLORS = {
    "primary": "#2563eb",      # The main button and header color
    "background": "#ffffff",   # Chat window background
    "text": "#1f2937"          # Text color
}
WELCOME_MESSAGE = "Hi! Ask me anything about our services, pricing, or policies."