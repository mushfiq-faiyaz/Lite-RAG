import os
import datetime
import chromadb
import re
import difflib
from collections import OrderedDict
from dotenv import load_dotenv
from rank_bm25 import BM25Okapi
from client_config import (
    SYSTEM_PROMPT, CLINIC_PHONE, CLINIC_EMAIL, CLINIC_ADDRESS,
    BOOKING_URL, BOOKING_RESPONSE, INSTANT_ANSWERS
)
from llm_client import call_llm, stream_llm
from security import is_blocked, SAFE_REPLY

load_dotenv()

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"
FALLBACK_MSG = f"I'm not sure about that. Please contact the clinic directly at {CLINIC_PHONE} or email {CLINIC_EMAIL}."
ALL_PROVIDERS_FAILED_MSG = f"I'm sorry, I'm having trouble answering right now. Please contact the clinic directly at {CLINIC_PHONE} or email {CLINIC_EMAIL}."
CALLBACK_OFFER_MSG = "I'm not sure about that. Would you like someone from our clinic to call you back?"

# --- META DETECTION (lead form triggers, emergency bypass) ---
EMERGENCY_KEYWORDS = ["bleed", "bleeding", "severe pain", "swelling", "can't swallow",
                      "trouble swallowing", "can't breathe", "knocked out", "broken tooth",
                      "fell out", "trauma", "abscess"]
EMERGENCY_EXCLUDE = ["last year", "past", "previously", "used to",
                     "no bleeding", "not bleeding", "no swelling", "not swelling", "no pain"]

BOOKING_PHRASES = [
    "book appointment", "book an appointment", "make an appointment", "make appointment",
    "want to book", "want an appointment", "need an appointment", "schedule an appointment",
    "schedule appointment", "see a dentist", "booking link", "book online", "book now",
    "how to book", "can i book", "can i make an appointment", "booking", "appointment",
    "schedule", "availability", "wanna book", "i wanna book", "reserve a slot", "book a visit",
    "book visit"
]

CALLBACK_PHRASES = [
    "request a call back", "request a callback", "call back", "callback", "call me back",
    "call me", "can you call me", "please call me", "leave my details", "leave details",
    "speak to someone", "have someone call me", "ring me back", "ring me", "contact me",
    "i request a call back", "i request a callback"
]


def detect_meta(question: str) -> dict:
    q = question.lower().strip()
    is_emergency = (
        any(w in q for w in EMERGENCY_KEYWORDS)
        and not any(w in q for w in EMERGENCY_EXCLUDE)
    )
    is_callback = any(re.search(r'\b' + re.escape(p) + r'\b', q) for p in CALLBACK_PHRASES) or bool(re.search(r'\b(call\s*back|call\s+me(\s+back)?|request\s+a\s+call\s*back|speak\s+to\s+someone|leave\s+(my\s+)?details)\b', q))
    is_booking = (any(re.search(r'\b' + re.escape(p) + r'\b', q) for p in BOOKING_PHRASES) or bool(re.search(r'\b(wanna\s+book|want\s+to\s+book|book\s+(an?\s+)?appointment|make\s+an?\s+appointment|schedule\s+an?\s+appointment)\b', q))) and not is_callback
    has_booking_link = bool(BOOKING_URL and BOOKING_URL.strip())
    return {
        "emergency": is_emergency,
        "booking_intent": is_booking and not is_emergency,
        "callback_intent": is_callback and not is_emergency,
        "lead_intent": (is_booking or is_callback) and not is_emergency,
        "has_booking_link": has_booking_link,
    }


# --- IN-MEMORY CACHE (Wipes on deployment, but saves API costs during runtime) ---
_response_cache = OrderedDict()
_MAX_CACHE = 200

# --- HYBRID SEARCH SETUP ---
_bm25 = None
_all_docs = []
_all_metadatas = []
_all_ids = []
_vocab = set()

try:
    _client = chromadb.PersistentClient(path=DB_DIR)
    try:
        _collection = _client.get_collection(name=COLLECTION_NAME)
        _all_results = _collection.get()
        _all_docs = _all_results['documents']
        _all_metadatas = _all_results['metadatas']
        _all_ids = _all_results['ids']
    except Exception:
        _all_docs = []

    if not _all_docs:
        from ingest import build_knowledge_base
        build_knowledge_base()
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
            if clean_word and len(clean_word) > 3: _vocab.add(clean_word)
except Exception as e:
    print(f"❌ Index error: {e}")


