import os
import datetime
import chromadb
import re
import difflib
from dotenv import load_dotenv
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

# ==========================================
# NEW: BUILT-IN TYPO CORRECTION (No Libraries needed)
# ==========================================
_vocab = set()
try:
    _client = chromadb.PersistentClient(path=DB_DIR)
    _collection = _client.get_collection(name=COLLECTION_NAME)
    _all_docs = _collection.get()['documents']
    for doc in _all_docs:
        for word in doc.lower().split():
            clean_word = re.sub(r'[^\w]', '', word)
            if clean_word and len(clean_word) > 3: # Only track words longer than 3 letters
                _vocab.add(clean_word)
    print(f"✅ Typo Auto-Corrector built with {len(_vocab)} words.")
except Exception as e:
    print(f"❌ Failed to build Typo Auto-Corrector: {e}")

def fix_typos(text):
    if not _vocab: return text
    words = text.split()
    fixed_words = []
    for w in words:
        clean_w = re.sub(r'[^\w]', '', w.lower())
        if len(clean_w) > 3 and clean_w not in _vocab:
            # If the word is not in our database, find a close match (e.g. "suneji" -> "soneji")
            matches = difflib.get_close_matches(clean_w, _vocab, n=1, cutoff=0.75)
            if matches:
                print(f"[DEBUG] Typo detected: '{clean_w}' -> corrected to '{matches[0]}'")
                fixed_words.append(matches[0])
            else:
                fixed_words.append(w)
        else:
            fixed_words.append(w)
    return " ".join(fixed_words)
# ==========================================

def rewrite_query(question: str, history: list) -> str:
    if not history: return question
    question_lower = question.lower()
    pronouns = ["he", "she", "it", "they", "him", "her", "that", "this", "those", "these", "them"]
    has_pronoun = any(word in question_lower.split() for word in pronouns)
    is_followup = any(phrase in question_lower for phrase in ["what about", "how about", "and for", "what else"])
    
    is_short_typo = len(question.split()) <= 4 and question_lower not in ["hello", "hi", "hey", "thanks", "ok", "yes", "no", "bye", "how are you", "good morning", "good afternoon"]

    if not has_pronoun and not is_followup and not is_short_typo: return question

    history_text = ""
    for msg in history[-4:]:
        role = "User" if msg["role"] == "user" else "Assistant"
        history_text += f"{role}: {msg['content']}\n"
        
    prompt = f"""Rewrite the user's follow-up question into a standalone question using the conversation history. 
If the follow-up uses a pronoun like "he", "she", or "that", look at the Assistant's LAST message to find the specific name and rewrite the question to use that name.
If the user's message is a very short typo or fragment (like "sunj?" or "who is suneji"), look at the history to figure out which name or topic they are referring to and rewrite it as a full question with the correct spelling.
Example 1:
History: User: Who is Dr Soneji? Assistant: Dr Soneji is...
Follow-up: Where does he work?
Standalone: Where does Dr Soneji work?
Example 2:
History: User: Who is Dr Soneji? Assistant: Dr Soneji is...
Follow-up: sunj?
Standalone: Tell me about Dr Soneji.

History:
{history_text}

Follow-up: {question}
Standalone:"""
    try:
        return call_llm(prompt, provider="groq", max_tokens=50).strip()
    except: return question

def get_context(question: str, history: list):
    search_query = rewrite_query(question, history)
    
    # NEW: Run the auto-correcter before searching
    search_query = fix_typos(search_query)
    
    print(f"\n[DEBUG] User asked: {question} | Search: '{search_query}'")

    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except:
        return None, [], search_query

    question_lower = question.lower()
    pricing_keywords = ["price", "pricing", "pricings", "cost", "fee", "how much", "viners", "veneers", "invisalign"]
    is_pricing_query = any(kw in question_lower for kw in pricing_keywords)

    num_chunks = 15 if is_pricing_query else (8 if len(search_query.split()) < 5 else 5)
    
    results = collection.query(query_texts=[search_query], n_results=num_chunks)
    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]
    distances = results["distances"][0]

    if is_pricing_query:
        print("[DEBUG] Pricing query detected. Locking search to dental-fees page.")
        filtered = [
            (c, m, d) for c, m, d in zip(chunks, metadatas, distances)
            if "dental-fees" in m.get("source", "")
        ]
        if filtered:
            chunks = [x[0] for x in filtered]
            metadatas = [x[1] for x in filtered]
            distances = [x[2] for x in filtered]

    if not chunks:
        return None, [], search_query

    if not is_pricing_query:
        if not distances or min(distances) > 3.2:
            return None, [], search_query

    sorted_indices = sorted(range(len(distances)), key=lambda i: distances[i])
    best_dist = distances[sorted_indices[0]]
    
    context_text = ""
    sources = []
    seen_urls = set()

    stop_words = {"who", "is", "the", "a", "an", "what", "are", "tell", "me", "about", "of", "for", "where", "does", "work", "how", "much", "do", "you", "have", "can", "i", "your", "at", "on", "in", "to", "with", "and", "or", "any", "from", "by", "this", "that", "these", "those", "it", "they", "he", "she", "his", "her", "them", "their", "there", "here", "dr"}
    words = re.findall(r'\b\w+\b', search_query.lower())
    query_keywords = [w for w in words if w not in stop_words and len(w) > 2]

    for i, idx in enumerate(sorted_indices):
        chunk = chunks[idx]
        meta = metadatas[idx]
        dist = distances[idx]
        
        context_text += f"\n---\n{chunk}\n"

        include_as_source = False
        if is_pricing_query and "dental-fees" in meta.get("source", ""):
            include_as_source = True
        elif dist <= best_dist + 0.4: 
            include_as_source = True

        if include_as_source and len(sources) < 2:
            source_url = meta.get('source', '')
            if source_url not in seen_urls:
                if query_keywords:
                    chunk_lower = chunk.lower()
                    url_lower = source_url.lower()
                    if not any(kw in chunk_lower or kw in url_lower for kw in query_keywords):
                        continue
                
                seen_urls.add(source_url)
                page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
                sources.append(f"{source_url} ({page_info})")

    if not sources and chunks:
        meta = metadatas[sorted_indices[0]]
        page_info = "Web Page" if meta.get('page') == "Web" else f"Page {meta['page']}"
        sources.append(f"{meta['source']} ({page_info})")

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