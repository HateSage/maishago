"""MaiShago negotiation engine -- pure Python, no external dependencies.

All price decisions live here, in code: the floor price is a hard bound.
Any buyer offer at or above the floor is accepted immediately at that
offer and proceeds to payment; below-floor offers get shrinking counters
that never go below the floor, and after ``max_rounds`` the seller makes
a final offer.  Language templates / an optional LLM only phrase the
result.
"""
from __future__ import annotations

import re
import secrets
from dataclasses import dataclass, field
from enum import Enum

from .alerts import Alert, AlertChecker, Verdict
from .language import DEFAULT_LANGUAGE, Templates, detect_language_signal, money
from .llm import RuleBasedPhrasing
from .payments import (MockVirtualAccountProvider, PaymentProviderError,
                       PaymentResult, VirtualAccount, get_payment_provider)


class State(str, Enum):
    GREETING = "greeting"
    QUOTE = "quote"
    HAGGLING = "haggling"
    AGREED = "agreed"
    AWAITING_PAYMENT = "awaiting_payment"
    VERIFIED = "verified"
    FLAGGED = "flagged"
    DONE = "done"
    WALKED_AWAY = "walked_away"


@dataclass
class Product:
    name: str
    asking_price: int
    floor_price: int
    stock: int = 1
    aliases: tuple[str, ...] = ()

    def __post_init__(self):
        if self.floor_price <= 0 or self.asking_price < self.floor_price:
            raise ValueError("need 0 < floor_price <= asking_price")
        if self.stock < 0:
            raise ValueError("stock cannot be negative")
        if not self.aliases:
            self.aliases = (self.name.lower(),)


def default_catalogue() -> list[Product]:
    return [
        Product("sneakers", 45000, 38000, stock=5,
                aliases=("sneakers", "sneaker", "shoe", "shoes", "trainers")),
        Product("ankara fabric (6 yards)", 18000, 14000, stock=12,
                aliases=("ankara", "fabric", "wrapper")),
        Product("wireless earbuds", 25000, 19000, stock=8,
                aliases=("earbuds", "earbud", "airpods", "earpiece")),
        Product("phone case", 6000, 4000, stock=30,
                aliases=("phone case", "case", "pouch")),
    ]


# --------------------------------------------------------------------------
# Buyer offer parsing: "30k", "₦30,000", "30000", "thirty thousand", ...
# --------------------------------------------------------------------------
_WORD_VALUES = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}


def _word_number(text: str) -> int | None:
    """Parse 'thirty five thousand' / 'forty k' style amounts."""
    tokens = re.findall(r"[a-z]+", text.lower())
    total, current, seen = 0, 0, False
    for tok in tokens:
        if tok in _WORD_VALUES:
            current += _WORD_VALUES[tok]
            seen = True
        elif tok == "hundred" and seen:
            current *= 100
        elif tok in ("thousand", "k") and seen:
            total += current * 1000
            current = 0
        elif tok == "million" and seen:
            total += current * 1_000_000
            current = 0
    value = total + current
    return value if seen and value >= 1000 else None


def parse_offer(text: str, context_price: int | None = None) -> int | None:
    """Extract a naira offer from a buyer message, or None.

    Handles 30k / 30.5k / ₦30,000 / NGN30000 / 30000 / thirty thousand.
    A bare small number in a haggling context ("35" while the price is
    ₦45,000) is read as thousands.  Small numbers with no price context
    (e.g. a shoe size) are ignored.
    """
    low = text.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*k\b", low)
    if m:
        return int(float(m.group(1)) * 1000)
    m = re.search(r"(?:\u20a6|ngn)\s*([\d,]+)", low)
    if m:
        return int(m.group(1).replace(",", ""))
    m = re.search(r"\b([\d,]{4,})\b", low)
    if m:
        return int(m.group(1).replace(",", ""))
    word = _word_number(low)
    if word is not None:
        return word
    m = re.search(r"\b(\d{1,3})\b", low)
    if m and context_price:
        as_thousands = int(m.group(1)) * 1000
        if 0.2 * context_price <= as_thousands <= 1.2 * context_price:
            return as_thousands
    return None


