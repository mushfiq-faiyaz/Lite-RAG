import os
import re
import time
import random
import chromadb
from pypdf import PdfReader
import requests
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from client_config import TARGET_URLS

DOCS_DIR = "docs"
DB_DIR = "chroma_db"

def scrape_website(start_url, visited):
    print(f"   🕷️ Crawling {start_url}...")
    queue = [start_url]
    base_domain = urlparse(start_url).netloc
    scraped_pages = []
    
    pages_this_run = 0
    max_pages = 60 # Increased slightly to ensure we get all sub-pages

    while queue and pages_this_run < max_pages:
        url = queue.pop(0)
        if url in visited: continue
        
        visited.add(url)
        pages_this_run += 1
        
        try:
            # Use a realistic browser User-Agent
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5'
            }
            
            # THE FIX: Wait 1 to 2 seconds randomly before every request
            time.sleep(random.uniform(1.0, 2.0))
            
            response = requests.get(url, headers=headers, timeout=10)
            
            # Skip broken pages (404, 500, etc.)
            if response.status_code != 200:
                print(f"   ⚠️ Skipped {url} (Status: {response.status_code})")
                continue

            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Skip pages that are actually 404 error pages disguised as 200 OK
            if "page not found" in soup.title.string.lower() if soup.title else False:
                continue
                
            for element in soup(["script", "style", "nav", "footer", "header", "form", "noscript", "iframe"]):
                element.decompose()
                
            text = soup.get_text(separator='\n')
            if text.strip() and "page not found" not in text.lower()[:200]:
                scraped_pages.append((url, text)) 
            
            for a_tag in soup.find_all('a', href=True):
                link = urljoin(url, a_tag['href'])
                if urlparse(link).netloc == base_domain and '#' not in link and link not in visited:
                    queue.append(link)
                    
        except Exception as e:
            print(f"   Failed to crawl {url}: {e}")
            
    print(f"   ✅ Crawled {pages_this_run} new pages.")
    return scraped_pages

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

    global_visited = set()

    if TARGET_URLS:
        print("2. Scraping websites...")
        for url in TARGET_URLS:
            if url in global_visited:
                continue

            scraped_pages = scrape_website(url, global_visited)
            
            for page_url, text in scraped_pages:
                for chunk in chunk_text(text, max_chars=600):
                    if len(chunk.strip()) < 50: continue
                    
                    enriched_chunk = f"[Source Website: {page_url}]\n{chunk}"
                    documents.append(enriched_chunk)
                    metadatas.append({"source": page_url, "page": "Web"})
                    ids.append(f"web_{chunk_id}")
                    chunk_id += 1
        print(f"   ✅ Added website data.")

    if os.path.exists(DOCS_DIR):
        pdf_files = [f for f in os.listdir(DOCS_DIR) if f.endswith('.pdf')]
        if pdf_files:
            print(f"3. Reading PDFs in /{DOCS_DIR}...")
            for filename in pdf_files:
                reader = PdfReader(os.path.join(DOCS_DIR, filename))
                full_text = ""
                for page in reader.pages:
                    full_text += (page.extract_text() or "") + "\n"
                
                for chunk in chunk_text(full_text, max_chars=600):
                    if len(chunk.strip()) < 50: continue
                        
                    enriched_chunk = f"[Source Document: {filename}]\n{chunk}"
                    documents.append(enriched_chunk)
                    metadatas.append({"source": filename, "page": "PDF"})
                    ids.append(f"pdf_{chunk_id}")
                    chunk_id += 1

    if not documents:
        print("❌ No data found to ingest.")
        return

    print(f"4. Generating embeddings for {len(documents)} chunks...")
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ Success! Database built with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()