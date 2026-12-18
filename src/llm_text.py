"""Turn a chat model reply into plain text, whichever provider produced it.

Ollama returns `content` as a string. Gemini (and other providers) can return a list of content
blocks such as [{"type": "text", "text": "..."}], possibly with reasoning blocks mixed in.
Code that runs regexes on a reply must go through `reply_text` first.
"""


def reply_text(content) -> str:
    """Plain text of a message's content. Keeps line breaks; ignores reasoning and other non-text blocks."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        content = [content]
    parts = []
    for block in content:
        if isinstance(block, str):
            parts.append(block)
        elif isinstance(block, dict) and block.get("type", "text") == "text" and isinstance(block.get("text"), str):
            parts.append(block["text"])
    return "\n".join(parts)
