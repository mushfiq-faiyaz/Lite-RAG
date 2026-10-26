import os
import datetime
import chromadb
from dotenv import load_dotenv
from client_config import SYSTEM_PROMPT
from llm_client import call_llm

load_dotenv()

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

FALLBACK_MSG = "I don't have that information. Please contact the clinic directly at 020 7766 7150 or email info@pallmalldental.co.uk."
RANKING_MSG = "All our dentists are highly qualified. You can read about our team here: https://www.pallmalldental.co.uk/meet-the-team/"
HOURS_MSG = "The clinic is open Monday to Friday from 8:30 am to 5:30 pm. We are closed on Saturdays and Sundays. We do offer late opening on Wednesdays, and weekend appointments can be arranged by prior arrangement. To book, please call 020 7766 7150."
LOCATION_MSG = "Pall Mall Dental Clinic is located at 15 Pall Mall, London SW1Y 5LU. Dr Kaushal Soneji is the Principal Dentist there. To book an appointment, please call 020 7766 7150 or email info@pallmalldental.co.uk."

def rewrite_query(question: str, history: list) -> str:
    if not history:
        return question
        
    question_lower = question.lower()
    pronouns = ["he", "she", "it", "they", "him", "her", "that", "this", "those", "these", "them"]
    has_pronoun = any(word in question_lower.split() for word in pronouns)
    is_followup = any(phrase in question_lower for phrase in ["what about", "how about", "and for", "what else"])
    
    if not has_pronoun and not is_followup:
        return question

    history_text = ""
    for msg in history[-4:]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history_text += f"{role}: {msg['content']}\n"
        
    prompt = f"""Rewrite the user's follow-up question into a standalone question using the conversation history. 
Example:
History: User: Who is Dr Kaushal? Assistant: Dr Kaushal is...
Follow-up: Where does he work?
Standalone: Where is Pall Mall Dental Clinic located?

History:
{history_text}

Follow-up: {question}
Standalone:"""
    
    try:
        rewritten = call_llm(prompt, provider="groq", max_tokens=50)
        return rewritten.strip()
    except Exception:
        return question

def ask_bot(question: str, history: list = None):
    question_lower = question.lower()
    
    # --- HARDCODED LOCATION GUARD ---
    if any(w in question_lower for w in ["where does he work", "where is the clinic", "address", "location", "where are you"]):
        return {"answer": LOCATION_MSG, "sources": []}

    # --- HARDCODED OPENING HOURS ---
    if any(w in question_lower for w in ["hour", "open", "close", "saturday", "sunday", "weekend", "time", "what about sunday"]):
        return {"answer": HOURS_MSG, "sources": []}

    # --- RANKING GUARD ---
    if any(w in question_lower for w in ["best", "top", "most famous", "most honored", "most experienced", "recommended", "who should i see"]):
        return {"answer": RANKING_MSG, "sources": []}

    # --- EMERGENCY TRIAGE ---
    emergency_keywords = ["bleed", "severe pain", "knock", "emergency", "swell", "broken tooth", "fracture", "excruciating", "can't swallow", "trouble swallowing", "can't breathe"]
    if any(keyword in question_lower for keyword in emergency_keywords):
        msg = "This sounds like a dental emergency. If you have trouble swallowing, breathing, or severe swelling, call 999 or go to A&E immediately. Otherwise, call the clinic at 020 7766 7150."
        return {"answer": msg, "sources": []}

    # --- REWRITE & DEBUG ---
    search_query = rewrite_query(question, history)
    print(f"\n[DEBUG] User asked: {question}")
    print(f"[DEBUG] Search query: '{search_query}'\n")

    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception as e:
        return {"error": "Database not found. Please run ingest.py first.", "sources": []}

    num_chunks = 8 if len(search_query.split()) < 5 else 5
    results = collection.query(query_texts=[search_query], n_results=num_chunks)
    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]
    
    if not chunks or not results["distances"] or results["distances"][0][0] > 1.8:
        return {"answer": FALLBACK_MSG, "sources": []}

    context_text = ""
    sources = []
    
    for chunk, meta in zip(chunks, metadatas):
        context_text += f"\n---\n{chunk}\n"
        page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
        source_label = f"{meta['source']} ({page_info})"
        if source_label not in sources:
            sources.append(source_label)

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    final_prompt = f"Today's date is exactly {today_date}.\n\n{SYSTEM_PROMPT}\n\nContext:\n{context_text}\n\nUser Question: {search_query}"

    answer = None
    try:
        answer = call_llm(final_prompt, provider="groq")
    except Exception:
        try:
            answer = call_llm(final_prompt, provider="openrouter")
        except Exception as e:
            return {"answer": "Sorry, the AI service is currently unavailable.", "sources": [], "error": str(e)}

    if not answer or len(answer.strip()) < 5 or "don't have that information" in answer.lower():
        return {"answer": FALLBACK_MSG, "sources": []}
        
    return {"answer": answer, "sources": sources}

if __name__ == "__main__":
    print("Bot is ready! Type 'exit' to quit.\n")
    history = []
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit"]: break
        result = ask_bot(user_input, history)
        print(f"\nBot: {result.get('answer')}")
        history.append({"role": "user", "content": user_input})
        history.append({"role": "assistant", "content": result.get('answer')})