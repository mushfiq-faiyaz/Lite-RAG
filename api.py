from fastapi import FastAPI, HTTPException, Header
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from rag_engine import ask_bot
import os
from dotenv import load_dotenv

load_dotenv()
# Use a simple secret token to protect your API
AUTH_TOKEN = os.getenv("AUTH_TOKEN", "my_secret_token_123")

app = FastAPI()

# Allow the widget to talk to the API from any website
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
def chat(req: ChatRequest, x_auth_token: str = Header(None)):
    # Security check
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    
    try:
        result = ask_bot(req.message)
        
        # Smart fix: If the bot says it doesn't know, hide the sources
        answer_lower = result["answer"].lower()
        if "i don't have that information" in answer_lower or "i don't have any information" in answer_lower:
            result["sources"] = []
            
        return result
    except Exception as e:
        return {"answer": "Sorry, an error occurred.", "sources": [], "error": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)