"""Pluggable phrasing providers.

Default: rule-based templates (no API key needed, works offline).
Optional: set ``GEMINI_API_KEY`` (free tier, Google AI Studio) for
Gemini, or ``MAISHAGO_LLM_API_KEY``/``MAISHAGO_LLM_BASE_URL``/
``MAISHAGO_LLM_MODEL`` for any OpenAI-compatible provider, to *rephrase*
template text with conversation context.  Prices are decided in code before
phrasing, and any rephrasing that drops or alters a number is rejected in
favour of the original template text, so the LLM can never change a price,
account number or reference.

Failures fall back to the template so the demo never breaks, but they are
no longer silent: the reason (HTTP status and provider error message,
never the key) is logged and exposed via ``llm_status()`` for /health.
"""
from __future__ import annotations

import json
import logging
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from .language import numbers_in

logger = logging.getLogger(__name__)

# Fastest model with the most generous free tier quota. Root cause of
# the silent template fallback found 2026-12-19: Google returns HTTP
# 404 for gemini-2.5-flash and gemini-2.5-flash-lite on new API keys
# ("no longer available to new users, use models/gemini-3.5-flash-lite").
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

_SYSTEM = (
    "You are MaiShago, a friendly Nigerian shop assistant chatting on "
    "WhatsApp. Rephrase the given reply so it sounds like a real person "
    "texting, in {lang} only, never mix in another language or Pidgin "
    "words when the language is english. Reply in exactly ONE short "
    "sentence, at most 15 words, warm and natural. Never call the "
    "buyer my friend. Never ask what the buyer can pay or invite an "
    "offer, quote the price only and let "
    "the buyer offer on their own. Never give examples and never "
    "tell the buyer what to type. Keep EVERY number, price, account number, "
    "name and reference EXACTLY as given. Do not add offers, discounts, "
    "prices or new information. Never use an em dash or three hyphens, "
    "use commas and full stops instead. Do not mention AI. "
    "Output only the rephrased message."
)

# Module level so /health can report the last attempt even though a new
# provider object is created per session. Never holds any credential.
_STATUS: dict = {
    "provider": None,
    "model": None,
    "last_attempt_at": None,
    "last_success_at": None,
    "last_latency_ms": None,
    "last_error": None,
    "attempts": 0,
    "successes": 0,
}


def llm_status() -> dict:
    """Last phrasing attempt outcome, safe to expose (no key, no prompt)."""
    return dict(_STATUS)


def _record(provider: str, model: str, started: float,
            error: str | None = None) -> None:
    now = datetime.now(timezone.utc).isoformat()
    _STATUS.update(
        provider=provider, model=model, last_attempt_at=now,
        last_latency_ms=int((time.monotonic() - started) * 1000),
        attempts=_STATUS["attempts"] + 1)
    if error is None:
        _STATUS.update(last_success_at=now, last_error=None,
                       successes=_STATUS["successes"] + 1)
    else:
        _STATUS["last_error"] = error[:300]
        logger.warning("LLM phrasing fell back to template: %s", error)


def _describe_error(exc: Exception) -> str:
    """Provider error reason without credentials or request content."""
    if isinstance(exc, urllib.error.HTTPError):
        detail = ""
        try:
            body = json.loads(exc.read().decode(errors="replace"))
            err = body.get("error") or {}
            detail = ": ".join(str(x) for x in
                               (err.get("status"), err.get("message")) if x)
        except Exception:
            detail = ""
        return f"HTTP {exc.code} {detail}".strip()
    return f"{type(exc).__name__}: {exc}"


def _clean(out: str) -> str:
    """Strip dash separators the owner does not want in chat copy."""
    return out.replace("\u2014", ",").replace("---", ",").strip()


def _valid(out: str, original: str) -> bool:
    out = _clean(out)
    if not out or numbers_in(out) != numbers_in(original):
        return False
    if "my friend" in out.lower():
        return False
    if len(out) > len(original) * 2 + 240:
        return False
    # Plain replies must stay one short sentence with no examples.
    # Structured replies (account details, catalogue) keep the
    # template if the model tries to flatten them.
    if "\n" not in original:
        body = out.rstrip(".!?")
        if any(mark in body for mark in ".!?\n"):
            return False
        if len(out.split()) > 20 or "for example" in out.lower():
            return False
        # Never ask what the buyer can pay or invite an offer.
        low = out.lower()
        if any(ask in low for ask in (
                "what can you pay", "how much can you", "how much you fit",
                "wetin you fit", "make me an offer", "make an offer",
                "what works for you", "talk your price",
                "nawa za ka biya", "ego ole ka", "elo ni o le san")):
            return False
    return True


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
    model = None

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        return text


