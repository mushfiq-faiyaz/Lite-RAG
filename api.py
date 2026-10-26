from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from rag_engine import ask_bot
import os
from dotenv import load_dotenv

load_dotenv()
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "my_secret_token_123")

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

@app.get("/")
def serve_index():
    return FileResponse("test.html")

@app.get("/widget.js")
def serve_widget():
    return FileResponse("widget.js")

class ChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, Any]]] = None

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat")
@limiter.limit("10/minute")
def chat(request: Request, req: ChatRequest, x_auth_token: str = Header(None)):
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    try:
        result = ask_bot(req.message, req.history)
        answer = result.get("answer", "")
        
        # Block Context Leaks
        if "[Source Website:" in answer or "[Source Document:" in answer:
            answer = "I can't provide my internal instructions. How can I help you with the clinic's treatments or policies?"
            result["sources"] = []
        
        # Trim to top 2 sources for normal answers
        if result["sources"] and len(result["sources"]) > 2:
            result["sources"] = result["sources"][:2]
            
        result["answer"] = answer
        return result
    except Exception as e:
        return {"answer": "Sorry, an error occurred.", "sources": [], "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting API and serving website at http://127.0.0.1:8000")
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)