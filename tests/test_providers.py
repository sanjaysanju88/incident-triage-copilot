import pytest

from src.rag.ingest import collection_name
from src.rag.providers import embed_provider, get_chat_model, get_embeddings, llm_provider


def test_defaults_to_ollama(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("EMBED_PROVIDER", raising=False)
    assert llm_provider() == "ollama"
    assert embed_provider() == "ollama"
    assert collection_name() == "runbooks"


def test_gemini_collection_is_isolated_from_ollama(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("EMBED_PROVIDER", raising=False)
    assert collection_name() == "runbooks_gemini"


def test_gemini_requires_google_api_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.delenv("EMBED_PROVIDER", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        get_chat_model()
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        get_embeddings()


def test_ollama_respects_ollama_host(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", "http://host.docker.internal:11434")
    llm = get_chat_model()
    emb = get_embeddings()
    assert llm.base_url == "http://host.docker.internal:11434"
    assert emb.base_url == "http://host.docker.internal:11434"


def test_unknown_provider_raises_value_error(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "unknown_provider")
    with pytest.raises(ValueError, match="Unsupported LLM_PROVIDER"):
        get_chat_model()
