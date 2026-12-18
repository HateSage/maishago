"""MaiShago: WhatsApp haggling agent + fake-alert shield + virtual accounts."""

from .alerts import Alert, AlertChecker, Verdict, parse_alert
from .engine import Product, Reply, Session, State, default_catalogue, parse_offer
from .payments import (MockVirtualAccountProvider, PaymentProviderError,
                       PaymentResult, PaystackVirtualAccountProvider,
                       VirtualAccount, get_payment_provider,
                       verify_paystack_signature)

__all__ = [
    "Alert", "AlertChecker", "Verdict", "parse_alert",
    "Product", "Reply", "Session", "State", "default_catalogue", "parse_offer",
    "MockVirtualAccountProvider", "PaystackVirtualAccountProvider",
    "PaymentProviderError", "PaymentResult", "VirtualAccount",
    "get_payment_provider", "verify_paystack_signature",
]