class GeminiPhrasing:
    """Gemini generateContent API (free tier via Google AI Studio)."""

    name = "gemini"

    def __init__(self, api_key: str, model: str = DEFAULT_GEMINI_MODEL,
                 timeout: float = 8.0, transport=None):
        self.api_key, self.model = api_key, model
        self.timeout, self.transport = timeout, transport

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        started = time.monotonic()
        try:
            url = ("https://generativelanguage.googleapis.com/v1beta/"
                   f"models/{self.model}:generateContent")
            headers = {"Content-Type": "application/json",
                       "x-goog-api-key": self.api_key}
            payload = {
                "systemInstruction": {"parts": [
                    {"text": _SYSTEM.format(lang=lang)}]},
                "contents": [{"parts": [{"text": _prompt(text, context)}]}],
                "generationConfig": {
                    "temperature": 0.7,
                    "maxOutputTokens": 1024,
                    # Phrasing needs no reasoning, and thinking tokens
                    # count against the output budget. Gemini 3 takes
                    # thinkingLevel, Gemini 2.5 takes thinkingBudget.
                    "thinkingConfig": (
                        {"thinkingLevel": "minimal"}
                        if self.model.startswith("gemini-3")
                        else {"thinkingBudget": 0}),
                },
            }
            if self.transport is not None:
                data = self.transport(url, headers, payload, self.timeout)
            else:
                req = urllib.request.Request(
                    url, data=json.dumps(payload).encode(), headers=headers)
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    data = json.load(r)
            candidates = data.get("candidates") or []
            if not candidates:
                feedback = (data.get("promptFeedback") or {}).get(
                    "blockReason")
                raise ValueError(
                    f"no candidates in Gemini response"
                    f"{f' (blocked: {feedback})' if feedback else ''}")
            parts = (candidates[0].get("content") or {}).get("parts") or []
            out = "".join(p.get("text", "") for p in parts).strip()
            if not out:
                raise ValueError(
                    "empty Gemini reply, finishReason="
                    f"{candidates[0].get('finishReason')}")
        except Exception as exc:
            _record(self.name, self.model, started, _describe_error(exc))
            return text  # error -> template, demo never breaks
        out = _clean(out)
        if not _valid(out, text):
            _record(self.name, self.model, started,
                    "rephrasing rejected: numbers changed or too long")
            return text
        _record(self.name, self.model, started)
        return out


class LLMPhrasing:
    """Rephrase via an OpenAI-compatible /chat/completions endpoint."""

    name = "llm"

    def __init__(self, api_key: str, model: str,
                 base_url: str = "https://api.openai.com/v1",
                 timeout: float = 8.0, transport=None):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    def phrase(self, text: str, lang: str, context: dict | None = None) -> str:
        started = time.monotonic()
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
        except Exception as exc:
            _record(self.name, self.model, started, _describe_error(exc))
            return text  # any failure -> template text, demo never breaks
        out = _clean(out)
        if not _valid(out, text):
            _record(self.name, self.model, started,
                    "rephrasing rejected: numbers changed or too long")
            return text
        _record(self.name, self.model, started)
        return out


def get_phrasing_provider():
    """Gemini if GEMINI_API_KEY set, else generic LLM, else templates."""
    timeout = float(os.environ.get("MAISHAGO_LLM_TIMEOUT", "8"))
    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if gemini_key:
        return GeminiPhrasing(
            api_key=gemini_key,
            model=os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL).strip()
            or DEFAULT_GEMINI_MODEL, timeout=timeout)
    key = os.environ.get("MAISHAGO_LLM_API_KEY", "").strip()
    if key:
        return LLMPhrasing(
            api_key=key,
            model=os.environ.get("MAISHAGO_LLM_MODEL", "gpt-4o-mini"),
            base_url=os.environ.get("MAISHAGO_LLM_BASE_URL",
                                    "https://api.openai.com/v1"),
            timeout=timeout)
    return RuleBasedPhrasing()
