"""Fake-alert checker: parse a bank alert and match it against an order.

Input is alert *text* (pasted by the buyer, or extracted from a screenshot
by the OCR layer in :mod:`maishago.ocr`).  This is a first line of defence:
it catches wrong amounts, wrong senders, stale/reused alerts and duplicate
references.  It cannot prove a screenshot is genuine -- the production
upgrade is matching against a bank/provider credit notification (e.g. a
virtual account per order), as noted in PLAN.md.
"""
from __future__ import annotations

import json
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo

    LAGOS_TZ = ZoneInfo("Africa/Lagos")
except Exception:  # no tzdata on the host; Lagos is UTC+1, no DST
    LAGOS_TZ = timezone(timedelta(hours=1), "WAT")


def lagos_now() -> datetime:
    """Current Nigeria (Africa/Lagos) wall-clock time, naive.

    Bank alert timestamps are Nigerian local time with no offset, so
    they must be compared against Lagos time, not the server clock
    (Render runs UTC, an hour behind, which made fresh alerts look
    dated in the future).
    """
    return datetime.now(LAGOS_TZ).replace(tzinfo=None)

KNOWN_BANKS = (
    "GTBank", "Guaranty Trust", "Access Bank", "FirstBank", "First Bank",
    "UBA", "United Bank for Africa", "Zenith Bank", "OPay", "PalmPay",
    "Kuda", "Moniepoint", "Fidelity Bank", "Stanbic IBTC", "Wema Bank",
    "Polaris Bank", "Sterling Bank", "Union Bank", "Ecobank", "FCMB",
    "Keystone Bank", "Heritage Bank", "Providus Bank", "Jaiz Bank",
    "Globus Bank", "Titan Trust", "PremiumTrust", "VFD", "FairMoney",
    "Carbon", "Renmoney", "ALAT", "Sparkle", "Momo", "MTN MoMo",
)


@dataclass
class Alert:
    amount: int | None = None          # naira, whole
    sender: str | None = None
    bank: str | None = None
    timestamp: datetime | None = None
    reference: str | None = None
    raw: str = ""


@dataclass
class Verdict:
    status: str                        # "VERIFIED" or "FLAGGED"
    reasons: list[str] = field(default_factory=list)
    alert: Alert | None = None
    excess_amount: int = 0   # overpayment above agreed price, refund buyer

    @property
    def verified(self) -> bool:
        return self.status == "VERIFIED"

    @property
    def overpaid(self) -> bool:
        return self.verified and self.excess_amount > 0


_AMOUNT_PATTERNS = (
    re.compile(r"(?:\u20a6|NGN)\s*([\d,]+(?:\.\d{1,2})?)", re.I),
    re.compile(r"(?:amt|amount)[:\s]*(?:\u20a6|NGN|N)?\s*([\d,]+(?:\.\d{1,2})?)", re.I),
    re.compile(r"\bN\s?([\d,]{4,}(?:\.\d{1,2})?)\b"),
)
_SENDER_PATTERNS = (
    re.compile(r"(?:sender|from|name)[:\s]+([A-Za-z][A-Za-z .'\-]{2,60}?)(?:\s+via\b|\s+on\b|\s+bank\b|[.,\n]|$)", re.I),
    re.compile(r"received from\s+([A-Za-z][A-Za-z .'\-]{2,60}?)(?:\s+via\b|\s+on\b|[.,\n]|$)", re.I),
)
_REFERENCE_PATTERNS = (
    re.compile(r"(?:ref(?:erence)?|session id|transaction id|trans\.? id)[:#\s]*([A-Za-z0-9][A-Za-z0-9\-]{3,40})", re.I),
    re.compile(r"\b(FT[A-Za-z0-9]{8,})\b"),
)
_DATE_FORMATS = (
    "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M", "%d/%m/%y %H:%M",
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d-%m-%Y %H:%M",
    "%d %b %Y %H:%M", "%d %B %Y %H:%M", "%b %d, %Y %H:%M",
    "%d/%m/%Y %I:%M %p", "%Y-%m-%d %I:%M %p", "%d %b %Y %I:%M %p",
    "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %b %Y",
)
_DATE_CANDIDATE = re.compile(
    r"(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?"
    r"|\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?"
    r"|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?"
    r"|[A-Za-z]{3,9}\s+\d{1,2},\s+\d{4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?)?)"
)


