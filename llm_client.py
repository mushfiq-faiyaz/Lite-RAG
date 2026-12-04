import os
import queue
import threading
import time
from openai import OpenAI
from httpx import Timeout
from dotenv import load_dotenv

load_dotenv()

PROVIDERS = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "api_key_env": "OPENROUTER_API_KEY",
        "model_env": "OPENROUTER_MODEL",
        "default_model": os.getenv("OPENROUTER_MODEL", "").strip() or "openrouter/free",
    },
    "groq": {
        "base_url": "https://api.groq.com/openai/v1",
        "api_key_env": "GROQ_API_KEY",
        "model_env": "GROQ_MODEL",
        "default_model": os.getenv("GROQ_MODEL", "").strip() or "openai/gpt-oss-20b",
    },
    "cohere": {
        "base_url": "https://api.cohere.ai/compatibility/v1",
        "api_key_env": "COHERE_API_KEY",
        "model_env": "COHERE_MODEL",
        "default_model": os.getenv("COHERE_MODEL", "").strip() or "command-a-03-2025",
    },
}

FALLBACK_CHAIN = [
    "openrouter",
    "groq",
    "cohere",
]

# Wall-clock time allowed for a provider to emit its first content token.
# Prevents slow providers (e.g. OpenRouter SSE keepalives) from stalling UX.
FIRST_TOKEN_TIMEOUT = 3.0
CHUNK_TIMEOUT = 3.5

# Cache clients so we don't build a new HTTP client (and re-open TLS)
# for every request / every fallback hop.
_sync_clients = {}
_stream_clients = {}


def get_model(provider_name: str) -> str:
    """Return the configured model for a provider, reading env vars dynamically."""
    config = PROVIDERS[provider_name]
    env_val = os.getenv(config["model_env"], "").strip()
    return env_val or config["default_model"]


def _build_client(provider_name, read_timeout):
    config = PROVIDERS.get(provider_name)
    if not config:
        return None
    api_key = os.getenv(config["api_key_env"])
    if not api_key:
        return None
    return OpenAI(
        base_url=config["base_url"],
        api_key=api_key,
        timeout=Timeout(connect=2.0, read=read_timeout, write=2.0, pool=2.0),
    )


def _get_sync_client(name):
    if name not in _sync_clients:
        # Tighter timeout for primary (openrouter) so slow responses fail over quickly.
        read_timeout = 5.0 if name == "openrouter" else 10.0
        _sync_clients[name] = _build_client(name, read_timeout=read_timeout)
    return _sync_clients[name]


def _get_stream_client(name):
    if name not in _stream_clients:
        # Tight read timeout -> if a provider stalls for 3.5s between chunks,
        # we give up and immediately try the next provider.
        _stream_clients[name] = _build_client(name, read_timeout=CHUNK_TIMEOUT)
    return _stream_clients[name]


def warm_up_clients():
    """Instantiate all provider clients at startup (no network I/O)."""
    for p in FALLBACK_CHAIN:
        _get_sync_client(p)
        _get_stream_client(p)
    print("✅ LLM clients pre-initialised")


def call_llm(messages: list, max_tokens: int = 600) -> str:
    last_error = None
    for provider_name in FALLBACK_CHAIN:
        client = _get_sync_client(provider_name)
        if client is None:
            continue
        model = get_model(provider_name)
        try:
            print(f"🤖 Trying LLM: {provider_name} ({model})...")
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.1,
                max_tokens=max_tokens,
            )
            content = response.choices[0].message.content
            if content is None or len(content.strip()) == 0:
                raise Exception("Received empty response (NoneType)")
            print(f"✅ Success with {provider_name}")
            return content.strip()
        except Exception as e:
            print(f"❌ {provider_name} failed: {e}")
            last_error = str(e)
            continue
    raise Exception(f"All AI models failed. Last error: {last_error}")


def _close_stream(response):
    close_fn = getattr(response, "close", None)
    if callable(close_fn):
        try:
            close_fn()
        except Exception:
            pass


def _stream_single_provider(client, model: str, messages: list, max_tokens: int):
    """Stream tokens from a single provider with strict first-token & chunk timeouts."""
    token_queue: queue.Queue = queue.Queue()
    cancel_event = threading.Event()
    stream_holder = {"response": None}

    def _worker():
        try:
            response = client.chat.completions.create(
                model=model,
                messages=messages,
                temperature=0.1,
                max_tokens=max_tokens,
                stream=True,
            )
            stream_holder["response"] = response
            if cancel_event.is_set():
                _close_stream(response)
                return
            for chunk in response:
                if cancel_event.is_set():
                    break
                choices = getattr(chunk, "choices", None)
                if not choices:
                    continue
                delta = choices[0].delta.content
                if delta:
                    token_queue.put(("token", delta))
            token_queue.put(("done", None))
        except Exception as exc:
            if not cancel_event.is_set():
                token_queue.put(("error", exc))
        finally:
            if stream_holder["response"] is not None:
                _close_stream(stream_holder["response"])

    worker = threading.Thread(target=_worker, daemon=True)
    worker.start()

    yielded_any = False
    deadline = time.monotonic() + FIRST_TOKEN_TIMEOUT

    while True:
        if not yielded_any:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                cancel_event.set()
                _close_stream(stream_holder["response"])
                raise TimeoutError(f"Timed out after {FIRST_TOKEN_TIMEOUT}s waiting for first token")
            timeout = remaining
        else:
            timeout = CHUNK_TIMEOUT

        try:
            kind, payload = token_queue.get(timeout=timeout)
        except queue.Empty:
            cancel_event.set()
            _close_stream(stream_holder["response"])
            raise TimeoutError("Stream stalled")

        if kind == "token":
            yielded_any = True
            yield payload
        elif kind == "done":
            if not yielded_any:
                raise Exception("Received empty stream")
            return
        elif kind == "error":
            raise payload


def stream_llm(messages: list, max_tokens: int = 600):
    last_error = None
    has_emitted_any = False
    for provider_name in FALLBACK_CHAIN:
        client = _get_stream_client(provider_name)
        if client is None:
            continue
        model = get_model(provider_name)
        try:
            print(f"🌊 Streaming LLM: {provider_name} ({model})...")
            if has_emitted_any:
                # Signal caller to clear any partial text from a failed prior provider.
                yield None
                has_emitted_any = False
            for token in _stream_single_provider(client, model, messages, max_tokens):
                has_emitted_any = True
                yield token
            return
        except Exception as e:
            print(f"❌ Stream failed on {provider_name}: {e}")
            last_error = str(e)
            continue
    raise Exception(f"All AI models failed to stream. Last error: {last_error}")
