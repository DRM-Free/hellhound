"""Shared OpenAI-compatible LLM client (same stack and env contract as
willhaben-plus): LLM_API_BASE_URL / LLM_API_KEY / LLM_MODEL.

Used by the curator stage and by LLM-powered tools (e.g. the excluded-offers
reviewer). Never raises: callers check for None and degrade gracefully.
"""

from __future__ import annotations

import json
import os
import ssl
import urllib.request
from typing import Any, Dict, List, Optional


def settings() -> Dict[str, Any]:
    """Return LLM connection settings from the environment.

    LLM_API_BASE_URL defaults to the local Ollama OpenAI-compatible endpoint;
    LLM_API_KEY is ignored by local servers. LLM_MODEL defaults to
    qwen2.5-coder:7b-64k — the qwen2.5-coder model already present in the
    local Ollama store (willhaben-plus's stack uses the same).
    """
    return {
        "api_base_url": os.getenv("LLM_API_BASE_URL", "http://localhost:11434/v1"),
        "api_key": os.getenv("LLM_API_KEY", "any-string"),
        "model": os.getenv("LLM_MODEL", "qwen2.5-coder:7b-64k"),
        "timeout": int(os.getenv("LLM_TIMEOUT", "60")),
    }


def available(cfg: Optional[Dict[str, Any]] = None) -> Optional[str]:
    """Return the configured model if an OpenAI-compatible endpoint is reachable.

    Returns None when the endpoint is unreachable. Prefers the configured
    model; falls back to the first advertised model.
    """
    cfg = cfg or settings()
    base = cfg["api_base_url"].rstrip("/")
    request = urllib.request.Request(
        f"{base}/models", headers={"Authorization": f"Bearer {cfg['api_key']}"}
    )
    try:
        context = ssl.create_default_context()
        with urllib.request.urlopen(request, timeout=5, context=context) as response:
            payload = json.loads(response.read().decode("utf-8"))
        models = [m.get("id") or m.get("name") for m in payload.get("data", []) if isinstance(m, dict)]
        if not models:
            return None
        if cfg["model"] in models:
            return cfg["model"]
        return models[0]
    except Exception:  # noqa: BLE001 - local LLM is optional
        return None


def chat(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    cfg: Optional[Dict[str, Any]] = None,
    temperature: float = 0.1,
) -> Optional[str]:
    """Send a chat request and return the assistant's content, or None on failure.

    Uses the OpenAI-compatible /chat/completions endpoint (same stack as
    willhaben-plus), so Ollama and llama.cpp both work.
    """
    cfg = cfg or settings()
    base = cfg["api_base_url"].rstrip("/")
    payload = json.dumps(
        {"model": model or cfg["model"], "messages": messages, "temperature": temperature, "max_tokens": 1024}
    ).encode("utf-8")
    request = urllib.request.Request(
        f"{base}/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg['api_key']}",
        },
    )
    try:
        context = ssl.create_default_context()
        with urllib.request.urlopen(request, timeout=cfg["timeout"], context=context) as response:
            result = json.loads(response.read().decode("utf-8"))
        return result["choices"][0]["message"]["content"]
    except Exception:  # noqa: BLE001 - LLM failure must not crash callers
        return None
