import os
import datetime
import chromadb
from groq import Groq
from dotenv import load_dotenv
from client_config import SYSTEM_PROMPT

load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
groq_client = Groq(api_key=GROQ_API_KEY)

DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"
MODEL_NAME = "openai/gpt-oss-20b" 

def ask_bot(question: str):
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception as e:
        return {"error": "Database not found. Please run ingest.py first.", "sources": []}

    question_lower = question.lower()
    
    # NEW: Detect if the user is asking about a specific document
    where_filter = None
    if "october" in question_lower or "oct" in question_lower:
        where_filter = {"source": "RanFy_Monthly_Oct2026.pdf"}
    elif "timeline" in question_lower:
        where_filter = {"source": "RanFy_Company_Timeline.pdf"}

    # Dynamic top-k
    if any(word in question_lower for word in ["summary", "changed", "update", "list", "all", "compare"]):
        num_chunks = 8
    else:
        num_chunks = 5

    # Apply the filter to the query
    results = collection.query(
        query_texts=[question],
        n_results=num_chunks,
        where=where_filter
    )

    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]


    if not chunks:
        return {"answer": "I don't have any information on that.", "sources": []}

    # 2. Build context
    context_text = ""
    sources = []
    
    for chunk, meta in zip(chunks, metadatas):
        context_text += f"\n---\n{chunk}\n"
        source_label = f"{meta['source']} (Page {meta['page']})"
        if source_label not in sources:
            sources.append(source_label)

    # 3. Inject Date and Rules
    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
    final_prompt = f"""
Today's date is exactly {today_date}. 

{SYSTEM_PROMPT}

Here is the context from the documentation:
{context_text}

User Question: {question}
"""

    # 4. Ask Groq
    try:
        response = groq_client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": final_prompt}],
            temperature=0, 
            max_tokens=600
        )
        
        answer = response.choices[0].message.content.strip()
        
        # FALLBACK: If the model returns an empty string, force a refusal
        if not answer or len(answer) < 5:
            answer = "I don't have that information. Please contact us at support@ranfy.example."
            
        return {"answer": answer, "sources": sources}

    except Exception as e:
        return {"answer": "Sorry, I am having trouble connecting to the AI right now.", "sources": [], "error": str(e)}

if __name__ == "__main__":
    print("Bot is ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit"]: break
        result = ask_bot(user_input)
        print(f"\nBot: {result.get('answer')}")
        if result.get('sources'): print(f"Sources: {', '.join(result['sources'])}")
        print("\n")