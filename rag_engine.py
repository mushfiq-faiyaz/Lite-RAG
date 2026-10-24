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

def ask_bot(question: str):
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception as e:
        return {"error": "Database not found. Please run ingest.py first.", "sources": []}

    question_lower = question.lower()
    
    # We removed the hardcoded RanFy where_filter. It now searches the whole database.
    where_filter = None

    if any(word in question_lower for word in ["summary", "changed", "update", "list", "all", "compare"]):
        num_chunks = 8 
    else:
        num_chunks = 5 

    results = collection.query(
        query_texts=[question],
        n_results=num_chunks,
        where=where_filter
    )

    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]

    if not chunks:
        return {"answer": "I don't have any information on that.", "sources": []}

    context_text = ""
    sources = []
    
    for chunk, meta in zip(chunks, metadatas):
        context_text += f"\n---\n{chunk}\n"
        if meta['page'] == "Web":
            source_label = f"{meta['source']} (Web Page)"
        else:
            source_label = f"{meta['source']} (Page {meta['page']})"
            
        if source_label not in sources:
            sources.append(source_label)

    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
    final_prompt = f"""
Today's date is exactly {today_date}. 

{SYSTEM_PROMPT}

Here is the context from the documentation:
{context_text}

User Question: {question}
"""

    try:
        response = groq_client.chat.completions.create(
            model="openai/gpt-oss-20b",
            messages=[{"role": "user", "content": final_prompt}],
            temperature=0, 
            max_tokens=300 
        )
    except Exception as e:
        print(f"Primary model failed, falling back... Error: {e}")
        try:
            response = groq_client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=[{"role": "user", "content": final_prompt}],
                temperature=0, 
                max_tokens=300
            )
        except Exception as e2:
            return {"answer": "Sorry, the AI service is currently down.", "sources": [], "error": str(e2)}
        
    answer = response.choices[0].message.content.strip()
    
    if not answer or len(answer) < 5:
        answer = "I don't have that information. Please contact the clinic directly."
        
    return {"answer": answer, "sources": sources}

if __name__ == "__main__":
    print("Bot is ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit"]: break
        result = ask_bot(user_input)
        print(f"\nBot: {result.get('answer')}")
        if result.get('sources'): print(f"Sources: {', '.join(result['sources'])}")
        print("\n")