"""Pluggable phrasing providers.

Default: rule-based templates (no API key needed, works offline).
Optional: if ``MAISHAGO_LLM_API_KEY`` is set, an OpenAI-compatible chat
endpoint may *rephrase* template text.  Prices are decided in code before
phrasing, and any rephrasing that drops or alters a number is rejected in
favour of the original template text -- the LLM can never change a price,
account number or reference.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .language import numbers_in


class RuleBasedPhrasing:
    name = "rule-based"

    def phrase(self, text: str, lang: str) -> str:
        return text


class LLMPhrasing:
    """Rephrase via an OpenAI-compatible /chat/completions endpoint."""

    name = "llm"

    def __init__(self, api_key: str, model: str,
                 base_url: str = "https://api.openai.com/v1",
                 timeout: float = 10.0):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def phrase(self, text: str, lang: str) -> str:
        try:
            payload = json.dumps({
                "model": self.model,
                "messages": [
                    {"role": "system", "content": (
                        "You rephrase short sales-chat messages for a Nigerian "
                        f"shop assistant. Reply in {lang}. Keep every number, "
                        "price, name and reference EXACTLY as given. Do not "
                        "add offers, discounts or new information. Output "
                        "only the rephrased message.")},
                    {"role": "user", "content": text},
                ],
                "temperature": 0.4,
            }).encode()
            req = urllib.request.Request(
                f"{self.base_url}/chat/completions", data=payload,
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {self.api_key}"})
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.load(resp)
            out = data["choices"][0]["message"]["content"].strip()
        except Exception:
            return text  # any failure -> template text, demo never breaks
        if not out or numbers_in(out) != numbers_in(text):
            return text  # numbers changed -> reject rephrasing
        return out


def get_phrasing_provider():
    """LLM phrasing only when a key is configured; templates otherwise."""
    key = os.environ.get("MAISHAGO_LLM_API_KEY", "").strip()
    if key:
        return LLMPhrasing(
            api_key=key,
            model=os.environ.get("MAISHAGO_LLM_MODEL", "gpt-4o-mini"),
            base_url=os.environ.get("MAISHAGO_LLM_BASE_URL",
                                    "https://api.openai.com/v1"))
    return RuleBasedPhrasing()
