"""Shared LLM and embedding factories (local Ollama by default, or cloud Gemini via env)."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def llm_provider() -> str:
    return (os.getenv("LLM_PROVIDER") or "").strip().lower() or "ollama"


def embed_provider() -> str:
    return (os.getenv("EMBED_PROVIDER") or "").strip().lower() or llm_provider()


def get_chat_model(num_ctx: int = 8192, num_predict: int | None = None):
    provider = llm_provider()
    if provider == "gemini":
        if not os.getenv("GOOGLE_API_KEY"):
            raise RuntimeError("GOOGLE_API_KEY must be set when LLM_PROVIDER=gemini")
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
        except ImportError as exc:
            raise RuntimeError("Install cloud extras to use Gemini: uv sync --extra cloud") from exc
        kwargs: dict = {
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
            "temperature": 0,
        }
        if num_predict is not None:
            kwargs["max_output_tokens"] = num_predict
        return ChatGoogleGenerativeAI(**kwargs)

    if provider == "ollama":
        from langchain_ollama import ChatOllama
        model = os.getenv("OLLAMA_MODEL", "llama3.2")
        kwargs = {"model": model, "temperature": 0, "num_ctx": num_ctx}
        if num_predict is not None:
            kwargs["num_predict"] = num_predict
        if os.getenv("OLLAMA_CPU_ONLY") == "1":
            kwargs["num_gpu"] = 0
        if "qwen3" in model:
            kwargs["reasoning"] = False
        base_url = os.getenv("OLLAMA_HOST") or os.getenv("OLLAMA_BASE_URL")
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOllama(**kwargs)

    raise ValueError(f"Unsupported LLM_PROVIDER: {provider!r} (expected 'ollama' or 'gemini')")


def get_embeddings():
    provider = embed_provider()
    if provider == "gemini":
        if not os.getenv("GOOGLE_API_KEY"):
            raise RuntimeError("GOOGLE_API_KEY must be set when EMBED_PROVIDER=gemini")
        try:
            from langchain_google_genai import GoogleGenerativeAIEmbeddings
        except ImportError as exc:
            raise RuntimeError("Install cloud extras to use Gemini embeddings: uv sync --extra cloud") from exc
        return GoogleGenerativeAIEmbeddings(
            model=os.getenv("GEMINI_EMBED_MODEL", "models/gemini-embedding-001")
        )

    if provider == "ollama":
        from langchain_ollama import OllamaEmbeddings
        kwargs: dict = {"model": os.getenv("EMBED_MODEL", "nomic-embed-text")}
        base_url = os.getenv("OLLAMA_HOST") or os.getenv("OLLAMA_BASE_URL")
        if base_url:
            kwargs["base_url"] = base_url
        return OllamaEmbeddings(**kwargs)

    raise ValueError(f"Unsupported EMBED_PROVIDER: {provider!r} (expected 'ollama' or 'gemini')")
