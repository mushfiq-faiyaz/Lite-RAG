import os
import re
import time
import random
import chromadb
from pypdf import PdfReader
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from client_config import TARGET_URLS

# Use curl_cffi to impersonate a real browser's TLS fingerprint
from curl_cffi import requests

DOCS_DIR = "docs"
DB_DIR = "chroma_db"

def scrape_website(start_url, visited):
    print(f"   🕷️ Crawling {start_url}...")
    queue = [start_url]
    base_domain = urlparse(start_url).netloc
    scraped_pages = []
    
    pages_this_run = 0
    max_pages = 100 

    IMPERSONATIONS = ["chrome124", "safari184", "chrome133a", "safari170"]

    while queue and pages_this_run < max_pages:
        url = queue.pop(0)
        if url in visited: continue
        
        visited.add(url)
        pages_this_run += 1
        
        max_retries = 3
        success = False
        
        for attempt in range(max_retries):
            try:
                imp = IMPERSONATIONS[attempt % len(IMPERSONATIONS)]
                time.sleep(random.uniform(1.0, 2.5))
                
                response = requests.get(url, impersonate=imp, timeout=15)
                
                final_url = response.url
                if urlparse(final_url).netloc != base_domain:
                    base_domain = urlparse(final_url).netloc

                if response.status_code == 403 or response.status_code == 429 or response.status_code >= 500:
                    print(f"   ⏳ Blocked ({response.status_code}) on {url}. Retrying ({attempt+1}/{max_retries})...")
                    time.sleep(random.uniform(3, 6)) 
                    continue

                if response.status_code == 404:
                    print(f"   ⚠️ Skipped {url} (Dead Link 404)")
                    success = True
                    break

                if response.status_code != 200:
                    print(f"   ⚠️ Skipped {url} (Status: {response.status_code})")
                    success = True
                    break

                if not response.text or "text/html" not in response.headers.get("Content-Type", ""):
                    success = True
                    break

                soup = BeautifulSoup(response.text, 'html.parser')
                
                if "page not found" in soup.title.string.lower() if soup.title else False:
                    success = True
                    break
                    
                for element in soup(["script", "style", "nav", "footer", "header", "form", "noscript", "iframe"]):
                    element.decompose()
                    
                text = soup.get_text(separator='\n')
                if text.strip() and "page not found" not in text.lower()[:200]:
                    scraped_pages.append((final_url, text)) 
                
                for a_tag in soup.find_all('a', href=True):
                    link = urljoin(final_url, a_tag['href'])
                    if urlparse(link).netloc == base_domain and '#' not in link and link not in visited:
                        queue.append(link)
                
                success = True
                break
                
            except Exception as e:
                print(f"   ❌ Failed to crawl {url} with {imp}: {e}. Retrying ({attempt+1}/{max_retries})...")
                time.sleep(3)
                
        if not success:
            print(f"   🚨 Gave up on {url} after {max_retries} attempts.")
            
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
            if url in global_visited: continue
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

    # Read TXT and PDF files from /docs
    if os.path.exists(DOCS_DIR):
        files = [f for f in os.listdir(DOCS_DIR) if f.endswith('.pdf') or f.endswith('.txt')]
        if files:
            print(f"3. Reading files in /{DOCS_DIR}...")
            for filename in files:
                full_text = ""
                if filename.endswith('.pdf'):
                    reader = PdfReader(os.path.join(DOCS_DIR, filename))
                    for page in reader.pages:
                        full_text += (page.extract_text() or "") + "\n"
                elif filename.endswith('.txt'):
                    with open(os.path.join(DOCS_DIR, filename), 'r', encoding='utf-8') as f:
                        full_text = f.read()
                
                for chunk in chunk_text(full_text, max_chars=600):
                    if len(chunk.strip()) < 50: continue
                    enriched_chunk = f"[Source Document: {filename}]\n{chunk}"
                    documents.append(enriched_chunk)
                    metadatas.append({"source": filename, "page": "Document"})
                    ids.append(f"doc_{chunk_id}")
                    chunk_id += 1
            print(f"   ✅ Added local documents.")

    if not documents:
        print("❌ No data found to ingest.")
        return

    print(f"4. Generating embeddings for {len(documents)} chunks...")
    collection.add(documents=documents, metadatas=metadatas, ids=ids)
    print(f"✅ Success! Database built with {len(documents)} chunks.")

if __name__ == "__main__":
    build_knowledge_base()