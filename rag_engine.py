import os
import datetime
import chromadb
import re
import difflib
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from client_config import SYSTEM_PROMPT
from llm_client import call_llm, stream_llm

load_dotenv()

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

BOOKING_URL = "https://uk.dentalhub.online/soe/new/Pall%20Mall%20Dental%20Clinic?pid=UKOSS02"

FALLBACK_MSG = f"I don't have that information. Please contact the clinic directly at 020 7766 7150 or email info@pallmalldental.co.uk. To book: [Book online]({BOOKING_URL})"
RANKING_MSG = f"All our dentists are highly qualified. You can read about our team here: https://www.pallmalldental.co.uk/meet-the-team/ To book: [Book online]({BOOKING_URL})"
HOURS_MSG = f"The clinic is open Monday to Friday from 8:30 am to 5:30 pm. We are closed on Saturdays and Sundays. We do offer late opening on Wednesdays, and weekend appointments can be arranged by prior arrangement. To book: call 020 7766 7150 or [Book online]({BOOKING_URL})"
LOCATION_MSG = f"Pall Mall Dental Clinic is located at 15 Pall Mall, London SW1Y 5LU. Dr Kaushal Soneji is the Principal Dentist there. To book an appointment, call 020 7766 7150, email info@pallmalldental.co.uk, or [Book online]({BOOKING_URL})"

# --- HYBRID SEARCH SETUP ---
_bm25 = None
_all_docs = []
_all_metadatas = []
_all_ids = []

try:
    _client = chromadb.PersistentClient(path=DB_DIR)
    _collection = _client.get_collection(name=COLLECTION_NAME)
    _all_results = _collection.get()
    _all_docs = _all_results['documents']
    _all_metadatas = _all_results['metadatas']
    _all_ids = _all_results['ids']
    
    _tokenized_corpus = [doc.lower().split(" ") for doc in _all_docs]
    _bm25 = BM25Okapi(_tokenized_corpus)
    print(f"✅ BM25 Index built for {len(_all_docs)} chunks.")
except Exception as e:
    print(f"❌ Failed to build index: {e}")

# BULLETPROOF TYPO FIXER
def fix_typos(text):
    text = text.lower()
    replacements = {
        "suneji": "soneji",
        "sunj": "soneji",
        "sonny": "soneji",
        "viners": "veneers",
        "invisaling": "invisalign"
    }
    for bad_word, good_word in replacements.items():
        text = text.replace(bad_word, good_word)
    return text

def get_context(question: str, history: list):
    search_query = fix_typos(question)
    print(f"\n[DEBUG] User asked: '{question}' | Searching for: '{search_query}'")

    question_lower = search_query.lower()
    pricing_keywords = ["price", "pricing", "cost", "fee", "how much", "veneers", "invisalign"]
    is_pricing_query = any(kw in question_lower for kw in pricing_keywords)

    candidates = {}

    # 1. VECTOR SEARCH
    try:
        vector_results = _collection.query(query_texts=[search_query], n_results=10)
        for i, doc_id in enumerate(vector_results["ids"][0]):
            candidates[doc_id] = {
                "id": doc_id,
                "chunk": vector_results["documents"][0][i],
                "meta": vector_results["metadatas"][0][i],
                "dist": vector_results["distances"][0][i],
                "bm25": 0.0
            }
    except Exception:
        pass

    # 2. BM25 SEARCH
    if _bm25:
        tokenized_query = search_query.lower().split(" ")
        clean_query = [re.sub(r'[^\w]', '', t) for t in tokenized_query if re.sub(r'[^\w]', '', t)]
        
        doc_scores = _bm25.get_scores(clean_query)
        top_bm25_indices = sorted(range(len(doc_scores)), key=lambda i: doc_scores[i], reverse=True)[:10]
        
        for idx in top_bm25_indices:
            doc_id = _all_ids[idx]
            score = doc_scores[idx]
            if doc_id in candidates:
                candidates[doc_id]["bm25"] = score
            else:
                candidates[doc_id] = {
                    "id": doc_id,
                    "chunk": _all_docs[idx],
                    "meta": _all_metadatas[idx],
                    "dist": 2.0,
                    "bm25": score
                }

    if is_pricing_query:
        candidates = {k: v for k, v in candidates.items() if "dental-fees" in v["meta"].get("source", "") or "price" in v["meta"].get("source", "").lower()}

    if not candidates:
        return None, [], search_query

    combined_list = list(candidates.values())
    combined_list.sort(key=lambda x: (-x["bm25"], x["dist"]))

    context_text = ""
    sources = []
    seen_urls = set()

    for item in combined_list[:3]: 
        chunk = item["chunk"]
        meta = item["meta"]
        context_text += f"\n---\n{chunk}\n"

        source_url = meta.get('source', '')
        if source_url not in seen_urls and len(sources) < 2:
            seen_urls.add(source_url)
            page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
            sources.append(f"{source_url} ({page_info})")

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

    context_text, sources, search_query = get_context(question, history)
    if not context_text: return {"answer": FALLBACK_MSG, "sources": []}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
    # STRICT PROMPT
    final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

Context:
{context_text}

User Question: {search_query}
Direct Answer:"""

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

    context_text, sources, search_query = get_context(question, history)
    if not context_text:
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": FALLBACK_MSG}
        return

    yield {"type": "sources", "data": sources}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
    # STRICT PROMPT
    final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

Context:
{context_text}

User Question: {search_query}
Direct Answer:"""

    try:
        for token in stream_llm(final_prompt, provider="groq"):
            yield {"type": "token", "data": token}
    except Exception as e:
        try:
            for token in stream_llm(final_prompt, provider="openrouter"):
                yield {"type": "token", "data": token}
        except Exception as e2:
            yield {"type": "token", "data": " [Sorry, the AI service is temporarily down.]"}