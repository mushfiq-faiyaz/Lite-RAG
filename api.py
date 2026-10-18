from fastapi import FastAPI, HTTPException, Header, Request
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

class ChatRequest(BaseModel):
    message: str

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/chat")
@limiter.limit("10/minute") # <--- THIS PREVENTS SPAM AND PROTECTS YOUR GROQ KEY
def chat(request: Request, req: ChatRequest, x_auth_token: str = Header(None)):
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    try:
        result = ask_bot(req.message)
        
        # Hide sources if the bot doesn't know the answer
        answer_lower = result["answer"].lower()
        if "i don't have that information" in answer_lower or "i don't have any information" in answer_lower:
            result["sources"] = []
            
        return result
    except Exception as e:
        return {"answer": "Sorry, an error occurred.", "sources": [], "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)