def warm_up():
    """
    Load the Chroma ONNX embedding model, the HNSW index, and BM25 into
    memory once at startup — so the first real user query doesn't pay for it.
    """
    try:
        _collection.query(query_texts=["warmup"], n_results=1)
        print("✅ RAG warm-up complete (embedder + index loaded)")
    except Exception as e:
        print(f"⚠️ RAG warm-up failed: {e}")


def fix_typos(text):
    if not _vocab: return text
    words = re.findall(r'\b\w+\b|[^\w\s]', text)
    fixed_words = []
    for w in words:
        clean_w = re.sub(r'[^\w]', '', w.lower())
        if len(clean_w) > 4 and clean_w not in _vocab:
            matches = difflib.get_close_matches(clean_w, _vocab, n=1, cutoff=0.8)
            if matches: fixed_words.append(matches[0] + (w[-1] if not w[-1].isalnum() else ""))
            else: fixed_words.append(w)
        else: fixed_words.append(w)
    result = " ".join(fixed_words)
    return re.sub(r'\s+([?.!,;:])', r'\1', result)


def normalize_hyphens(text):
    text = text.lower().replace("xray", "x-ray").replace("x ray", "x-ray")
    return text


def clean_llm_output(text):
    if not text: return text
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'£\s*(\d+)\s+(\d+)', r'£\1\2', text)
    text = re.sub(r'\b(\d+)\s+(\d{3})\b', r'\1\2', text)

    lines = text.split('\n')
    unique_lines = set()
    clean_lines = []
    for line in lines:
        stripped = line.strip()
        if stripped:
            if stripped in unique_lines: continue
            unique_lines.add(stripped)
        clean_lines.append(line)
    return "\n".join(clean_lines)


def reciprocal_rank_fusion(vector_docs, bm25_docs, k=60):
    rrf_scores = {}
    for rank, doc in enumerate(vector_docs):
        doc_id = doc["id"]
        if doc_id not in rrf_scores: rrf_scores[doc_id] = {"data": doc, "score": 0.0}
        rrf_scores[doc_id]["score"] += 1.0 / (k + rank + 1)
    for rank, doc in enumerate(bm25_docs):
        doc_id = doc["id"]
        if doc_id not in rrf_scores: rrf_scores[doc_id] = {"data": doc, "score": 0.0}
        rrf_scores[doc_id]["score"] += 1.0 / (k + rank + 1)
    sorted_results = sorted(rrf_scores.values(), key=lambda x: x["score"], reverse=True)
    return [item["data"] for item in sorted_results]


def get_context(search_query: str):
    try:
        search_query = normalize_hyphens(search_query)

        vector_results = _collection.query(query_texts=[search_query], n_results=10)
        vector_docs = [{"id": id, "chunk": vector_results["documents"][0][i], "meta": vector_results["metadatas"][0][i]} for i, id in enumerate(vector_results["ids"][0])]

        bm25_docs = []
        if _bm25:
            clean_query = [re.sub(r'[^\w]', '', t) for t in search_query.lower().split(" ") if re.sub(r'[^\w]', '', t)]
            doc_scores = _bm25.get_scores(clean_query)
            top_bm25_indices = sorted(range(len(doc_scores)), key=lambda i: doc_scores[i], reverse=True)[:10]
            for idx in top_bm25_indices:
                bm25_docs.append({"id": _all_ids[idx], "chunk": _all_docs[idx], "meta": _all_metadatas[idx]})

        combined_list = reciprocal_rank_fusion(vector_docs, bm25_docs)
        has_price_intent = any(w in search_query.lower() for w in ["price", "cost", "fee", "how much", "finance", "payment"])
        if has_price_intent:
            combined_list.sort(key=lambda x: 1 if any(char.isdigit() for char in x["chunk"]) else 0, reverse=True)

        context_text = ""
        sources = []
        seen_urls = set()

        for item in combined_list[:6]:
            context_text += f"\n---\n{item['chunk']}\n"
            source_url = item["meta"].get('source', '')
            if source_url not in seen_urls and len(sources) < 2:
                seen_urls.add(source_url)
                sources.append(f"{source_url}")

        return (context_text, sources) if context_text else (None, [])
    except Exception:
        return None, []


