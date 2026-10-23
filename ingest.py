import os
import re
import chromadb
from pypdf import PdfReader

DOCS_DIR = "docs"
DB_DIR = "chroma_db"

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

    print(f"2. Looking for PDFs in /{DOCS_DIR}...")
    pdf_files = [f for f in os.listdir(DOCS_DIR) if f.endswith('.pdf')]
    
    if not pdf_files:
        print("No PDFs found! Put some PDFs in the docs folder.")
        return

    for filename in pdf_files:
        print(f"   Reading {filename}...")
        reader = PdfReader(os.path.join(DOCS_DIR, filename))
        
        for page_num, page in enumerate(reader.pages, start=1):
            text = page.extract_text()
            if not text: continue
                
            # Simple chunking: 400 characters per chunk, with 50 characters of overlap
            chunk_size = 400
            overlap = 50
            
            for i in range(0, len(text), chunk_size - overlap):
                chunk = text[i:i + chunk_size]
                if len(chunk.strip()) < 50: 
                    continue 
                    
                # PREPEND METADATA TO HELP THE AI UNDERSTAND RECENCY
                # We add the filename so the AI sees "Monthly_Oct2026" vs "Timeline"
                enriched_chunk = f"[Source Document: {filename}]\n{chunk}"
                
                documents.append(enriched_chunk)
                metadatas.append({"source": filename, "page": page_num})
                ids.append(f"chunk_{chunk_id}")
                chunk_id += 1

    print(f"3. Found {len(documents)} chunks. Generating embeddings...")
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ Success! Database built with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()