def parse_alert(text: str) -> Alert:
    """Extract amount / sender / bank / date-time / reference from text."""
    alert = Alert(raw=text)
    for pat in _AMOUNT_PATTERNS:
        m = pat.search(text)
        if m:
            try:
                alert.amount = int(float(m.group(1).replace(",", "")))
                break
            except ValueError:
                pass
    for pat in _SENDER_PATTERNS:
        m = pat.search(text)
        if m:
            sender = re.sub(r"\s+", " ", m.group(1)).strip(" .-")
            # Trim trailing words that are not part of a name.
            sender = re.split(r"\b(?:via|on|at|bank|acct|account)\b", sender, flags=re.I)[0].strip()
            if len(sender) >= 3:
                alert.sender = sender
                break
    low = text.lower()
    for bank in KNOWN_BANKS:
        if bank.lower() in low:
            alert.bank = bank
            break
    if alert.bank is None:
        m = re.search(r"bank[:\s]+([A-Za-z][A-Za-z ]{2,30}?)(?:[.,\n]|$)", text, re.I)
        if m:
            alert.bank = m.group(1).strip()
    for pat in _REFERENCE_PATTERNS:
        m = pat.search(text)
        if m:
            alert.reference = m.group(1).strip()
            break
    for cand in _DATE_CANDIDATE.findall(text):
        cand = cand.strip().replace("T", " ")
        parsed = None
        for fmt in _DATE_FORMATS:
            try:
                parsed = datetime.strptime(cand, fmt)
                break
            except ValueError:
                continue
        if parsed is not None:
            alert.timestamp = parsed
            break
    return alert


def _name_tokens(name: str) -> set[str]:
    return {t for t in re.sub(r"[^A-Za-z ]", " ", name).upper().split() if len(t) > 1}


def sender_matches(expected: str, actual: str) -> bool:
    """Token-set match, so 'OKAFOR CHINEDU' matches 'Chinedu Okafor'."""
    exp, act = _name_tokens(expected), _name_tokens(actual)
    if not exp or not act:
        return False
    return exp <= act or act <= exp or len(exp & act) >= max(1, len(exp) - 1)


class AlertChecker:
    """Matches alerts against orders; remembers verified references.

    Seen references can be kept in memory, persisted to a JSON file
    (``path=``), or backed by SQLite via the ``seen`` set plus an
    ``on_verified`` callback (used by the web app's store).  A reference is
    recorded only once an alert VERIFIES, so a buyer who first sends a
    wrong/edited alert can still resend the genuine one.
    """

    def __init__(self, path: str | None = None, seen: set[str] | None = None,
                 on_verified=None, max_age: timedelta = timedelta(hours=24)):
        self.path = path
        self.on_verified = on_verified
        self.max_age = max_age
        self._lock = threading.Lock()
        self.seen: set[str] = set(seen or ())
        if path and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as fh:
                    self.seen |= set(json.load(fh))
            except (ValueError, OSError):
                pass

    def _record(self, reference: str) -> None:
        with self._lock:
            self.seen.add(reference)
            if self.path:
                tmp = f"{self.path}.tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(sorted(self.seen), fh)
                os.replace(tmp, self.path)
        if self.on_verified:
            self.on_verified(reference)

    def check(self, alert_or_text, expected_amount: int,
              expected_sender: str | None = None,
              now: datetime | None = None) -> Verdict:
        alert = (parse_alert(alert_or_text)
                 if isinstance(alert_or_text, str) else alert_or_text)
        if now is None:
            now = lagos_now()
        elif now.tzinfo is not None:
            now = now.astimezone(LAGOS_TZ).replace(tzinfo=None)
        reasons: list[str] = []

        excess = (alert.amount - expected_amount
                  if alert.amount is not None
                  and alert.amount > expected_amount else 0)
        if alert.amount is None:
            reasons.append("no amount found in the alert")
        elif alert.amount < expected_amount:
            reasons.append(
                f"amount is \u20a6{alert.amount:,} but the agreed price is "
                f"\u20a6{expected_amount:,} (underpaid)")

        if expected_sender:
            if not alert.sender:
                reasons.append("no sender name found in the alert")
            elif not sender_matches(expected_sender, alert.sender):
                reasons.append(
                    f"sender '{alert.sender}' does not match the expected "
                    f"buyer '{expected_sender}'")

        if not alert.reference:
            reasons.append("no transaction reference found in the alert")
        elif alert.reference in self.seen:
            reasons.append(
                f"reference {alert.reference} has already been used for "
                "another payment")

        if alert.timestamp is None:
            reasons.append("no date/time found in the alert")
        elif alert.timestamp < now - self.max_age:
            reasons.append(
                f"alert is stale (dated {alert.timestamp:%d %b %Y %H:%M})")
        elif alert.timestamp > now + timedelta(minutes=10):
            reasons.append(
                f"alert is dated in the future ({alert.timestamp:%d %b %Y %H:%M})")

        if reasons:
            return Verdict("FLAGGED", reasons, alert, excess_amount=excess)
        self._record(alert.reference)
        return Verdict("VERIFIED", [], alert, excess_amount=excess)