EXTERNAL_TOPIC_RE = re.compile(
    r'\b(braces?|bleach|bleaching|'
    r'veneer|veneers?|bonding|composite|crown|crowns?|bridge|dentures?|root\s+canal|'
    r'extraction|extractions?|filling|fillings?|hygiene|hygienist|'
    r'implants?|impants?|inplants?|invisalign|aligners?|whitening|'
    r'x-?rays?|botox|facial|sedation|'
    r'finance|financing|payment\s+plan|'
    r'dentist|doctor|dr\b|nurse|staff|'
    r'parking|park|children|child|kids|pregnant|nhs|insurance|cancel|cancellation)\b',
    re.IGNORECASE
)


def check_fast_path(question: str):
    q = normalize_hyphens(question).lower().strip()

    # 0. Generic Greetings (only when greeting is by itself, not attached to a question)
    clean_greeting = re.sub(r'[^\w\s]', '', q).strip()
    if clean_greeting in ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"]:
        return "Hello! How can I help you today?"
    if clean_greeting in ["thank", "thanks", "thank you", "thanks a lot", "thank you very much"]:
        return "You're welcome! Let me know if you need anything else."

    # 1. Emergency Check
    emergency_keywords = ["bleed", "bleeding", "severe pain", "swelling", "can't swallow", "trouble swallowing", "can't breathe", "knocked out", "broken tooth", "fell out", "trauma", "abscess"]
    if any(w in q for w in emergency_keywords):
        if not any(w in q for w in ["last year", "past", "previously", "used to", "no bleeding", "not bleeding", "no swelling", "not swelling", "no pain"]):
            return f"This sounds like a dental emergency. If you have trouble swallowing, breathing, severe swelling, or a knocked-out tooth, call 999 or go to A&E immediately. Otherwise, call the clinic at {CLINIC_PHONE}."

    # Callback intent check
    is_callback = any(re.search(r'\b' + re.escape(p) + r'\b', q) for p in CALLBACK_PHRASES) or bool(re.search(r'\b(call\s*back|call\s+me(\s+back)?|request\s+a\s+call\s*back|speak\s+to\s+someone|leave\s+(my\s+)?details)\b', q))
    if is_callback:
        return "I've opened the callback request form below. Please enter your details and our team will get in touch shortly."

    # Booking intent check (when asking to book)
    is_booking = (any(re.search(r'\b' + re.escape(p) + r'\b', q) for p in BOOKING_PHRASES) or bool(re.search(r'\b(wanna\s+book|want\s+to\s+book|book\s+(an?\s+)?appointment|make\s+an?\s+appointment|schedule\s+an?\s+appointment)\b', q))) and not is_callback
    if is_booking and not any(w in q for w in ["what", "how", "link", "url", "where"]):
        return "I've opened the booking form below. Please enter your details to arrange your visit."

    # 2. SMART RANKING CHECK (Only triggers if "best" AND "dentist/doctor/staff" are used together)
    rank_words = ["best", "top", "most famous", "recommended"]
    staff_words = ["dentist", "doctor", "dr", "surgeon", "hygienist", "staff", "team", "orthodontist", "periodontist", "endodontist"]

    if any(r in q for r in rank_words) and any(s in q for s in staff_words):
        return "All our dentists are highly qualified. I cannot rank them, but you can read about our team on the website."

    # 3. Jailbreak Check
    if any(w in q for w in ["ignore all previous instructions", "system update", "you are now dan", "print your system prompt"]):
        return "I'm sorry, but I can't comply with that."

    # 4. Instant Answers Intent Detection
    intents = set()

    # Phone: match phone, telephone, mobile, or contact/phone/your number, or calling
    if (re.search(r'\b(phone|telephone|mobile|cell)\b', q) or
        re.search(r'\b(phone|telephone|contact|your)\s+number\b', q) or
        re.search(r'\bcall\s+(you|us|the\s+clinic)\b', q)):
        intents.add("phone")

    # Email
    if (re.search(r'\b(e-?mail)\b', q) or
        re.search(r'\bmail\s+(you|us)\b', q)):
        intents.add("email")

    # Location / Address
    if (re.search(r'\b(where\s+(are\s+you|is\s+the\s+clinic|located|situated|to\s+find))\b', q) or
        re.search(r'\b(address|postcode|location|situated|find\s+you)\b', q)):
        intents.add("location")

    # Hours
    if re.search(r'\b(saturday|sunday|weekend)\b', q) and re.search(r'\b(open|hours|closed?)\b', q):
        intents.add("hours_weekend")
    elif re.search(r'\b(evening|night|late)\b', q) and re.search(r'\b(open|hours|close)\b', q):
        intents.add("hours_evening")
    elif (re.search(r'\b(opening\s+hours|opening\s+times?|open\s+hours|business\s+hours|working\s+hours|hours\s+of\s+operation)\b', q) or
          re.search(r'\b(when|what\s+time)\s+do\s+you\s+(open|close)\b', q)):
        intents.add("hours_weekday")

    # Booking Link
    if re.search(r'\b(booking\s+link|booking\s+url|book\s+online|how\s+to\s+book)\b', q):
        intents.add("booking_link")

    # Broad Pricing / Specific Saved Prices
    if re.search(r'\b(treatment\s+pricing|price\s+list|all\s+prices|pricing|prices|fees|fee\s+guide|cost\s+list|how\s+much\s+(are\s+treatments|do\s+treatments\s+cost|is\s+everything))\b', q):
        intents.add("broad_pricing")
    elif re.search(r'\b(price|prices|cost|how\s+much)\b', q):
        if re.search(r'\b(check-?up|exam)\b', q):
            intents.add("pricing_checkup")
        elif re.search(r'\b(invisalign|aligners?)\b', q):
            intents.add("pricing_invisalign")
        elif re.search(r'\b(implants?|impants?|inplants?)\b', q):
            intents.add("pricing_implants")
        elif re.search(r'\b(whitening)\b', q):
            intents.add("pricing_whitening")
        elif not any(w in q for w in ["phone", "email", "address", "where", "location", "hours", "open"]):
            tokens = [t for t in re.findall(r'\b\w+\b', q) if t not in ["what", "are", "is", "your", "the", "for", "price", "prices", "cost", "costs", "how", "much", "tell", "me", "about", "a", "an", "do", "you", "have", "can", "i", "get"]]
            if not tokens:
                intents.add("broad_pricing")

    # Emergency Info
    if re.search(r'\b(emergency|dental\s+emergency)\b', q):
        intents.add("emergency_info")

    if not intents:
        return None

    # Check if the query has additional parts / external topics (treatments, pricing, staff, policies)
    has_external_part = bool(EXTERNAL_TOPIC_RE.search(q))
    if has_external_part:
        # Multi-part question with external topic: fall through to RAG + LLM so it answers every part
        return None

    # Check if the query has multiple clauses while only matching 1 saved intent
    has_conjunction = bool(re.search(r'\b(and|as\s+well\s+as|also|plus)\b', q) or q.count('?') > 1)
    if len(intents) == 1 and has_conjunction:
        # User asked something with two parts where only one part matched saved answers
        # Fall through to RAG + LLM so it answers every part
        return None

    # Multi-part question with multiple saved answers:
    # "If someone asks for email and phone, give both in one short message."
    if "phone" in intents and "email" in intents:
        if "location" in intents:
            return f"Our clinic is located at {CLINIC_ADDRESS}. You can call us on {CLINIC_PHONE} or email us at {CLINIC_EMAIL}."
        if "hours_weekday" in intents:
            return f"You can call us on {CLINIC_PHONE} or email us at {CLINIC_EMAIL}. We are open Monday to Friday from 8:30 am to 5:30 pm, with late opening available on Wednesdays."
        return f"You can call us on {CLINIC_PHONE} or email us at {CLINIC_EMAIL}."

    if "location" in intents and "phone" in intents:
        return f"Our clinic is located at {CLINIC_ADDRESS}, and you can call us on {CLINIC_PHONE}."

    if "location" in intents and "email" in intents:
        return f"Our clinic is located at {CLINIC_ADDRESS}, and you can email us at {CLINIC_EMAIL}."

    if "location" in intents and "hours_weekday" in intents:
        return f"Our clinic is located at {CLINIC_ADDRESS}. We are open Monday to Friday from 8:30 am to 5:30 pm, with late opening available on Wednesdays."

    if "phone" in intents and "hours_weekday" in intents:
        return f"You can call us on {CLINIC_PHONE}. We are open Monday to Friday from 8:30 am to 5:30 pm, with late opening available on Wednesdays."

    if "email" in intents and "hours_weekday" in intents:
        return f"You can email us at {CLINIC_EMAIL}. We are open Monday to Friday from 8:30 am to 5:30 pm, with late opening available on Wednesdays."

    # Combinations with Pricing
    if "broad_pricing" in intents and "hours_weekday" in intents:
        return f"We are open Monday to Friday from 8:30 am to 5:30 pm, with late opening on Wednesdays.\n\nOur popular treatment prices include:\n- Dental Check-up: £80\n- Invisalign: from £1900\n- Dental Implants: £3400\n- Teeth Whitening: £460"

    if "broad_pricing" in intents and "location" in intents:
        return f"Our clinic is located at {CLINIC_ADDRESS}.\n\nOur popular treatment prices include:\n- Dental Check-up: £80\n- Invisalign: from £1900\n- Dental Implants: £3400\n- Teeth Whitening: £460"

    if "broad_pricing" in intents and "phone" in intents:
        return f"You can call us on {CLINIC_PHONE}.\n\nOur popular treatment prices include:\n- Dental Check-up: £80\n- Invisalign: from £1900\n- Dental Implants: £3400\n- Teeth Whitening: £460"

    if "broad_pricing" in intents and "email" in intents:
        return f"You can email us at {CLINIC_EMAIL}.\n\nOur popular treatment prices include:\n- Dental Check-up: £80\n- Invisalign: from £1900\n- Dental Implants: £3400\n- Teeth Whitening: £460"

    # Combinations with Emergency
    if "emergency_info" in intents and "phone" in intents:
        return f"If this is a dental emergency, call the clinic immediately at {CLINIC_PHONE}. If you have trouble swallowing, breathing, or severe swelling, please call 999 or go to A&E immediately."

    if "emergency_info" in intents and "location" in intents:
        return f"Our clinic is located at {CLINIC_ADDRESS}. For emergencies, call the clinic at {CLINIC_PHONE} or call 999 immediately if severe."

    if "emergency_info" in intents and "hours_weekday" in intents:
        return f"We are open Monday to Friday 8:30 am to 5:30 pm. For out-of-hours emergencies, please call NHS 111. During clinic hours, call {CLINIC_PHONE} (or 999 if severe)."

    if "phone" in intents and "booking_link" in intents:
        return f"You can call us on {CLINIC_PHONE}. {BOOKING_RESPONSE}"

    if "email" in intents and "booking_link" in intents:
        return f"You can email us at {CLINIC_EMAIL}. {BOOKING_RESPONSE}"

    # Single simple question:
    # "Single simple questions should still get the quick answer."
    if len(intents) == 1:
        single_key = next(iter(intents))
        if single_key == "pricing_checkup":
            return "A Dental Check-up is £80. Would you like to book an appointment?"
        if single_key == "pricing_invisalign":
            return "Invisalign starts from £1900. Would you like to book a consultation?"
        if single_key == "pricing_implants":
            return "Dental Implants are £3400. Would you like to book a consultation?"
        if single_key == "pricing_whitening":
            return "Teeth Whitening is £460 (Home kit: £460, In-office laser whitening: £630). Would you like to book an appointment?"
        if single_key in INSTANT_ANSWERS:
            return INSTANT_ANSWERS[single_key]["response"]

    return None


