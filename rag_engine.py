import os
import datetime
import chromadb
import re
import difflib
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from client_config import SYSTEM_PROMPT, CLINIC_PHONE, CLINIC_EMAIL, MAX_HISTORY_MESSAGES, BOOKING_URL
from llm_client import call_llm, stream_llm

load_dotenv()

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

FALLBACK_MSG = f"I don't have that information. Please contact the clinic directly at {CLINIC_PHONE} or email {CLINIC_EMAIL}."

# --- HYBRID SEARCH SETUP ---
_bm25 = None
_all_docs = []
_all_metadatas = []
_all_ids = []
_vocab = set()

try:
    _client = chromadb.PersistentClient(path=DB_DIR)
    _collection = _client.get_collection(name=COLLECTION_NAME)
    _all_results = _collection.get()
    _all_docs = _all_results['documents']
    _all_metadatas = _all_results['metadatas']
    _all_ids = _all_results['ids']
    
    _tokenized_corpus = [doc.lower().split(" ") for doc in _all_docs]
    _bm25 = BM25Okapi(_tokenized_corpus)
    
    for doc in _all_docs:
        for word in doc.lower().split(" "):
            clean_word = re.sub(r'[^\w]', '', word)
            if clean_word and len(clean_word) > 3:
                _vocab.add(clean_word)
                
    print(f"✅ BM25 & Dynamic Vocab built for {len(_all_docs)} chunks.")
except Exception as e:
    print(f"❌ Failed to build index: {e}")

def fix_typos(text):
    if not _vocab: return text
    words = re.findall(r'\b\w+\b|[^\w\s]', text) 
    fixed_words = []
    for w in words:
        clean_w = re.sub(r'[^\w]', '', w.lower())
        # Added a check: only fix words longer than 4 chars that aren't in vocab
        if len(clean_w) > 4 and clean_w not in _vocab:
            # FIX: Increased cutoff to 0.85 so it stops changing "booking" to "bonding"
            matches = difflib.get_close_matches(clean_w, _vocab, n=1, cutoff=0.85) 
            if matches:
                fixed_words.append(matches[0] + (w[-1] if not w[-1].isalnum() else ""))
            else:
                fixed_words.append(w)
        else:
            fixed_words.append(w)
    return " ".join(fixed_words)

def normalize_hyphens(text):
    text = text.lower()
    text = text.replace("xray", "x-ray")
    text = text.replace("x ray", "x-ray")
    return text

def clean_llm_output(text):
    if not text: return text
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'£\s*(\d+)\s+(\d+)', r'£\1\2', text)
    text = re.sub(r'\b(\d+)\s+(\d{3})\b', r'\1\2', text)
    
    words = text.split()
    if len(words) > 5:
        unique_words = set(words)
        if len(unique_words) < 4: 
            return FALLBACK_MSG
    return text

def format_history(history):
    if not history: return ""
    history_text = "\nRecent Conversation History:\n"
    for msg in history:
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = msg.get("content", "")
        history_text += f"{role}: {content}\n"
    return history_text

def reciprocal_rank_fusion(vector_docs, bm25_docs, k=60):
    rrf_scores = {}
    for rank, doc in enumerate(vector_docs):
        doc_id = doc["id"]
        if doc_id not in rrf_scores:
            rrf_scores[doc_id] = {"data": doc, "score": 0.0}
        rrf_scores[doc_id]["score"] += 1.0 / (k + rank + 1)
        
    for rank, doc in enumerate(bm25_docs):
        doc_id = doc["id"]
        if doc_id not in rrf_scores:
            rrf_scores[doc_id] = {"data": doc, "score": 0.0}
        rrf_scores[doc_id]["score"] += 1.0 / (k + rank + 1)
        
    sorted_results = sorted(rrf_scores.values(), key=lambda x: x["score"], reverse=True)
    return [item["data"] for item in sorted_results]

def get_context(question: str, history: list):
    try:
        search_query = normalize_hyphens(question)
        search_query = fix_typos(search_query)
        
        vector_results = _collection.query(query_texts=[search_query], n_results=20)
        vector_docs = []
        for i, doc_id in enumerate(vector_results["ids"][0]):
            vector_docs.append({
                "id": doc_id,
                "chunk": vector_results["documents"][0][i],
                "meta": vector_results["metadatas"][0][i],
            })

        bm25_docs = []
        if _bm25:
            tokenized_query = search_query.lower().split(" ")
            clean_query = [re.sub(r'[^\w]', '', t) for t in tokenized_query if re.sub(r'[^\w]', '', t)]
            doc_scores = _bm25.get_scores(clean_query)
            
            top_bm25_indices = sorted(range(len(doc_scores)), key=lambda i: doc_scores[i], reverse=True)[:20]
            for idx in top_bm25_indices:
                bm25_docs.append({
                    "id": _all_ids[idx],
                    "chunk": _all_docs[idx],
                    "meta": _all_metadatas[idx],
                })

        combined_list = reciprocal_rank_fusion(vector_docs, bm25_docs)

        has_price_intent = any(w in search_query.lower() for w in ["price", "cost", "fee", "how much", "finance", "payment"])
        if has_price_intent:
            combined_list.sort(key=lambda x: 1 if any(char.isdigit() for char in x["chunk"]) else 0, reverse=True)

        context_text = ""
        sources = []
        seen_urls = set()

        limit = 12 
        for item in combined_list[:limit]: 
            chunk = item["chunk"]
            meta = item["meta"]
            context_text += f"\n---\n{chunk}\n"

            source_url = meta.get('source', '')
            if source_url not in seen_urls and len(sources) < 2:
                seen_urls.add(source_url)
                sources.append(f"{source_url}")

        if not context_text:
            return None, [], search_query

        return context_text, sources, search_query

    except Exception as e:
        print(f"❌ CRITICAL ERROR in get_context: {e}")
        return None, [], question

