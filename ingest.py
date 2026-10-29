import os
import re
import chromadb
from pypdf import PdfReader

DOCS_DIR = "docs"
DB_DIR = "chroma_db"

def chunk_text(text, max_chars=600):
    text = re.sub(r'\n+', '\n', text)
    text = re.sub(r' +', ' ', text)
    lines = text.split('\n')
    chunks = []
    current_chunk = ""
    for line in lines:
        line = line.strip()
        if not line: continue
        if len(current_chunk) + len(line) < max_chars:
            current_chunk += line + " "
        else:
            if current_chunk: chunks.append(current_chunk.strip())
            current_chunk = line + " "
    if current_chunk: chunks.append(current_chunk.strip())
    return chunks

def build_knowledge_base():
    print("1. Connecting to ChromaDB...")
    client = chromadb.PersistentClient(path=DB_DIR)
    
    try:
        client.delete_collection("client_knowledge")
    except:
        pass
        
    collection = client.create_collection(name="client_knowledge")

    documents = []
    metadatas = []
    ids = []
    chunk_id = 0

    if os.path.exists(DOCS_DIR):
        files = [f for f in os.listdir(DOCS_DIR) if f.endswith('.pdf') or f.endswith('.txt')]
        if files:
            print(f"2. Reading manual files in /{DOCS_DIR}...")
            for filename in files:
                print(f"   📄 Reading {filename}...")
                full_text = ""
                if filename.endswith('.pdf'):
                    reader = PdfReader(os.path.join(DOCS_DIR, filename))
                    for page in reader.pages:
                        full_text += (page.extract_text() or "") + "\n"
                elif filename.endswith('.txt'):
                    with open(os.path.join(DOCS_DIR, filename), 'r', encoding='utf-8') as f:
                        full_text = f.read()
                
                for chunk in chunk_text(full_text, max_chars=600):
                    if len(chunk.strip()) < 20: continue
                    enriched_chunk = f"[Source Document: {filename}]\n{chunk}"
                    documents.append(enriched_chunk)
                    metadatas.append({"source": filename, "page": "Document"})
                    ids.append(f"doc_{chunk_id}")
                    chunk_id += 1

    if not documents:
        print("❌ No data found to ingest. Make sure you have files in the 'docs' folder.")
        return

    print(f"3. Generating embeddings for {len(documents)} chunks...")
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ Success! Database built with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()