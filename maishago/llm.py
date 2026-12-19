"""Pluggable phrasing providers.

Default: rule-based templates (no API key needed, works offline).
Optional: set ``GEMINI_API_KEY`` (free tier, Google AI Studio) for
Gemini, or ``MAISHAGO_LLM_API_KEY``/``MAISHAGO_LLM_BASE_URL``/
``MAISHAGO_LLM_MODEL`` for any OpenAI-compatible provider, to *rephrase*
template text with conversation context.  Prices are decided in code before
phrasing, and any rephrasing that drops or alters a number is rejected in
favour of the original template text -- the LLM can never change a price,
account number or reference.
"""
from __future__ import annotations

import json
import os
import urllib.request

from .language import numbers_in


_SYSTEM = (
    "You are MaiShago, a friendly Nigerian shop assistant chatting on "
    "WhatsApp. Rephrase the given reply so it sounds like a real person "
    "texting, in {lang} only. Acknowledge what the buyer just said when "
    "the context shows it, vary your wording from earlier replies, and "
    "keep it short and warm. Keep EVERY number, price, account number, "
    "name and reference EXACTLY as given. Do not add offers, discounts, "
    "prices or new information. Never use an em dash or three hyphens, "
    "use commas and full stops instead. Do not mention AI. "
    "Output only the rephrased message."
)


def _clean(out: str) -> str:
    """Strip dash separators the owner does not want in chat copy."""
    return out.replace("\u2014", ",").replace("---", ",").strip()


def _valid(out: str, original: str) -> bool:
    out = _clean(out)
    return bool(out) and numbers_in(out) == numbers_in(original) \
        and len(out) <= len(original) * 2 + 240


def _prompt(text: str, context: dict | None) -> str:
    if not context:
        return text
    recent = context.get("recent") or []
    lines = [f"{m.get('role')}: {m.get('text')}" for m in recent[-4:]]
    return (f"Context: state={context.get('state')}, "
            f"product={context.get('product')}, "
            f"quantity={context.get('quantity')}, "
            f"current_price={context.get('current_price')}, "
            f"agreed_price={context.get('agreed_price')}\n"
            + "\n".join(lines) + f"\n\nReply to rephrase:\n{text}")


class RuleBasedPhrasing:
    name = "rule-based"

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        return text


class GeminiPhrasing:
    """Gemini generateContent API (free tier via Google AI Studio)."""

    name = "gemini"

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash",
                 timeout: float = 4.0, transport=None):
        self.api_key, self.model = api_key, model
        self.timeout, self.transport = timeout, transport

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        try:
            url = ("https://generativelanguage.googleapis.com/v1beta/"
                   f"models/{self.model}:generateContent")
            headers = {"Content-Type": "application/json",
                       "x-goog-api-key": self.api_key}
            payload = {
                "systemInstruction": {"parts": [
                    {"text": _SYSTEM.format(lang=lang)}]},
                "contents": [{"parts": [{"text": _prompt(text, context)}]}],
                "generationConfig": {"temperature": 0.7,
                                     "maxOutputTokens": 300},
            }
            if self.transport is not None:
                data = self.transport(url, headers, payload, self.timeout)
            else:
                req = urllib.request.Request(
                    url, data=json.dumps(payload).encode(), headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = json.load(r)
            out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception:
            return text  # timeout/error -> template, demo never breaks
        out = _clean(out)
        return out if _valid(out, text) else text


class LLMPhrasing:
    """Rephrase via an OpenAI-compatible /chat/completions endpoint."""

    name = "llm"

    def __init__(self, api_key: str, model: str,
                 base_url: str = "https://api.openai.com/v1",
                 timeout: float = 4.0, transport=None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        try:
            payload_dict = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": _SYSTEM.format(lang=lang)},
                    {"role": "user", "content": _prompt(text, context)},
                ],
                "temperature": 0.7,
            }
            if self.transport is not None:
                data = self.transport(
                    f"{self.base_url}/chat/completions",
                    {"Authorization": f"Bearer {self.api_key}"},
                    payload_dict, self.timeout)
            else:
                req = urllib.request.Request(
                    f"{self.base_url}/chat/completions",
                    data=json.dumps(payload_dict).encode(),
                    headers={"Content-Type": "application/json",
                             "Authorization": f"Bearer {self.api_key}"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.load(resp)
            out = data["choices"][0]["message"]["content"].strip()
        except Exception:
            return text  # any failure -> template text, demo never breaks
        out = _clean(out)
        return out if _valid(out, text) else text


def get_phrasing_provider():
    """Gemini if GEMINI_API_KEY set, else generic LLM, else templates."""
    timeout = float(os.environ.get("MAISHAGO_LLM_TIMEOUT", "4"))
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        return GeminiPhrasing(
            api_key=gemini_key,
            model=os.environ.get("GEMINI_MODEL", "gemini-2.5-flash").strip()
            or "gemini-2.5-flash", timeout=timeout)
    key = os.environ.get("MAISHAGO_LLM_API_KEY", "").strip()
    if key:
        return LLMPhrasing(
            api_key=key,
            model=os.environ.get("MAISHAGO_LLM_MODEL", "gpt-4o-mini"),
            base_url=os.environ.get("MAISHAGO_LLM_BASE_URL",
                                    "https://api.openai.com/v1"),
            timeout=timeout)
    return RuleBasedPhrasing()
