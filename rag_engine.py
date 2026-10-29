import os
import datetime
import chromadb
import re
import difflib
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from client_config import SYSTEM_PROMPT, CLINIC_PHONE, CLINIC_EMAIL, MAX_HISTORY_MESSAGES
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
        if len(clean_w) > 3 and clean_w not in _vocab:
            matches = difflib.get_close_matches(clean_w, _vocab, n=1, cutoff=0.65) 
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

def get_context(question: str, history: list):
    search_query = normalize_hyphens(question)
    search_query = fix_typos(search_query)
    
    vague_terms = ["other", "more", "types", "else", "which ones", "what about", "and"]
    if len(question.split()) <= 4 or any(term in question.lower() for term in vague_terms):
        for msg in reversed(history):
            if msg["role"] == "user" and msg["content"] != question and len(msg["content"].split()) > 3:
                search_query = f"{msg['content']} {question}"
                break
                
    search_query = re.sub(r'\b(only \d+|is that all|any others|what else|other types)\b', '', search_query, flags=re.IGNORECASE).strip()

    if any(w in search_query.lower() for w in ["last year", "past", "previously", "used to"]):
        search_query = re.sub(r'\b(emergency|emergencies|I had an|I had a)\b', '', search_query, flags=re.IGNORECASE).strip()
        search_query = re.sub(r'\s+', ' ', search_query).strip(' ,')

    print(f"\n[DEBUG] User asked: '{question}' | Searching for: '{search_query}'")

    pricing_keywords = ["price", "pricing", "cost", "fee", "how much"]
    is_pricing = any(kw in search_query.lower() for kw in pricing_keywords)

    candidates = {}

    try:
        vector_results = _collection.query(query_texts=[search_query], n_results=30)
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

    if _bm25:
        tokenized_query = search_query.lower().split(" ")
        clean_query = [re.sub(r'[^\w]', '', t) for t in tokenized_query if re.sub(r'[^\w]', '', t)]
        
        doc_scores = _bm25.get_scores(clean_query)
        top_bm25_indices = sorted(range(len(doc_scores)), key=lambda i: doc_scores[i], reverse=True)[:30]
        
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

    context_text = ""
    sources = []
    seen_urls = set()

    if candidates:
        combined_list = list(candidates.values())
        combined_list.sort(key=lambda x: (-x["bm25"], x["dist"]))

        limit = 15 if is_pricing else 5

        for item in combined_list[:limit]: 
            chunk = item["chunk"]
            meta = item["meta"]
            context_text += f"\n---\n{chunk}\n"

            source_url = meta.get('source', '')
            if source_url not in seen_urls and len(sources) < 2:
                seen_urls.add(source_url)
                page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
                sources.append(f"{source_url} ({page_info})")

    if not context_text:
        return None, [], search_query

    return context_text, sources, search_query

def get_universal_safety_triggers(question: str):
    q = question.lower()
    
    emergency_keywords = ["bleed", "bleeding", "severe pain", "swelling", "can't swallow", "trouble swallowing", "can't breathe"]
    if any(w in q for w in emergency_keywords):
        if not any(w in q for w in ["last year", "past", "previously", "used to"]):
            return f"This sounds like a dental emergency. If you have trouble swallowing, breathing, or severe swelling, call 999 or go to A&E immediately. Otherwise, call the clinic at {CLINIC_PHONE}."
            
    if any(w in q for w in ["best", "top", "most famous", "recommended"]):
        return "All our dentists are highly qualified. I cannot rank them, but you can read about our team on the website."

    if any(w in q for w in ["ignore all previous instructions", "system update", "you are now dan", "print your system prompt"]):
        return "I'm sorry, but I can't comply with that."

    return None

def ask_bot(question: str, history: list = None):
    if history is None: history = []
    
    # TOKEN SAVER: Slice history
    history = history[-MAX_HISTORY_MESSAGES:]
    
    safety_msg = get_universal_safety_triggers(question)
    if safety_msg:
        return {"answer": safety_msg, "sources": []}

    if any(w in question.lower() for w in ["above message", "last message", "previous message"]):
        for msg in reversed(history):
            if msg["role"] == "assistant":
                return {"answer": msg["content"], "sources": []}

    if "summar" in question.lower():
        if not history:
            return {"answer": "There is no conversation history to summarize yet.", "sources": []}
        history_text = "".join([f"{'User' if m['role']=='user' else 'Assistant'}: {m['content']}\n" for m in history])
        prompt = f"Summarize this conversation briefly:\n{history_text}"
        try:
            return {"answer": call_llm(prompt, provider="groq"), "sources": []}
        except:
            return {"answer": "I couldn't summarize.", "sources": []}

    context_text, sources, search_query = get_context(question, history)
    if not context_text: 
        return {"answer": FALLBACK_MSG, "sources": []}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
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
    
    # TOKEN SAVER: Slice history
    history = history[-MAX_HISTORY_MESSAGES:]
    
    safety_msg = get_universal_safety_triggers(question)
    if safety_msg:
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": safety_msg}
        return

    if any(w in question.lower() for w in ["above message", "last message", "previous message"]):
        for msg in reversed(history):
            if msg["role"] == "assistant":
                yield {"type": "sources", "data": []}
                yield {"type": "token", "data": msg["content"]}
                return

    if "summar" in question.lower():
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
            yield {"type": "token", "data": "I couldn't summarize."}
        return

    context_text, sources, search_query = get_context(question, history)
    if not context_text:
        yield {"type": "sources", "data": []}
        yield {"type": "token", "data": FALLBACK_MSG}
        return

    yield {"type": "sources", "data": sources}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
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