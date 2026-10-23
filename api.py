from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from rag_engine import ask_bot
import os
from dotenv import load_dotenv

load_dotenv()
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "my_secret_token_123")

# Setup Rate Limiter
limiter = Limiter(key_func=get_remote_address)
app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==========================================
# SERVE THE FRONTEND FILES
# ==========================================
@app.get("/")
def serve_index():
    return FileResponse("test.html")

@app.get("/widget.js")
def serve_widget():
    return FileResponse("widget.js")

# ==========================================
# API ENDPOINTS
# ==========================================
class ChatRequest(BaseModel):
    message: str

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat")
@limiter.limit("10/minute")
def chat(request: Request, req: ChatRequest, x_auth_token: str = Header(None)):
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    try:
        result = ask_bot(req.message)
        
        # Smart fix: If the bot says it doesn't know, hide the sources
        answer_lower = result["answer"].lower()
        
        # Check for a variety of refusal phrases
        refusal_phrases = [
            "don't have that information",
            "don't have any information",
            "don't have the information",
            "contact us at support",
            "not in the documentation",
            "not mentioned in the documentation"
        ]
        
        if any(phrase in answer_lower for phrase in refusal_phrases):
            # Hide sources if the bot is refusing to answer
            result["sources"] = []
        else:
            # Only show the top 2 sources max to keep the UI clean
            result["sources"] = result["sources"][:2]
            
        return result
    except Exception as e:
        return {"answer": "Sorry, an error occurred.", "sources": [], "error": str(e)}

# ==========================================
# THE MAGIC STARTUP SCRIPT
# ==========================================
if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting API and serving website at http://127.0.0.1:8000")
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)