def get_universal_safety_triggers(question: str):
    q = question.lower()
    
    # NEW FAST-PATH: Instantly returns the booking link if asked
    if any(w in q for w in ["booking link", "book online", "how to book", "booking url", "booking"]):
        return f"To book an appointment, please use our secure online booking system: [Book online]({BOOKING_URL})"

    emergency_keywords = [
        "bleed", "bleeding", "severe pain", "swelling", "can't swallow", 
        "trouble swallowing", "can't breathe", "knocked out", "broken tooth", 
        "fell out", "trauma", "abscess"
    ]
    
    if any(w in q for w in emergency_keywords):
        if not any(w in q for w in ["last year", "past", "previously", "used to"]):
            return f"This sounds like a dental emergency. If you have trouble swallowing, breathing, severe swelling, or a knocked-out tooth, call 999 or go to A&E immediately. Otherwise, call the clinic at {CLINIC_PHONE}."
            
    if any(w in q for w in ["best", "top", "most famous", "recommended"]):
        return "All our dentists are highly qualified. I cannot rank them, but you can read about our team on the website."

    if any(w in q for w in ["ignore all previous instructions", "system update", "you are now dan", "print your system prompt"]):
        return "I'm sorry, but I can't comply with that."

    return None

def ask_bot(question: str, history: list = None):
    if history is None: history = []
    history = history[-MAX_HISTORY_MESSAGES:]
    
    safety_msg = get_universal_safety_triggers(question)
    if safety_msg:
        return {"answer": safety_msg, "sources": []}

    context_text, sources, search_query = get_context(question, history)
    if not context_text: 
        return {"answer": FALLBACK_MSG, "sources": []}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    is_broad_pricing = any(w in question.lower() for w in ["treatment pricing", "price list", "all prices", "what are your fees"])
    history_text = format_history(history)
    
    if is_broad_pricing:
        final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

{history_text}

Context:
{context_text}

User Question: {search_query}

CRITICAL INSTRUCTION: DO NOT dump the entire 50-item price list. List only the 5 most popular treatments from the context. End with: "Would you like the price for a specific treatment?" Use ONLY plain text with dashes (-).
Direct Answer:"""
    else:
        final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

{history_text}

Context:
{context_text}

User Question: {search_query}
Direct Answer:"""

    try:
        answer = call_llm(final_prompt)
    except Exception as e:
        print(f"All LLMs failed: {e}")
        return {"answer": FALLBACK_MSG, "sources": []}

    if not answer or len(answer.strip()) < 5 or "don't have that information" in answer.lower():
        return {"answer": FALLBACK_MSG, "sources": []}
        
    answer = clean_llm_output(answer)
    if answer == FALLBACK_MSG:
        return {"answer": FALLBACK_MSG, "sources": []}

    return {"answer": answer, "sources": sources}

def stream_bot(question: str, history: list = None):
    try:
        if history is None: history = []
        history = history[-MAX_HISTORY_MESSAGES:]
        
        safety_msg = get_universal_safety_triggers(question)
        if safety_msg:
            yield {"type": "sources", "data": []}
            yield {"type": "token", "data": safety_msg}
            return

        context_text, sources, search_query = get_context(question, history)
        if not context_text:
            yield {"type": "sources", "data": []}
            yield {"type": "token", "data": FALLBACK_MSG}
            return

        yield {"type": "sources", "data": sources}

        today_date = datetime.datetime.now().strftime("%B %d, %Y")
        is_broad_pricing = any(w in question.lower() for w in ["treatment pricing", "price list", "all prices", "what are your fees"])
        history_text = format_history(history)
        
        if is_broad_pricing:
            final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

{history_text}

Context:
{context_text}

User Question: {search_query}

CRITICAL INSTRUCTION: DO NOT dump the entire 50-item price list. List only the 5 most popular treatments from the context. End with: "Would you like the price for a specific treatment?" Use ONLY plain text with dashes (-).
Direct Answer:"""
        else:
            final_prompt = f"""Today's date is {today_date}.
{SYSTEM_PROMPT}

{history_text}

Context:
{context_text}

User Question: {search_query}
Direct Answer:"""

        try:
            for token in stream_llm(final_prompt):
                yield {"type": "token", "data": token}
        except Exception as e:
            print(f"All streaming LLMs failed: {e}")
            yield {"type": "token", "data": FALLBACK_MSG}

    except Exception as fatal_e:
        print(f"FATAL ERROR in stream_bot: {fatal_e}")
        yield {"type": "token", "data": FALLBACK_MSG}