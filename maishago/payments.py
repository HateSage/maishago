"""Virtual-account payment providers: mock (default) and Paystack.

Flow: when a price is agreed, the provider issues a dedicated virtual
account tied to that order and exact amount.  The buyer transfers to it
from any bank app; the *provider* then calls MaiShago's webhook.
Confirmation therefore comes from the provider, not from a screenshot or
pasted alert the buyer could fabricate.  Exact amount -> VERIFIED and the
seller is told to release goods.  Overpayment also VERIFIES, with the
excess flagged for refund to the buyer.  Underpayment or any other
mismatch -> FLAGGED, goods stay put.

Providers
---------
``MockVirtualAccountProvider``
    Local simulation, no network/credentials.  Default whenever no
    Paystack keys are configured, so the offline demo always works.

``PaystackVirtualAccountProvider``
    Production layer over Paystack Dedicated Virtual Accounts (DVA).
    Verified against Paystack docs (2026-12-18):
      * DVA is only for registered NG/GH businesses that completed
        Paystack's go-live process.
      * Multi-step assignment: POST /customer (email, first_name,
        last_name, phone) then POST /dedicated_account
        {"customer": "CUS_...", "preferred_bank": "..."}; the response
        carries bank.name, account_name and account_number.  Test mode
        uses preferred_bank "test-bank".
      * Inbound transfers arrive as `charge.success` webhooks; the
        authorization object has channel "dedicated_nuban",
        receiver_bank_account_number, sender_name.  `data.amount` is in
        kobo.
      * Webhook signatures: new `Paystack-Signature: t=...,v1=whk_...:hex`
        HMAC-SHA512 over "t.<raw body>" with the whsec_ signing secret
        (300s tolerance), and legacy `x-paystack-signature` HMAC-SHA512
        of the raw body with the secret key.
    Honest caveats (docs): a DVA is a *permanent account per customer*,
    not an ephemeral per-transaction account, and accounts are capped
    (1,000 by default, increasable on review).  MaiShago creates one
    customer per order so each deal gets its own account number; that
    consumes the cap per deal and needs the buyer's express consent to
    use their personal details.  Confirm preferred_bank values for your
    live account with Paystack's Fetch Providers endpoint before go-live
    (unverified here -- no live keys were used).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Protocol


@dataclass
class VirtualAccount:
    account_number: str
    bank_name: str
    account_name: str
    amount: int                 # exact naira amount this account expects
    reference: str              # MaiShago order reference (MS-XXXXXX)
    status: str = "pending"     # pending | paid
    transaction_reference: str | None = None
    attempts: int = 0           # webhook attempts seen (incl. flagged)
    provider: str = "mock"
    provider_customer_code: str | None = None
    provider_account_id: int | str | None = None
    paid_amount: int | None = None      # amount actually received, if paid
    excess_amount: int = 0              # overpayment owed back to buyer

    def to_dict(self) -> dict:
        return {
            "account_number": self.account_number,
            "bank_name": self.bank_name,
            "account_name": self.account_name,
            "amount": self.amount,
            "reference": self.reference,
            "status": self.status,
            "transaction_reference": self.transaction_reference,
            "attempts": self.attempts,
            "provider": self.provider,
            "provider_customer_code": self.provider_customer_code,
            "provider_account_id": self.provider_account_id,
            "paid_amount": self.paid_amount,
            "excess_amount": self.excess_amount,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "VirtualAccount":
        return cls(
            account_number=data["account_number"],
            bank_name=data["bank_name"],
            account_name=data["account_name"],
            amount=int(data["amount"]),
            reference=data["reference"],
            status=data.get("status", "pending"),
            transaction_reference=data.get("transaction_reference"),
            attempts=int(data.get("attempts", 0)),
            provider=data.get("provider", "mock"),
            provider_customer_code=data.get("provider_customer_code"),
            provider_account_id=data.get("provider_account_id"),
            paid_amount=data.get("paid_amount"),
            excess_amount=int(data.get("excess_amount") or 0),
        )


@dataclass
class PaymentResult:
    status: str                 # "VERIFIED" or "FLAGGED"
    reasons: list[str] = field(default_factory=list)
    account: VirtualAccount | None = None
    amount: int | None = None
    sender: str | None = None
    transaction_reference: str | None = None
    excess_amount: int = 0   # amount above agreed price, refund to buyer

    @property
    def verified(self) -> bool:
        return self.status == "VERIFIED"

    @property
    def overpaid(self) -> bool:
        return self.verified and self.excess_amount > 0


class PaymentProviderError(RuntimeError):
    """Provider misconfiguration or API failure (never silently mocked)."""


class VirtualAccountProvider(Protocol):
    name: str

    def create_virtual_account(self, amount: int, reference: str,
                               account_name: str, **buyer) -> VirtualAccount:
        ...

    def register(self, account: VirtualAccount) -> VirtualAccount:
        ...

    def handle_webhook(self, payload: dict) -> PaymentResult:
        ...


class _BaseProvider:
    """Shared webhook validation: amount, reference, no duplicates.

    Exact or over payment verifies (excess flagged for refund);
    underpayment flags and does not settle the account.
    """

    name = "base"

    def __init__(self):
        self.accounts: dict[str, VirtualAccount] = {}

    def register(self, account: VirtualAccount) -> VirtualAccount:
        """Re-attach a persisted account (e.g. after a server restart)."""
        self.accounts.setdefault(account.account_number, account)
        return self.accounts[account.account_number]

    def _validate(self, *, event, account_number, amount, sender,
                  txn_ref, order_ref=None) -> PaymentResult:
        reasons: list[str] = []
        if event and event not in ("charge.success", "payment.confirmed"):
            reasons.append(f"unexpected webhook event '{event}'")
        account = self.accounts.get(str(account_number or ""))
        if account is None:
            reasons.append(
                f"unknown virtual account '{account_number or '?'}'")
            return PaymentResult("FLAGGED", reasons, None, amount,
                                 sender, txn_ref)

        account.attempts += 1
        excess = (amount - account.amount
                  if amount is not None and amount > account.amount else 0)
        if order_ref and order_ref != account.reference:
            reasons.append(
                f"order reference {order_ref} does not match "
                f"{account.reference}")
        if amount is None:
            reasons.append("no amount in the payment webhook")
        elif amount < account.amount:
            reasons.append(
                f"amount is \u20a6{amount:,} but the agreed price is "
                f"\u20a6{account.amount:,} (underpaid, exact amount "
                "required)")

        if account.status == "paid":
            if txn_ref and txn_ref == account.transaction_reference \
                    and not reasons:
                # Provider retry of the same webhook: idempotent success.
                return PaymentResult("VERIFIED", [], account, amount,
                                     sender, txn_ref,
                                     excess_amount=account.excess_amount)
            reasons.append(
                "this virtual account has already been settled "
                f"(transaction {account.transaction_reference})")

        if reasons:
            # Underpaid / mismatched payments do NOT settle the account:
            # the buyer can still pay the full amount and verify.
            return PaymentResult("FLAGGED", reasons, account, amount,
                                 sender, txn_ref, excess_amount=excess)

        account.status = "paid"
        account.transaction_reference = txn_ref
        account.paid_amount = amount
        account.excess_amount = excess
        return PaymentResult("VERIFIED", [], account, amount, sender,
                             txn_ref, excess_amount=excess)


class MockVirtualAccountProvider(_BaseProvider):
    """Local stand-in for a payment provider's virtual-account API."""

    name = "mock"
    bank_name = "MockPay Virtual Bank (demo)"

    def create_virtual_account(self, amount: int, reference: str,
                               account_name: str, **buyer) -> VirtualAccount:
        if amount <= 0:
            raise ValueError("virtual account amount must be positive")
        while True:
            number = "90" + "".join(
                str(secrets.randbelow(10)) for _ in range(8))
            if number not in self.accounts:
                break
        account = VirtualAccount(
            account_number=number, bank_name=self.bank_name,
            account_name=account_name, amount=int(amount),
            reference=reference, provider="mock")
        self.accounts[number] = account
        return account

    def simulate_webhook(self, account: VirtualAccount, amount: int,
                         sender: str | None = None,
                         transaction_reference: str | None = None) -> dict:
        """Build the payload a real provider would POST after a transfer."""
        return {
            "event": "charge.success",
            "data": {
                "account_number": account.account_number,
                "amount": int(amount),
                "sender": sender or "Demo Buyer",
                "order_reference": account.reference,
                "transaction_reference": (
                    transaction_reference
                    or "MOCK-" + secrets.token_hex(4).upper()),
            },
        }

    def handle_webhook(self, payload: dict) -> PaymentResult:
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            data = payload if isinstance(payload, dict) else {}
        return self._validate(
            event=payload.get("event") if isinstance(payload, dict) else None,
            account_number=data.get("account_number"),
            amount=self._amount_naira(data),
            sender=data.get("sender") or data.get("customer_name"),
            txn_ref=(data.get("transaction_reference")
                     or data.get("reference")),
            order_ref=data.get("order_reference"))

    @staticmethod
    def _amount_naira(data: dict) -> int | None:
        if data.get("amount") is not None:
            try:
                return int(round(float(data["amount"])))
            except (TypeError, ValueError):
                return None
        if data.get("amount_kobo") is not None:
            try:
                return int(round(float(data["amount_kobo"]) / 100))
            except (TypeError, ValueError):
                return None
        return None


