"""Gemini returns a list of content blocks where Ollama returns a string. Both must work everywhere."""
from types import SimpleNamespace

from src.llm_text import reply_text


def test_string_content_is_returned_unchanged():
    assert reply_text("TYPES: a\nDETAILS: b") == "TYPES: a\nDETAILS: b"


def test_text_blocks_are_joined_and_keep_line_breaks():
    blocks = [{"type": "text", "text": "COMPARISON: x\nRUNBOOK: y"}, {"type": "text", "text": "CONFIDENCE: low"}]
    assert reply_text(blocks) == "COMPARISON: x\nRUNBOOK: y\nCONFIDENCE: low"


def test_reasoning_blocks_are_ignored():
    blocks = [{"type": "thinking", "thinking": "secret chain of thought"},
              {"type": "reasoning", "text": "also hidden"},
              {"type": "text", "text": "the answer"}]
    assert reply_text(blocks) == "the answer"


def test_plain_strings_inside_a_list_and_missing_content():
    assert reply_text(["one", "two"]) == "one\ntwo"
    assert reply_text(None) == ""
    assert reply_text([]) == ""


def test_query_rewrite_accepts_a_block_list_reply(monkeypatch, tmp_path):
    """Regression: the deployed app crashed with 'expected string or bytes-like object, got list'."""
    from src.rag import query_rewrite

    class BlockLLM:
        def invoke(self, prompt):
            return SimpleNamespace(content=[{"type": "text", "text": "TYPES: memory leak; oom\nDETAILS: Heap grows."}])

    monkeypatch.setattr(query_rewrite, "get_chat_model", lambda **kwargs: BlockLLM())
    monkeypatch.setattr(query_rewrite, "CACHE", tmp_path / "rewrite_cache.json")
    out = query_rewrite.rewrite_query("checkout-api heap usage 91%")
    assert out.startswith("TYPES: memory leak; oom") and "Heap grows." in out
