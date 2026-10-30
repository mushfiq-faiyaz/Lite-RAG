import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

PROVIDERS = {
    "groq_120b": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": "openai/gpt-oss-120b"
    },
    "groq_20b": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": "openai/gpt-oss-20b"
    },
    "sambanova": {
        "base_url": "https://api.sambanova.ai/v1",
        "api_key_env": "SAMBANOVA_API_KEY",
        "default_model": "Meta-Llama-3.3-70B-Instruct"
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        # Use the automatic free router. It will pick any available free model.
        "default_model": "openrouter/free" 
    },
    "groq_qwen": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": "qwen/qwen3.8-27b"
    }
}

# The 5-Model Fallback Chain
FALLBACK_CHAIN = ["groq_120b", "groq_20b", "sambanova", "openrouter", "groq_qwen"]

def call_llm(prompt: str, max_tokens: int = 2500) -> str:
    last_error = None
    for provider_name in FALLBACK_CHAIN:
        config = PROVIDERS.get(provider_name)
        if not config: continue
        api_key = os.getenv(config["api_key_env"])
        if not api_key: 
            print(f"⚠️ Skipping {provider_name}: API key missing.")
            continue
        try:
            print(f"🤖 Trying LLM: {provider_name} ({config['default_model']})...")
            client = OpenAI(base_url=config["base_url"], api_key=api_key)
            response = client.chat.completions.create(
                model=config["default_model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=max_tokens
            )
            
            content = response.choices[0].message.content
            if content is None:
                raise Exception("Received empty response (NoneType)")
                
            print(f"✅ Success with {provider_name}")
            return content.strip()
        except Exception as e:
            print(f"❌ {provider_name} failed: {e}")
            last_error = str(e)
            continue
    raise Exception(f"All AI models failed. Last error: {last_error}")

def stream_llm(prompt: str, max_tokens: int = 2500):
    last_error = None
    for provider_name in FALLBACK_CHAIN:
        config = PROVIDERS.get(provider_name)
        if not config: continue
        api_key = os.getenv(config["api_key_env"])
        if not api_key: 
            continue
        try:
            print(f"🌊 Streaming LLM: {provider_name}...")
            client = OpenAI(base_url=config["base_url"], api_key=api_key)
            response = client.chat.completions.create(
                model=config["default_model"],
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=max_tokens,
                stream=True
            )
            for chunk in response:
                if chunk.choices[0].delta.content is not None:
                    yield chunk.choices[0].delta.content
            return
        except Exception as e:
            print(f"❌ Stream failed on {provider_name}: {e}")
            last_error = str(e)
            continue
    raise Exception(f"All AI models failed to stream. Last error: {last_error}")