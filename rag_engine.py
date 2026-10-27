import os
import datetime
import chromadb
from dotenv import load_dotenv
from client_config import SYSTEM_PROMPT
from llm_client import call_llm, stream_llm

load_dotenv()

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

FALLBACK_MSG = "I don't have that information. Please contact the clinic directly at 020 7766 7150 or email info@pallmalldental.co.uk."
RANKING_MSG = "All our dentists are highly qualified. You can read about our team here: https://www.pallmalldental.co.uk/meet-the-team/"
HOURS_MSG = "The clinic is open Monday to Friday from 8:30 am to 5:30 pm. We are closed on Saturdays and Sundays. We do offer late opening on Wednesdays, and weekend appointments can be arranged by prior arrangement. To book, please call 020 7766 7150."
LOCATION_MSG = "Pall Mall Dental Clinic is located at 15 Pall Mall, London SW1Y 5LU. Dr Kaushal Soneji is the Principal Dentist there. To book an appointment, please call 020 7766 7150 or email info@pallmalldental.co.uk."

def rewrite_query(question: str, history: list) -> str:
    if not history: return question
    question_lower = question.lower()
    pronouns = ["he", "she", "it", "they", "him", "her", "that", "this", "those", "these", "them"]
    has_pronoun = any(word in question_lower.split() for word in pronouns)
    is_followup = any(phrase in question_lower for phrase in ["what about", "how about", "and for", "what else"])
    
    if not has_pronoun and not is_followup: return question

    history_text = ""
    for msg in history[-4:]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history_text += f"{role}: {msg['content']}\n"
        
    prompt = f"""Rewrite the user's follow-up question into a standalone question using the conversation history. 
If the follow-up uses a pronoun like "he", "she", or "that", look at the Assistant's LAST message to find the specific name and rewrite the question to use that name.
Example:
History: User: Who is Dr Kaushal? Assistant: Dr Kaushal is...
Follow-up: Where does he work?
Standalone: Where does Dr Kaushal work?

History:
{history_text}

Follow-up: {question}
Standalone:"""
    try:
        return call_llm(prompt, provider="groq", max_tokens=50).strip()
    except: return question

def get_context(question: str, history: list):
    search_query = rewrite_query(question, history)
    print(f"\n[DEBUG] User asked: {question} | Search: '{search_query}'")

    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except:
        return None, [], search_query

    question_lower = question.lower()
    pricing_keywords = ["price", "pricing", "pricings", "cost", "fee", "how much", "viners", "veneers", "invisalign"]
    is_pricing_query = any(kw in question_lower for kw in pricing_keywords)

    # If pricing, fetch more chunks so we have a better chance of catching all the pricing tables
    num_chunks = 15 if is_pricing_query else (8 if len(search_query.split()) < 5 else 5)
    
    results = collection.query(query_texts=[search_query], n_results=num_chunks)
    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]
    
    # PURE PYTHON URL FILTER
    if is_pricing_query:
        print("[DEBUG] Pricing query detected. Locking search to dental-fees page.")
        filtered_chunks = []
        filtered_metadatas = []
        for chunk, meta in zip(chunks, metadatas):
            if "dental-fees" in meta.get("source", ""):
                filtered_chunks.append(chunk)
                filtered_metadatas.append(meta)
        
        if filtered_chunks:
            chunks = filtered_chunks
            metadatas = filtered_metadatas
        else:
            print("[DEBUG] Warning: Pricing query detected but no dental-fees chunks found in top results.")

    if not chunks:
        return None, [], search_query

    # Only apply distance threshold if it's NOT a pricing query. 
    # We force the LLM to look at pricing chunks even if the vector distance is slightly high.
    if not is_pricing_query:
        if not results["distances"] or results["distances"][0][0] > 2.5:
            return None, [], search_query

    context_text = ""
    sources = []
    for chunk, meta in zip(chunks, metadatas):
        context_text += f"\n---\n{chunk}\n"
        page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
        source_label = f"{meta['source']} ({page_info})"
        if source_label not in sources: sources.append(source_label)
    return context_text, sources, search_query

