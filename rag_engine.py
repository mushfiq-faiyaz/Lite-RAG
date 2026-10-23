import os
import datetime
import chromadb
from groq import Groq
from dotenv import load_dotenv
from client_config import SYSTEM_PROMPT

# Load the API key from .env
load_dotenv()
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# Initialize Groq client
groq_client = Groq(api_key=GROQ_API_KEY)

# Database settings
DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

# Using a fast, free, lightweight model
MODEL_NAME = "openai/gpt-oss-20b" 

def ask_bot(question: str):
    # 1. Connect to the database
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        collection = client.get_collection(name=COLLECTION_NAME)
    except Exception as e:
        return {"error": "Database not found. Please run ingest.py first.", "sources": []}

    # 2. Search for chunks (Dynamic top-k based on question type)
    question_lower = question.lower()
    
    # If the user asks for a summary or a list, we need more context (6 chunks instead of 3)
    if any(word in question_lower for word in ["summary", "changed", "update", "list", "all"]):
        num_chunks = 6
    else:
        num_chunks = 3

    results = collection.query(
        query_texts=[question],
        n_results=num_chunks
    )

    # Extract the text and metadata (source/page)
    chunks = results["documents"][0]
    metadatas = results["metadatas"][0]

    if not chunks:
        return {"answer": "I don't have any information on that.", "sources": []}

    # 3. Build the context string and track sources
    context_text = ""
    sources = []
    
    for chunk, meta in zip(chunks, metadatas):
        # Add the text to our context
        context_text += f"\n---\n{chunk}\n"
        # Track the source file and page number
        source_label = f"{meta['source']} (Page {meta['page']})"
        if source_label not in sources:
            sources.append(source_label)

    # 4. Inject today's date to fix the "time travel" bug
    today_date = datetime.datetime.now().strftime("%B %d, %Y")
    
    final_prompt = f"""
Today's date is exactly {today_date}. 

{SYSTEM_PROMPT}

Here is the context from the documentation:
{context_text}

User Question: {question}
"""

    # 5. Ask Groq
    try:
        response = groq_client.chat.completions.create(
            model=MODEL_NAME,
            messages=[{"role": "user", "content": final_prompt}],
            temperature=0,
            max_tokens=500
        )
        
        answer = response.choices[0].message.content.strip()
        return {"answer": answer, "sources": sources}

    except Exception as e:
        return {"answer": "Sorry, I am having trouble connecting to the AI right now.", "sources": [], "error": str(e)}


# ==========================================
# Test it locally
# ==========================================
if __name__ == "__main__":
    print("Bot is ready! Type 'exit' to quit.\n")
    while True:
        user_input = input("You: ")
        if user_input.lower() in ["exit", "quit"]:
            break
            
        result = ask_bot(user_input)
        
        if "error" in result:
            print(f"Error: {result['error']}\n")
        else:
            print(f"\nBot: {result['answer']}")
            if result['sources']:
                print(f"Sources: {', '.join(result['sources'])}")
            print("\n")