# ---------------------------------------------------------------------------
# Paystack
# ---------------------------------------------------------------------------
# Transport callable: (method, url, headers, json_body) -> parsed JSON dict.
HttpTransport = Callable[[str, str, dict, dict | None], dict]


def _urllib_transport(method: str, url: str, headers: dict,
                      body: dict | None) -> dict:
    req = urllib.request.Request(
        url, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise PaymentProviderError(
            f"Paystack API {method} {url} -> HTTP {exc.code}: {detail}"
        ) from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise PaymentProviderError(
            f"Paystack API {method} {url} unreachable: {exc}") from exc


class PaystackVirtualAccountProvider(_BaseProvider):
    """Paystack Dedicated Virtual Accounts, one customer per order.

    Env-gated: constructed only when PAYSTACK_SECRET_KEY is set (see
    ``get_payment_provider``).  Buyer details (name/email/phone) come from
    the session; an order-scoped email is generated only if
    PAYSTACK_CUSTOMER_EMAIL_DOMAIN is configured.
    """

    name = "paystack"

    def __init__(self, secret_key: str, preferred_bank: str | None = None,
                 base_url: str = "https://api.paystack.co",
                 customer_email_domain: str | None = None,
                 subaccount: str | None = None,
                 transport: HttpTransport | None = None):
        super().__init__()
        if not secret_key:
            raise PaymentProviderError("PAYSTACK_SECRET_KEY is not set")
        self._secret_key = secret_key
        self.preferred_bank = preferred_bank or (
            "test-bank" if secret_key.startswith("sk_test")
            else "titan-paystack")  # verify live slug via Fetch Providers
        self.base_url = base_url.rstrip("/")
        self.customer_email_domain = customer_email_domain
        self.subaccount = subaccount
        self._transport = transport or _urllib_transport

    @classmethod
    def from_env(cls, env: dict | None = None) -> "PaystackVirtualAccountProvider":
        env = os.environ if env is None else env
        return cls(
            secret_key=(env.get("PAYSTACK_SECRET_KEY") or "").strip(),
            preferred_bank=(env.get("PAYSTACK_PREFERRED_BANK") or "").strip() or None,
            base_url=(env.get("PAYSTACK_BASE_URL") or "https://api.paystack.co").strip(),
            customer_email_domain=(env.get("PAYSTACK_CUSTOMER_EMAIL_DOMAIN") or "").strip() or None,
            subaccount=(env.get("PAYSTACK_SUBACCOUNT") or "").strip() or None)

    def _post(self, path: str, body: dict) -> dict:
        resp = self._transport(
            "POST", self.base_url + path,
            {"Authorization": f"Bearer {self._secret_key}",
             "Content-Type": "application/json"}, body)
        if not isinstance(resp, dict) or resp.get("status") is not True:
            raise PaymentProviderError(
                f"Paystack {path} failed: "
                f"{(resp or {}).get('message', 'unexpected response')}")
        return resp.get("data") or {}

    def create_virtual_account(self, amount: int, reference: str,
                               account_name: str, **buyer) -> VirtualAccount:
        if amount <= 0:
            raise ValueError("virtual account amount must be positive")
        first = (buyer.get("first_name") or "").strip()
        last = (buyer.get("last_name") or "").strip()
        if not first and buyer.get("buyer_name"):
            parts = str(buyer["buyer_name"]).strip().split()
            first = parts[0] if parts else ""
            last = " ".join(parts[1:]) if len(parts) > 1 else ""
        email = (buyer.get("buyer_email") or "").strip()
        if not email and self.customer_email_domain:
            email = f"{reference.lower()}@{self.customer_email_domain}"
        phone = (buyer.get("buyer_phone") or "").strip()
        if not (email and first):
            raise PaymentProviderError(
                "Paystack DVA needs the buyer's name and email (with their "
                "consent), or set PAYSTACK_CUSTOMER_EMAIL_DOMAIN for "
                "order-scoped emails")
        customer = self._post("/customer", {
            "email": email, "first_name": first,
            "last_name": last or first, "phone": phone or None})
        customer_code = customer.get("customer_code")
        if not customer_code:
            raise PaymentProviderError(
                "Paystack /customer returned no customer_code")
        body = {"customer": customer_code,
                "preferred_bank": self.preferred_bank}
        if self.subaccount:
            body["subaccount"] = self.subaccount
        dva = self._post("/dedicated_account", body)
        number = str(dva.get("account_number") or "")
        if not number:
            # Single-step/async assignment completes via
            # dedicatedaccount.assign.success webhook; multi-step should
            # return the account synchronously per docs.
            raise PaymentProviderError(
                "Paystack DVA assignment pending (no account_number yet); "
                "wait for dedicatedaccount.assign.success webhook")
        account = VirtualAccount(
            account_number=number,
            bank_name=(dva.get("bank") or {}).get("name") or "Paystack",
            account_name=dva.get("account_name") or account_name,
            amount=int(amount), reference=reference, provider="paystack",
            provider_customer_code=customer_code,
            provider_account_id=dva.get("id"))
        self.accounts[number] = account
        return account

    def handle_webhook(self, payload: dict) -> PaymentResult:
        """Validate a Paystack charge.success (signature checked earlier).

        data.amount is kobo; receiver account is in
        data.authorization.receiver_bank_account_number.
        """
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            data = {}
        auth = data.get("authorization") or {}
        amount = None
        if data.get("amount") is not None:
            try:
                kobo = int(data["amount"])
                amount = kobo // 100 if kobo % 100 == 0 else -1
            except (TypeError, ValueError):
                amount = None
        status = str(data.get("status") or "success").lower()
        event = payload.get("event") if isinstance(payload, dict) else None
        if event == "charge.success" and status != "success":
            event = f"charge.{status}"
        return self._validate(
            event=event,
            account_number=(auth.get("receiver_bank_account_number")
                            or data.get("account_number")),
            amount=amount,
            sender=(auth.get("sender_name") or data.get("sender")),
            txn_ref=data.get("reference"),
            order_ref=(data.get("metadata") or {}).get("order_reference")
            if isinstance(data.get("metadata"), dict) else None)


def verify_paystack_signature(raw_body: bytes, headers, secret_key: str = "",
                              webhook_secret: str = "",
                              now: int | None = None) -> bool:
    """Verify Paystack webhook origin on the *raw* request body.

    Supports the current `Paystack-Signature: t=...,v1=whk_id:hex`
    (HMAC-SHA512 of "t.<body>" with the whsec_ signing secret, 300s
    tolerance) and legacy `x-paystack-signature` (HMAC-SHA512 of the body
    with the secret key).  Returns False if neither configured header
    verifies -- callers must reject the webhook.
    """
    def header(name):
        try:
            return headers.get(name) or headers.get(name.title())
        except AttributeError:
            return None

    signed = header("paystack-signature")
    if signed and webhook_secret:
        parts = dict(p.split("=", 1) for p in signed.split(",")
                     if "=" in p)
        # v1 may repeat; dict keeps the last, so collect separately too.
        v1s = [p.split("=", 1)[1] for p in signed.split(",")
               if p.startswith("v1=")]
        try:
            ts = int(parts.get("t", ""))
        except ValueError:
            return False
        if abs((now if now is not None else int(time.time())) - ts) > 300:
            return False
        expected = hmac.new(webhook_secret.encode(),
                            f"{ts}.".encode() + raw_body,
                            hashlib.sha512).hexdigest()
        return any(":" in v and hmac.compare_digest(
            expected, v.split(":", 1)[1]) for v in v1s)

    legacy = header("x-paystack-signature")
    if legacy and secret_key:
        expected = hmac.new(secret_key.encode(), raw_body,
                            hashlib.sha512).hexdigest()
        return hmac.compare_digest(expected, legacy.strip().lower())
    return False


def get_payment_provider(env: dict | None = None):
    """MAISHAGO_PAYMENT_PROVIDER=auto|mock|paystack (default auto).

    auto -> Paystack when PAYSTACK_SECRET_KEY is set, else mock, so the
    offline demo works with zero configuration.  Explicit paystack
    without a key is a hard error, never a silent mock.
    """
    env = os.environ if env is None else env
    choice = (env.get("MAISHAGO_PAYMENT_PROVIDER") or "auto").strip().lower()
    has_key = bool((env.get("PAYSTACK_SECRET_KEY") or "").strip())
    if choice == "mock":
        return MockVirtualAccountProvider()
    if choice == "paystack":
        return PaystackVirtualAccountProvider.from_env(env)
    if choice == "auto":
        return (PaystackVirtualAccountProvider.from_env(env) if has_key
                else MockVirtualAccountProvider())
    raise PaymentProviderError(
        f"unknown MAISHAGO_PAYMENT_PROVIDER '{choice}' "
        "(use auto, mock or paystack)")
