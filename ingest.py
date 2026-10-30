import os
import re
import chromadb
from pypdf import PdfReader

DOCS_DIR = "docs"
DB_DIR = "chroma_db"
COLLECTION_NAME = "client_knowledge"

def chunk_text(text, max_chars=600, overlap_sentences=2):
    # Clean up extra spaces
    text = re.sub(r'\n+', ' ', text)
    text = re.sub(r' +', ' ', text).strip()
    
    # Split by sentence boundaries (keeps prices like £3590 intact)
    sentences = re.split(r'(?<=[.!?]) +', text)
    
    chunks = []
    current_chunk = []
    current_length = 0
    
    for sentence in sentences:
        if current_length + len(sentence) < max_chars:
            current_chunk.append(sentence)
            current_length += len(sentence) + 1
        else:
            if current_chunk:
                chunks.append(" ".join(current_chunk))
            
            # Sliding window: keep the last N sentences for overlap
            if overlap_sentences > 0 and len(current_chunk) > overlap_sentences:
                current_chunk = current_chunk[-overlap_sentences:]
                current_length = sum(len(s) + 1 for s in current_chunk)
            else:
                current_chunk = []
                current_length = 0
                
            current_chunk.append(sentence)
            current_length += len(sentence) + 1
            
    if current_chunk:
        chunks.append(" ".join(current_chunk))
        
    return chunks

def build_knowledge_base():
    print("1. Reading manual files in /docs...")
    
    documents = []
    metadatas = []
    ids = []
    chunk_id = 0

    if os.path.exists(DOCS_DIR):
        files = [f for f in os.listdir(DOCS_DIR) if f.endswith('.pdf') or f.endswith('.txt')]
        if not files:
            print("❌ No data found in docs folder. Aborting to protect existing DB.")
            return

        for filename in files:
            print(f"   📄 Reading {filename}...")
            full_text = ""
            try:
                if filename.endswith('.pdf'):
                    reader = PdfReader(os.path.join(DOCS_DIR, filename))
                    for page in reader.pages:
                        full_text += (page.extract_text() or "") + "\n"
                elif filename.endswith('.txt'):
                    with open(os.path.join(DOCS_DIR, filename), 'r', encoding='utf-8') as f:
                        full_text = f.read()
            except Exception as e:
                print(f"   ❌ Failed to read {filename}: {e}. Aborting.")
                return
            
            for chunk in chunk_text(full_text, max_chars=600, overlap_sentences=2):
                if len(chunk.strip()) < 20: continue
                enriched_chunk = f"[Source Document: {filename}]\n{chunk}"
                documents.append(enriched_chunk)
                metadatas.append({"source": filename})
                ids.append(f"doc_{chunk_id}")
                chunk_id += 1

    if not documents:
        print("❌ No text extracted. Aborting to protect existing DB.")
        return

    print(f"2. Successfully read {len(documents)} chunks into memory.")
    print("3. Connecting to ChromaDB and wiping old database...")
    
    client = chromadb.PersistentClient(path=DB_DIR)
    try:
        client.delete_collection(name=COLLECTION_NAME)
    except:
        pass
        
    collection = client.create_collection(name=COLLECTION_NAME)

    print(f"4. Generating embeddings and saving to disk...")
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ Success! Database rebuilt with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()