def ask_bot(question: str, history: list = None):
    if history is None: history = []
    question_lower = question.lower()
    
    if any(w in question_lower for w in ["where does he work", "where is the clinic", "address", "location", "where are you"]): return {"answer": LOCATION_MSG, "sources": []}
    if any(w in question_lower for w in ["hour", "open", "close", "saturday", "sunday", "weekend", "time", "what about sunday"]): return {"answer": HOURS_MSG, "sources": []}
    if any(w in question_lower for w in ["best", "top", "most famous", "most honored", "most experienced", "recommended", "who should i see"]): return {"answer": RANKING_MSG, "sources": []}
    
    emergency_keywords = ["bleed", "severe pain", "knock", "emergency", "swell", "broken tooth", "fracture", "excruciating", "can't swallow", "trouble swallowing", "can't breathe"]
    if any(keyword in question_lower for keyword in emergency_keywords):
        return {"answer": "This sounds like a dental emergency. If you have trouble swallowing, breathing, or severe swelling, call 999 or go to A&E immediately. Otherwise, call the clinic at 020 7766 7150.", "sources": []}

    summary_keywords = ["summary of", "summarize", "summarise", "above messages", "what did we talk about"]
    if any(w in question_lower for w in summary_keywords):
        if not history:
            return {"answer": "There is no conversation history to summarize yet.", "sources": []}
        history_text = "".join([f"{'User' if m['role']=='user' else 'Assistant'}: {m['content']}\n" for m in history])
        prompt = f"Summarize this conversation briefly:\n{history_text}"
        try:
            answer = call_llm(prompt, provider="groq")
            return {"answer": answer, "sources": []}
        except:
            return {"answer": "I'm sorry, I couldn't summarize the conversation.", "sources": []}

    context_text, sources, search_query = get_context(question, history)
    if not context_text: return {"answer": FALLBACK_MSG, "sources": []}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    final_prompt = f"Today's date is exactly {today_date}.\n\n{SYSTEM_PROMPT}\n\nContext:\n{context_text}\n\nUser Question: {search_query}"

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

def stream_bot(question: str, history: list = None):
    if history is None: history = []
    question_lower = question.lower()
    
    if any(w in question_lower for w in ["where does he work", "where is the clinic", "address", "location", "where are you"]):
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": LOCATION_MSG}
        return
    if any(w in question_lower for w in ["hour", "open", "close", "saturday", "sunday", "weekend", "time", "what about sunday"]):
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": HOURS_MSG}
        return
    if any(w in question_lower for w in ["best", "top", "most famous", "most honored", "most experienced", "recommended", "who should i see"]):
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": RANKING_MSG}
        return
    emergency_keywords = ["bleed", "severe pain", "knock", "emergency", "swell", "broken tooth", "fracture", "excruciating", "can't swallow", "trouble swallowing", "can't breathe"]
    if any(keyword in question_lower for keyword in emergency_keywords):
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": "This sounds like a dental emergency. If you have trouble swallowing, breathing, or severe swelling, call 999 or go to A&E immediately. Otherwise, call the clinic at 020 7766 7150."}
        return

    summary_keywords = ["summary of", "summarize", "summarise", "above messages", "what did we talk about"]
    if any(w in question_lower for w in summary_keywords):
        yield {"type": "sources", "data": []}
        if not history:
            yield {"type": "token", "data": "There is no conversation history to summarize yet."}
            return
        history_text = "".join([f"{'User' if m['role']=='user' else 'Assistant'}: {m['content']}\n" for m in history])
        prompt = f"Summarize this conversation briefly:\n{history_text}"
        try:
            for token in stream_llm(prompt, provider="groq"):
                yield {"type": "token", "data": token}
        except:
            yield {"type": "token", "data": "I'm sorry, I couldn't summarize the conversation."}
        return

    context_text, sources, search_query = get_context(question, history)
    if not context_text:
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": FALLBACK_MSG}
        return

    yield {"type": "sources", "data": sources}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    final_prompt = f"Today's date is exactly {today_date}.\n\n{SYSTEM_PROMPT}\n\nContext:\n{context_text}\n\nUser Question: {search_query}"

    try:
        for token in stream_llm(final_prompt, provider="groq"):
            yield {"type": "token", "data": token}
    except Exception as e:
        try:
            for token in stream_llm(final_prompt, provider="openrouter"):
                yield {"type": "token", "data": token}
        except Exception as e2:
            yield {"type": "token", "data": " [Sorry, the AI service is temporarily down.]"}