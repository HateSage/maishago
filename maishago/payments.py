"""Mock virtual-account payment flow (demo only -- no real bank/API).

Production shape this mimics: when a price is agreed, a payment provider
(Paystack / Flutterwave / Moniepoint style) issues a one-time virtual
account number tied to that exact order and amount.  The buyer transfers
to it from any bank app; the *provider* then calls MaiShago's webhook.
Confirmation therefore comes from the provider, not from a screenshot or
pasted alert the buyer could fabricate.

Everything here is simulated locally: account numbers are random,
``simulate_webhook`` fabricates the provider payload, and
``handle_webhook`` validates it exactly as the real webhook handler would
(exact amount, matching order reference, no duplicate settlement).
No credentials, no network, no real money.
"""
from __future__ import annotations

import secrets
from dataclasses import dataclass, field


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
        )


@dataclass
class PaymentResult:
    status: str                 # "VERIFIED" or "FLAGGED"
    reasons: list[str] = field(default_factory=list)
    account: VirtualAccount | None = None
    amount: int | None = None
    sender: str | None = None
    transaction_reference: str | None = None

    @property
    def verified(self) -> bool:
        return self.status == "VERIFIED"


class MockVirtualAccountProvider:
    """Local stand-in for a payment provider's virtual-account API."""

    bank_name = "MockPay Virtual Bank (demo)"

    def __init__(self):
        self.accounts: dict[str, VirtualAccount] = {}

    # -- issuing -----------------------------------------------------------
    def create_virtual_account(self, amount: int, reference: str,
                               account_name: str) -> VirtualAccount:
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
            reference=reference)
        self.accounts[number] = account
        return account

    def register(self, account: VirtualAccount) -> VirtualAccount:
        """Re-attach a persisted account (e.g. after a server restart)."""
        self.accounts.setdefault(account.account_number, account)
        return self.accounts[account.account_number]

    # -- provider side (simulation) -----------------------------------------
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

    # -- MaiShago side (webhook validation) ---------------------------------
    def handle_webhook(self, payload: dict) -> PaymentResult:
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            data = payload if isinstance(payload, dict) else {}

        event = payload.get("event") if isinstance(payload, dict) else None
        account_number = str(data.get("account_number") or "")
        account = self.accounts.get(account_number)
        sender = data.get("sender") or data.get("customer_name")
        txn_ref = (data.get("transaction_reference")
                   or data.get("reference"))
        amount = self._amount_naira(data)

        reasons: list[str] = []
        if event and event not in ("charge.success", "payment.confirmed"):
            reasons.append(f"unexpected webhook event '{event}'")
        if account is None:
            reasons.append(
                f"unknown virtual account '{account_number or '?'}'")
            return PaymentResult("FLAGGED", reasons, None, amount,
                                 sender, txn_ref)

        account.attempts += 1
        order_ref = data.get("order_reference")
        if order_ref and order_ref != account.reference:
            reasons.append(
                f"order reference {order_ref} does not match "
                f"{account.reference}")
        if amount is None:
            reasons.append("no amount in the payment webhook")
        elif amount != account.amount:
            reasons.append(
                f"amount is \u20a6{amount:,} but the agreed price is "
                f"\u20a6{account.amount:,} (exact amount required)")

        if account.status == "paid":
            if txn_ref and txn_ref == account.transaction_reference \
                    and not reasons:
                # Provider retry of the same webhook: idempotent success.
                return PaymentResult("VERIFIED", [], account, amount,
                                     sender, txn_ref)
            reasons.append(
                "this virtual account has already been settled "
                f"(transaction {account.transaction_reference})")

        if reasons:
            # Wrong-amount etc. payments do NOT settle the account: the
            # buyer can still pay the exact amount and verify.
            return PaymentResult("FLAGGED", reasons, account, amount,
                                 sender, txn_ref)

        account.status = "paid"
        account.transaction_reference = txn_ref
        return PaymentResult("VERIFIED", [], account, amount, sender,
                             txn_ref)

    @staticmethod
    def _amount_naira(data: dict) -> int | None:
        if data.get("amount") is not None:
            try:
                return int(round(float(data["amount"])))
            except (TypeError, ValueError):
                return None
        if data.get("amount_kobo") is not None:   # Paystack-style payloads
            try:
                return int(round(float(data["amount_kobo"]) / 100))
            except (TypeError, ValueError):
                return None
        return None