def parse_quantity(text: str, product: Product | None = None) -> int | None:
    """Quantity requested, e.g. '10 Ankara fabrics', 'two sneakers',
    'I need 5', 'make it 3 pieces'.  Prices ('30k', '30000') and sizes
    are not quantities."""
    low = text.lower()
    aliases = product.aliases if product else ()
    # number / number-word directly before the product (allowing adjectives)
    for alias in aliases:
        m = re.search(r"\b(\d{1,3})\s+(?:[a-z]+\s+){0,2}" + re.escape(alias), low)
        if m and int(m.group(1)) >= 1:
            return int(m.group(1))
        m = re.search(r"\b(" + "|".join(_WORD_VALUES) + r")\s+(?:[a-z]+\s+){0,2}" + re.escape(alias), low)
        if m:
            return _WORD_VALUES[m.group(1)]
    m = re.search(r"\b(\d{1,3})\s*(?:x|pieces?|pcs|units?|items?)\b", low)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:need|want|buy|take|make it|quantity(?: of)?)\s+(\d{1,3})\b(?!\s*k\b)", low)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:need|want|buy|take)\s+(" + "|".join(_WORD_VALUES) + r")\b", low)
    if m:
        return _WORD_VALUES[m.group(1)]
    return None


_ACCEPT_RE = re.compile(
    r"\b(deal|agreed|agree|accept|accepted|oya|send account|account number|"
    r"i go pay|i will pay|i'll pay|make i pay|na so|sharp|okay|ok|fine|"
    r"correct|zan biya|na yarda|mo gba|o dara)\b", re.I)
_WALK_AWAY_RE = re.compile(
    r"(forget it|leave am|i no buy|no buy again|too expensive|bye|"
    r"i don comot|make i waka|not interested|bar shi|ma binu.*lo)\b", re.I)
_LAST_PRICE_RE = re.compile(
    r"\b(last price|final price|best price|lowest price|how much last|"
    r"wetin be (?:the )?last|reduce(?: am| it| the price)?|discount|"
    r"farashin karshe|onu ikpeazu|iye keyin)\b", re.I)
_GREETING_RE = re.compile(
    r"\b(hi|hello|hey|good morning|good afternoon|good evening|sannu|"
    r"bawo|kaabo|how far|wetin dey)\b", re.I)


@dataclass
class Reply:
    text: str
    state: State
    price: int | None = None            # seller's current price, if any
    agreed_price: int | None = None
    verdict: Verdict | None = None
    seller_notification: str | None = None
    virtual_account: dict | None = None
    payment_result: PaymentResult | None = None


# Concession schedule: fraction of the remaining gap conceded per round.
# Shrinking steps signal the seller is approaching their limit.
_CONCESSIONS = (0.20, 0.15, 0.10, 0.05, 0.0)
# "Last price?" with no offer: concede a shrinking fraction of the
# remaining gap to the floor each time it is asked.
_LAST_PRICE_CONCESSIONS = (0.30, 0.22, 0.16, 0.10, 0.06, 0.0)


def _round500(value: float) -> int:
    return int(round(value / 500.0)) * 500


