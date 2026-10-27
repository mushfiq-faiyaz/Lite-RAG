import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

PROVIDERS = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "default_model": "openai/gpt-oss-20b"
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "default_model": "meta-llama/llama-3.3-70b-instruct:free"
    }
}

def call_llm(prompt: str, provider: str, model: str = None, max_tokens: int = 800) -> str:
    config = PROVIDERS.get(provider)
    if not config: raise ValueError(f"Provider '{provider}' not configured.")
    api_key = os.getenv(config["api_key_env"])
    if not api_key: raise ValueError(f"API key for {provider} not found.")
    model_name = model or config["default_model"]

    try:
        client = OpenAI(base_url=config["base_url"], api_key=api_key)
        response = client.chat.completions.create(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,
            max_tokens=max_tokens
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        print(f"❌ Provider '{provider}' failed: {e}")
        raise e

def stream_llm(prompt: str, provider: str, model: str = None, max_tokens: int = 800):
    config = PROVIDERS.get(provider)
    if not config: raise ValueError(f"Provider '{provider}' not configured.")
    api_key = os.getenv(config["api_key_env"])
    if not api_key: raise ValueError(f"API key for {provider} not found.")
    model_name = model or config["default_model"]

    client = OpenAI(base_url=config["base_url"], api_key=api_key)
    response = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=max_tokens,
        stream=True
    )
    
    for chunk in response:
        if chunk.choices[0].delta.content is not None:
            yield chunk.choices[0].delta.content