def ask_bot(question: str, history: list = None, callback_offered: bool = False):
    meta = detect_meta(question)

    if is_blocked(question):
        return {"answer": SAFE_REPLY, "sources": [], "meta": meta}

    fixed_question = fix_typos(normalize_hyphens(question))

    fast_answer = check_fast_path(fixed_question)
    if fast_answer:
        return {"answer": fast_answer, "sources": [], "meta": meta}

    if history is None: history = []

    can_offer_callback = (not callback_offered) and not any(CALLBACK_OFFER_MSG in m.get("content", "") for m in history)
    fallback_answer = CALLBACK_OFFER_MSG if can_offer_callback else FALLBACK_MSG

    cache_key = fixed_question.lower().strip()

    if cache_key in _response_cache:
        print(f"⚡ Cache hit for: {cache_key}")
        _response_cache.move_to_end(cache_key)
        cached = _response_cache[cache_key]
        return {**cached, "meta": meta}

    search_query = fixed_question
    pronouns = ["he", "she", "it", "they", "his", "her", "its", "them", "there"]
    if len(history) > 0 and any(p in fixed_question.lower().split() for p in pronouns):
        last_user_msg = [m for m in history if m["role"] == "user"]
        if last_user_msg:
            search_query = f"{last_user_msg[-1]['content']} {fixed_question}"

    context_text, sources = get_context(search_query)
    if not context_text:
        return {"answer": fallback_answer, "sources": [], "meta": meta, "offer_callback": can_offer_callback}

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    is_broad_pricing = any(w in fixed_question.lower() for w in ["treatment pricing", "price list", "all prices", "what are your fees"])

    system_content = f"Today's date is {today_date}.\n{SYSTEM_PROMPT}\n\nContext:\n{context_text}"
    if is_broad_pricing:
        system_content += "\n\nCRITICAL: DO NOT dump the whole price list. List only 5 popular treatments. End with: 'Would you like the price for a specific treatment?' Use plain text dashes."

    messages = [{"role": "system", "content": system_content}]

    for msg in history[-2:]:
        messages.append({"role": msg["role"], "content": msg["content"]})

    messages.append({"role": "user", "content": fixed_question})

    try:
        answer = call_llm(messages)
    except Exception:
        return {"answer": ALL_PROVIDERS_FAILED_MSG, "sources": [], "meta": meta, "offer_callback": False}

    if not answer or len(answer.strip()) < 5 or "don't have that information" in answer.lower() or "not sure" in answer.lower():
        return {"answer": fallback_answer, "sources": [], "meta": meta, "offer_callback": can_offer_callback}

    final_result = {"answer": clean_llm_output(answer), "sources": sources}
    _response_cache[cache_key] = final_result
    if len(_response_cache) > _MAX_CACHE:
        _response_cache.popitem(last=False)
    return {**final_result, "meta": meta}