@dataclass
class Session:
    """One buyer conversation.  Serializable for SQLite persistence."""

    buyer_id: str = "demo-buyer"
    catalogue: list[Product] = field(default_factory=default_catalogue)
    alert_checker: AlertChecker = field(default_factory=AlertChecker)
    templates: Templates = field(default_factory=Templates)
    phrasing: object = field(default_factory=RuleBasedPhrasing)
    max_rounds: int = 5
    seller_bank: str = "Demo Bank"
    seller_account_name: str = "MaiShago Demo Seller"
    seller_account_number: str = "0123456789"   # demo placeholder only
    expected_sender: str | None = None
    # auto: Paystack when PAYSTACK_SECRET_KEY is set, else mock (offline)
    payment_provider: object = field(default_factory=get_payment_provider)

    state: State = State.GREETING
    product: Product | None = None
    quantity: int = 1
    current_offer: int | None = None     # seller's current price
    last_buyer_offer: int | None = None  # buyer's latest offer (monitor)
    rounds: int = 0
    final_offer_made: bool = False
    agreed_price: int | None = None
    reference: str | None = None
    virtual_account: VirtualAccount | None = None
    language: str = DEFAULT_LANGUAGE
    history: list[dict] = field(default_factory=list)
    state_history: list[str] = field(default_factory=lambda: [State.GREETING.value])
    seller_notifications: list[str] = field(default_factory=list)

    # -- helpers -----------------------------------------------------------
    def _set_state(self, state: State) -> None:
        self.state = state
        if not self.state_history or self.state_history[-1] != state.value:
            self.state_history.append(state.value)

    def _say(self, text: str, **kw) -> Reply:
        context = {
            "state": self.state.value,
            "product": self.product_label or None,
            "quantity": self.quantity,
            "current_price": self.current_offer,
            "agreed_price": self.agreed_price,
            "recent": self.history[-6:],
        }
        try:
            text = self.phrasing.phrase(text, self.language, context)
        except TypeError:
            text = self.phrasing.phrase(text, self.language)
        self.history.append({"role": "maishago", "text": text})
        kw.setdefault("virtual_account",
                      self.virtual_account.to_dict()
                      if self.virtual_account else None)
        return Reply(text=text, state=self.state,
                     price=self.current_offer,
                     agreed_price=self.agreed_price, **kw)

    def catalogue_lines(self) -> str:
        return "\n".join(
            f"- {p.name}: {money(p.asking_price)}"
            + (f" ({p.stock} in stock)" if p.stock > 0
               else " (out of stock)")
            for p in self.catalogue)

    def _find_product(self, text: str) -> Product | None:
        # Longest alias wins, so a seller product like "phone case cover"
        # is not shadowed by a shorter built in alias like "case".
        low = text.lower()
        best, best_len = None, 0
        for product in self.catalogue:
            for alias in product.aliases:
                if alias and alias in low and len(alias) > best_len:
                    best, best_len = product, len(alias)
        return best

    @property
    def product_label(self) -> str:
        if self.product is None:
            return ""
        return (f"{self.quantity} x {self.product.name}"
                if self.quantity > 1 else self.product.name)

    @property
    def floor_total(self) -> int:
        return self.product.floor_price * self.quantity if self.product else 0

    @property
    def asking_total(self) -> int:
        return self.product.asking_price * self.quantity if self.product else 0

    # -- main entry --------------------------------------------------------
    def handle(self, text: str) -> Reply:
        text = (text or "").strip()
        self.history.append({"role": "buyer", "text": text})
        # English by default; switch only when the buyer writes in
        # another language (neutral offers like "30k" keep the current
        # language, explicit English switches back).
        detected = detect_language_signal(text)
        if detected is not None:
            self.language = detected
        lang = self.language

        if self.state in (State.AWAITING_PAYMENT, State.FLAGGED):
            return self._handle_post_deal(text)
        if self.state == State.DONE:
            product = self._find_product(text)
            if product is None:
                return self._say(self.templates.done(lang))
            self._reset_for_new_product()
            qty = parse_quantity(text, product) or 1
            return self._quote(
                product, qty,
                offer=parse_offer(text, product.asking_price * qty),
                    last_price=bool(_LAST_PRICE_RE.search(text)))
        if (_WALK_AWAY_RE.search(text) and self.product is not None
                and parse_offer(text, self.current_offer) is None):
            self._set_state(State.WALKED_AWAY)
            return self._say(self.templates.walk_away(
                lang, self.product_label, self.current_offer))
        if self.state in (State.GREETING, State.WALKED_AWAY):
            product = self._find_product(text)
            if product is not None:
                qty = parse_quantity(text, product) or 1
                return self._quote(
                    product, qty,
                    offer=parse_offer(text, product.asking_price * qty),
                    last_price=bool(_LAST_PRICE_RE.search(text)))
            if _GREETING_RE.search(text) or self.state == State.GREETING:
                self._set_state(State.GREETING)
                return self._say(self.templates.greeting(
                    lang, self.catalogue_lines()))
            return self._say(self.templates.unknown_product(
                lang, self.catalogue_lines()))

        # QUOTE / HAGGLING
        product = self._find_product(text)
        if product is not None and product is not self.product:
            qty = parse_quantity(text, product) or 1
            return self._quote(
                product, qty,
                offer=parse_offer(text, product.asking_price * qty),
                    last_price=bool(_LAST_PRICE_RE.search(text)))
        qty = parse_quantity(text, self.product)
        if qty is not None and qty != self.quantity:
            # Quantity change: requote total, then judge any offer in the
            # same message against the new quantity's floor.
            return self._quote(
                self.product, qty,
                offer=parse_offer(
                    text, self.product.asking_price * qty),
                    last_price=bool(_LAST_PRICE_RE.search(text)))
        offer = parse_offer(text, context_price=self.current_offer)
        if offer is None:
            if _LAST_PRICE_RE.search(text):
                return self._last_price()
            if _ACCEPT_RE.search(text):
                return self._agree(self.current_offer)
            return self._say(self.templates.prompt_offer(
                lang, self.product_label, self.current_offer))
        return self._handle_offer(offer)

    def _reset_for_new_product(self) -> None:
        self.product = None
        self.quantity = 1
        self.current_offer = None
        self.last_buyer_offer = None
        self.rounds = 0
        self.final_offer_made = False
        self.agreed_price = None
        self.reference = None
        self.virtual_account = None

    def _quote(self, product: Product, quantity: int = 1,
               offer: int | None = None,
               last_price: bool = False) -> Reply:
        if product.stock <= 0:
            self._reset_for_new_product()
            self._set_state(State.GREETING)
            return self._say(self.templates.out_of_stock(
                self.language, product.name, self.catalogue_lines()))
        self._reset_for_new_product()
        self.product = product
        wanted = max(1, int(quantity))
        self.quantity = min(wanted, product.stock)
        self.current_offer = self.asking_total
        self._set_state(State.QUOTE)
        if offer is not None:
            # Product and offer in one message ("sneakers, I fit pay
            # 38k"): judge the offer straight away instead of quoting
            # past it.
            return self._handle_offer(offer)
        if last_price:
            return self._last_price()
        text = self.templates.quote(
            self.language, product.name, self.current_offer,
            quantity=self.quantity, unit_price=product.asking_price)
        if wanted > product.stock:
            text += self.templates.only_left(self.language, product.stock)
        return self._say(text)

    def _last_price(self) -> Reply:
        """Buyer asks "last price?" with no offer: concede, do not
        repeat the asking price. Each repeat concedes a shrinking
        fraction of the gap to the floor, and the counter stays above
        the floor so the floor itself is never revealed or breached."""
        floor = self.floor_total
        minimum = floor + 500 * self.quantity
        self._set_state(State.HAGGLING)
        if self.current_offer <= minimum:
            self.final_offer_made = True
            return self._say(self.templates.last_price(
                self.language, self.current_offer, final=True))
        self.rounds += 1
        fraction = _LAST_PRICE_CONCESSIONS[
            min(self.rounds - 1, len(_LAST_PRICE_CONCESSIONS) - 1)]
        drop = max(500, _round500((self.current_offer - floor) * fraction))
        counter = max(minimum, self.current_offer - drop)
        if counter >= self.current_offer:
            counter = self.current_offer - 500
        self.current_offer = counter
        is_final = self.rounds >= self.max_rounds or counter <= minimum
        if is_final:
            self.final_offer_made = True
        return self._say(self.templates.last_price(
            self.language, counter, final=is_final))

    def _handle_offer(self, offer: int) -> Reply:
        self.last_buyer_offer = offer
        product = self.product
        floor = self.floor_total  # floor scales with quantity
        # Buyer meets (or beats) the seller's price: agree at seller price.
        if offer >= self.current_offer:
            return self._agree(self.current_offer)
        # Any offer at or above the floor is within scope: accept it
        # immediately at the buyer's price and proceed to payment.
        # Never counter above an offer the seller would accept.
        if offer >= floor:
            return self._agree(offer)

        self.rounds += 1
        self._set_state(State.HAGGLING)
        gap = self.current_offer - offer
        fraction = _CONCESSIONS[min(self.rounds - 1, len(_CONCESSIONS) - 1)]
        counter = self.current_offer - _round500(gap * fraction)
        if counter >= self.current_offer and self.current_offer > floor:
            counter = self.current_offer - 500 * self.quantity
        counter = max(counter, floor)          # <-- floor enforced in code
        if counter <= offer:                    # gap fully closed above floor
            return self._agree(max(offer, floor))
        self.current_offer = counter
        is_final = self.rounds >= self.max_rounds
        if is_final:
            self.final_offer_made = True
        return self._say(self.templates.counter(
            self.language, counter, final=is_final))

    def _agree(self, price: int) -> Reply:
        assert self.product is not None
        price = max(price, self.floor_total)   # belt and braces
        self.agreed_price = price
        self.current_offer = price
        self.reference = "MS-" + secrets.token_hex(3).upper()
        # One-time virtual account for this order + exact amount.  In
        # production a provider issues this; here it is mocked locally.
        self.virtual_account = self.payment_provider.create_virtual_account(
            amount=price, reference=self.reference,
            account_name=self.seller_account_name,
            buyer_name=self.expected_sender,
            buyer_phone=self.buyer_id if self.buyer_id.replace('+','').isdigit() else None)
        self._set_state(State.AGREED)
        self._set_state(State.AWAITING_PAYMENT)
        return self._say(self.templates.agreed(
            self.language, self.product_label, price,
            self.virtual_account.bank_name,
            self.virtual_account.account_name,
            self.virtual_account.account_number,
            self.reference))

    _ALERT_RE = re.compile(
        r"(credit alert|debit alert|\balert\b|received from|ref\s*:|"
        r"transfer (?:successful|received)|bank transfer|via \w*bank|"
        r"account credited|payment successful)", re.I)
    _CANCEL_RE = re.compile(
        r"\b(cancel|renegotiate|change (?:the )?price|reduce am|"
        r"too much|last price)\b", re.I)

    def _reopen_haggle(self) -> None:
        """Cancel the unpaid deal/VA and return to haggling."""
        if self.virtual_account is not None:
            self.virtual_account.status = "cancelled"
        self.current_offer = self.agreed_price or self.current_offer
        self.agreed_price = None
        self.reference = None
        self.virtual_account = None
        self.final_offer_made = False
        self._set_state(State.HAGGLING)

    def _handle_post_deal(self, text: str) -> Reply:
        # Only alert-looking messages are checked as alerts.  A plain new
        # offer before payment reopens the haggle (old VA cancelled);
        # anything else gets a clear pay-exact-or-cancel reply.
        if self._ALERT_RE.search(text):
            return self._handle_alert(text)
        offer = parse_offer(text, context_price=self.agreed_price)
        if offer is not None and offer != self.agreed_price:
            self._reopen_haggle()
            return self._handle_offer(offer)
        if _LAST_PRICE_RE.search(text):
            if (self.agreed_price or 0) <= self.floor_total + 500 * self.quantity:
                return self._say(self.templates.deal_pending(
                    self.language, self.agreed_price))
            self._reopen_haggle()
            return self._last_price()
        if self._CANCEL_RE.search(text):
            agreed = self.agreed_price
            self._reopen_haggle()
            return self._say(self.templates.prompt_offer(
                self.language, self.product_label, agreed))
        return self._say(self.templates.deal_pending(
            self.language, self.agreed_price))

    def _handle_alert(self, text: str) -> Reply:
        verdict = self.alert_checker.check(
            text, expected_amount=self.agreed_price,
            expected_sender=self.expected_sender)
        if not verdict.verified:
            self._set_state(State.FLAGGED)
            return self._say(
                self.templates.flagged(self.language, verdict.reasons),
                verdict=verdict)
        self._set_state(State.VERIFIED)
        sender = verdict.alert.sender or self.expected_sender or ""
        paid = verdict.alert.amount or self.agreed_price
        notification = (
            f"\u2705 MaiShago: {money(paid)} confirmed from "
            f"{sender or 'buyer'} for {self.product_label} "
            f"(agreed {money(self.agreed_price)}, ref {self.reference}, "
            f"alert ref {verdict.alert.reference}). Release goods."
            + (f" Refund excess {money(verdict.excess_amount)} to buyer."
               if verdict.excess_amount > 0 else ""))
        self.seller_notifications.append(notification)
        reply = self._say(
            self.templates.verified(self.language, paid, sender,
                                    excess=verdict.excess_amount),
            verdict=verdict, seller_notification=notification)
        self._set_state(State.DONE)
        reply.state = self.state
        return reply

    # -- virtual-account payment (mock provider webhook) -------------------
    def handle_payment_webhook(self, payload: dict) -> Reply:
        """Provider webhook: exact or over payment verifies (excess is
        flagged for refund), underpayment or mismatch flags."""
        if self.virtual_account is None or self.agreed_price is None:
            result = PaymentResult(
                "FLAGGED", ["no agreed order / virtual account for "
                            "this payment"])
            return self._say(
                self.templates.payment_flagged(self.language,
                                               result.reasons),
                payment_result=result,
                verdict=Verdict("FLAGGED", result.reasons, Alert()))
        was_done = self.state == State.DONE
        result = self.payment_provider.handle_webhook(payload)
        # Mirror into a Verdict so seller log / orders keep working.
        verdict = Verdict(result.status, result.reasons, Alert(
            amount=result.amount, sender=result.sender,
            reference=result.transaction_reference),
            excess_amount=result.excess_amount)
        if not result.verified:
            if not was_done:
                self._set_state(State.FLAGGED)
            return self._say(
                self.templates.payment_flagged(self.language,
                                               result.reasons),
                payment_result=result, verdict=verdict)
        if was_done:
            # Idempotent provider retry: already released, don't re-notify.
            return self._say(self.templates.done(self.language),
                             payment_result=result, verdict=verdict)
        self._set_state(State.VERIFIED)
        sender = result.sender or self.expected_sender or "buyer"
        paid = result.amount or self.agreed_price
        notification = (
            f"\u2705 MaiShago: {money(paid)} confirmed via "
            f"virtual account {self.virtual_account.account_number} from "
            f"{sender} for {self.product_label} "
            f"(agreed {money(self.agreed_price)}, ref {self.reference}, "
            f"txn {result.transaction_reference}). Release goods."
            + (f" Refund excess {money(result.excess_amount)} to buyer."
               if result.excess_amount > 0 else ""))
        self.seller_notifications.append(notification)
        reply = self._say(
            self.templates.verified(self.language, paid, sender,
                                    excess=result.excess_amount),
            payment_result=result, verdict=verdict,
            seller_notification=notification)
        self._set_state(State.DONE)
        reply.state = self.state
        return reply

    def simulate_payment(self, amount: int | None = None,
                         sender: str | None = None) -> Reply:
        """Offline simulator: fabricate + deliver a provider webhook."""
        if self.virtual_account is None:
            return self.handle_payment_webhook({})
        if not isinstance(self.payment_provider, MockVirtualAccountProvider):
            result = PaymentResult(
                "FLAGGED", ["payment simulation is mock-only; with a real "
                            "provider the webhook confirms payment"])
            return self._say(
                self.templates.payment_flagged(self.language, result.reasons),
                payment_result=result,
                verdict=Verdict("FLAGGED", result.reasons, Alert()))
        payload = self.payment_provider.simulate_webhook(
            self.virtual_account,
            amount=self.agreed_price if amount is None else amount,
            sender=sender or self.expected_sender)
        return self.handle_payment_webhook(payload)

    # -- persistence -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "buyer_id": self.buyer_id,
            "state": self.state.value,
            "product_name": self.product.name if self.product else None,
            "quantity": self.quantity,
            "current_offer": self.current_offer,
            "last_buyer_offer": self.last_buyer_offer,
            "rounds": self.rounds,
            "final_offer_made": self.final_offer_made,
            "agreed_price": self.agreed_price,
            "reference": self.reference,
            "virtual_account": (self.virtual_account.to_dict()
                                if self.virtual_account else None),
            "expected_sender": self.expected_sender,
            "language": self.language,
            "history": self.history,
            "state_history": self.state_history,
            "seller_notifications": self.seller_notifications,
        }

    @classmethod
    def from_dict(cls, data: dict, catalogue: list[Product],
                  alert_checker: AlertChecker, phrasing=None,
                  payment_provider=None) -> "Session":
        session = cls(buyer_id=data["buyer_id"], catalogue=catalogue,
                      alert_checker=alert_checker,
                      phrasing=phrasing or RuleBasedPhrasing(),
                      payment_provider=payment_provider or get_payment_provider())
        session.state = State(data["state"])
        session.product = next(
            (p for p in catalogue if p.name == data.get("product_name")), None)
        session.quantity = int(data.get("quantity") or 1)
        session.current_offer = data.get("current_offer")
        session.last_buyer_offer = data.get("last_buyer_offer")
        session.rounds = data.get("rounds", 0)
        session.final_offer_made = data.get("final_offer_made", False)
        session.agreed_price = data.get("agreed_price")
        session.reference = data.get("reference")
        if data.get("virtual_account"):
            session.virtual_account = session.payment_provider.register(
                VirtualAccount.from_dict(data["virtual_account"]))
        session.expected_sender = data.get("expected_sender")
        session.language = data.get("language", DEFAULT_LANGUAGE)
        session.history = data.get("history", [])
        session.state_history = data.get("state_history", [session.state.value])
        session.seller_notifications = data.get("seller_notifications", [])
        return session
