"""Token estimation utilities using tiktoken with fallbacks."""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

logger = logging.getLogger(__name__)

# Model to tiktoken encoding mapping
MODEL_ENCODINGS = {
    # OpenAI
    "gpt-4o": "o200k_base",
    "gpt-4o-mini": "o200k_base",
    "gpt-4-turbo": "cl100k_base",
    "gpt-4": "cl100k_base",
    "gpt-3.5-turbo": "cl100k_base",
    "text-embedding-3-small": "cl100k_base",
    "text-embedding-3-large": "cl100k_base",
    # Anthropic (approximate with cl100k_base)
    "claude-3-5-sonnet": "cl100k_base",
    "claude-3-5-haiku": "cl100k_base",
    "claude-3-opus": "cl100k_base",
    "claude-3-sonnet": "cl100k_base",
    "claude-3-haiku": "cl100k_base",
    # Default
    "default": "cl100k_base",
}


@lru_cache(maxsize=32)
def get_encoding(model: str) -> Any:
    """Get tiktoken encoding for model."""
    import tiktoken

    encoding_name = MODEL_ENCODINGS.get(model.lower(), MODEL_ENCODINGS["default"])
    try:
        return tiktoken.get_encoding(encoding_name)
    except Exception as e:
        logger.warning(f"Failed to load encoding {encoding_name}: {e}, using cl100k_base")
        return tiktoken.get_encoding("cl100k_base")


def estimate_tokens(text: str, model: str = "gpt-4o") -> int:
    """Estimate token count for text using tiktoken."""
    if not text:
        return 0
    try:
        encoding = get_encoding(model)
        return len(encoding.encode(text))
    except Exception as e:
        logger.warning(f"Token estimation failed: {e}, using char estimate")
        return estimate_tokens_char(text)


def estimate_tokens_char(text: str) -> int:
    """Fallback character-based estimation (~4 chars per token)."""
    if not text:
        return 0
    return max(1, len(text) // 4)


def estimate_message_tokens(messages: list[dict[str, Any]], model: str = "gpt-4o") -> int:
    """Estimate tokens for a list of chat messages."""
    if not messages:
        return 0

    try:
        encoding = get_encoding(model)
        total = 0
        for msg in messages:
            # Each message has overhead
            total += 4  # message overhead
            for key, value in msg.items():
                if isinstance(value, str):
                    total += len(encoding.encode(value))
                elif isinstance(value, list):
                    for item in value:
                        if isinstance(item, dict):
                            for k, v in item.items():
                                if isinstance(v, str):
                                    total += len(encoding.encode(v))
        total += 2  # final overhead
        return total
    except Exception as e:
        logger.warning(f"Message token estimation failed: {e}")
        # Rough fallback
        total_chars = sum(len(str(v)) for m in messages for v in m.values())
        return max(1, total_chars // 4)


def count_tool_call_tokens(tool_call: dict[str, Any], model: str = "gpt-4o") -> int:
    """Estimate tokens for a tool call."""
    import json
    text = json.dumps(tool_call)
    return estimate_tokens(text, model)


def count_tool_result_tokens(tool_result: dict[str, Any], model: str = "gpt-4o") -> int:
    """Estimate tokens for a tool result."""
    import json
    text = json.dumps(tool_result)
    return estimate_tokens(text, model)