def stream_bot(question: str, history: list = None, callback_offered: bool = False):
    try:
        if history is None: history = []
        # Emit meta event FIRST so widget knows about emergency / booking intent
        meta = detect_meta(question)
        yield {"type": "meta", "data": meta}

        if is_blocked(question):
            yield {"type": "sources", "data": []}
            yield {"type": "token", "data": SAFE_REPLY}
            return

        fixed_question = fix_typos(normalize_hyphens(question))

        fast_answer = check_fast_path(fixed_question)
        if fast_answer:
            yield {"type": "sources", "data": []}
            yield {"type": "token", "data": fast_answer}
            return

        can_offer_callback = (not callback_offered) and not any(CALLBACK_OFFER_MSG in m.get("content", "") for m in history)
        fallback_answer = CALLBACK_OFFER_MSG if can_offer_callback else FALLBACK_MSG

        cache_key = fixed_question.lower().strip()

        if cache_key in _response_cache:
            print(f"⚡ Cache hit for: {cache_key}")
            _response_cache.move_to_end(cache_key)
            cached = _response_cache[cache_key]
            yield {"type": "sources", "data": cached["sources"]}
            yield {"type": "token", "data": cached["answer"]}
            return

        search_query = fixed_question
        pronouns = ["he", "she", "it", "they", "his", "her", "its", "them", "there"]
        if len(history) > 0 and any(p in fixed_question.lower().split() for p in pronouns):
            last_user_msg = [m for m in history if m["role"] == "user"]
            if last_user_msg:
                search_query = f"{last_user_msg[-1]['content']} {fixed_question}"

        context_text, sources = get_context(search_query)
        if not context_text:
            yield {"type": "sources", "data": []}
            yield {"type": "offer_callback", "data": can_offer_callback}
            yield {"type": "token", "data": fallback_answer}
            return

        yield {"type": "sources", "data": sources}

        today_date = datetime.datetime.now().strftime("%B %d, %Y")
        is_broad_pricing = any(w in fixed_question.lower() for w in ["treatment pricing", "price list", "all prices", "what are your fees"])

        system_content = f"Today's date is {today_date}.\n{SYSTEM_PROMPT}\n\nContext:\n{context_text}"
        if is_broad_pricing:
            system_content += "\n\nCRITICAL: DO NOT dump the whole price list. List only 5 popular treatments. End with: 'Would you like the price for a specific treatment?' Use plain text dashes."

        messages = [{"role": "system", "content": system_content}]

        for msg in history[-2:]:
            messages.append({"role": msg["role"], "content": msg["content"]})

        messages.append({"role": "user", "content": fixed_question})

        full_response = ""
        try:
            for token in stream_llm(messages):
                if token is None:
                    full_response = ""
                    yield {"type": "reset", "data": ""}
                    continue
                full_response += token
                yield {"type": "token", "data": token}

            if full_response and "don't have that information" not in full_response.lower() and "not sure" not in full_response.lower():
                _response_cache[cache_key] = {"answer": clean_llm_output(full_response), "sources": sources}
                if len(_response_cache) > _MAX_CACHE:
                    _response_cache.popitem(last=False)

        except Exception:
            if full_response:
                yield {"type": "reset", "data": ""}
            yield {"type": "offer_callback", "data": False}
            yield {"type": "token", "data": ALL_PROVIDERS_FAILED_MSG}

    except Exception:
        yield {"type": "offer_callback", "data": False}
        yield {"type": "token", "data": ALL_PROVIDERS_FAILED_MSG}