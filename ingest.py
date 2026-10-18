import os
import chromadb
from pypdf import PdfReader

DOCS_DIR = "docs"
DB_DIR = "chroma_db"

def build_knowledge_base():
    print("1. Connecting to ChromaDB...")
    client = chromadb.PersistentClient(path=DB_DIR)
    
    # Delete old database if it exists so we start fresh
    try:
        client.delete_collection("client_knowledge")
    except:
        pass
        
    # Create a new collection (Chroma uses ONNX under the hood by default)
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
            if not text:
                continue
                
            # Simple chunking: 600 characters per chunk, with 100 characters of overlap
            chunk_size = 600
            overlap = 100
            
            for i in range(0, len(text), chunk_size - overlap):
                chunk = text[i:i + chunk_size]
                if len(chunk.strip()) < 50: 
                    continue # Skip tiny fragments
                    
                documents.append(chunk)
                # Store where this chunk came from so we can cite it later
                metadatas.append({"source": filename, "page": page_num})
                ids.append(f"chunk_{chunk_id}")
                chunk_id += 1

    print(f"3. Found {len(documents)} chunks. Generating embeddings (this may take a few seconds)...")
    
    # Add to database. Chroma automatically converts text to embeddings here.
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    
    print(f"✅ Success! Database built with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()