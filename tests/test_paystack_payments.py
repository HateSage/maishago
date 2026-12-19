"""Paystack DVA provider layer: signatures, exact amount, mock fallback.

No network, no real keys: HTTP transport is faked, keys are dummy strings.
"""
import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from maishago.app import create_app
from maishago.payments import (MockVirtualAccountProvider,
                               PaymentProviderError,
                               PaystackVirtualAccountProvider,
                               get_payment_provider,
                               verify_paystack_signature)

SECRET = "sk_test_dummy"
WEBHOOK_SECRET = "whsec_dummy"


def fake_transport(calls):
    def transport(method, url, headers, body):
        calls.append((method, url, headers, body))
        assert headers["Authorization"] == f"Bearer {SECRET}"
        if url.endswith("/customer"):
            return {"status": True, "data": {"customer_code": "CUS_test123"}}
        if url.endswith("/dedicated_account"):
            return {"status": True, "data": {
                "bank": {"name": "Test Bank", "slug": "test-bank"},
                "account_name": "MaiShago/Chinedu Okafor",
                "account_number": "9930000737", "id": 253,
                "assigned": True, "active": True}}
        raise AssertionError(url)
    return transport


def make_provider(calls=None):
    return PaystackVirtualAccountProvider(
        SECRET, customer_email_domain="orders.example.com",
        transport=fake_transport(calls if calls is not None else []))


def charge_payload(amount_kobo, txn="txn_1", account="9930000737"):
    return {"event": "charge.success", "data": {
        "amount": amount_kobo, "status": "success", "reference": txn,
        "authorization": {
            "channel": "dedicated_nuban",
            "receiver_bank_account_number": account,
            "sender_name": "CHINEDU OKAFOR"}}}


class FactoryTests(unittest.TestCase):
    def test_mock_fallback_without_keys(self):
        self.assertIsInstance(get_payment_provider({}),
                              MockVirtualAccountProvider)
        self.assertIsInstance(
            get_payment_provider({"MAISHAGO_PAYMENT_PROVIDER": "mock",
                                  "PAYSTACK_SECRET_KEY": SECRET}),
            MockVirtualAccountProvider)

    def test_paystack_selected_with_key(self):
        provider = get_payment_provider({"PAYSTACK_SECRET_KEY": SECRET})
        self.assertIsInstance(provider, PaystackVirtualAccountProvider)
        self.assertEqual(provider.preferred_bank, "test-bank")

    def test_explicit_paystack_without_key_is_hard_error(self):
        with self.assertRaises(PaymentProviderError):
            get_payment_provider({"MAISHAGO_PAYMENT_PROVIDER": "paystack"})


class SignatureTests(unittest.TestCase):
    body = b'{"event":"charge.success","data":{"amount":3950000}}'

    def test_legacy_x_paystack_signature(self):
        sig = hmac.new(SECRET.encode(), self.body,
                       hashlib.sha512).hexdigest()
        self.assertTrue(verify_paystack_signature(
            self.body, {"x-paystack-signature": sig}, secret_key=SECRET))
        self.assertFalse(verify_paystack_signature(
            self.body, {"x-paystack-signature": "0" * 128},
            secret_key=SECRET))
        self.assertFalse(verify_paystack_signature(
            self.body + b" ", {"x-paystack-signature": sig},
            secret_key=SECRET))

    def test_new_paystack_signature_with_timestamp(self):
        ts = int(time.time())
        sig = hmac.new(WEBHOOK_SECRET.encode(),
                       f"{ts}.".encode() + self.body,
                       hashlib.sha512).hexdigest()
        header = f"t={ts},v1=whk_test:{sig}"
        self.assertTrue(verify_paystack_signature(
            self.body, {"paystack-signature": header},
            webhook_secret=WEBHOOK_SECRET))
        stale = ts - 1000
        sig = hmac.new(WEBHOOK_SECRET.encode(),
                       f"{stale}.".encode() + self.body,
                       hashlib.sha512).hexdigest()
        self.assertFalse(verify_paystack_signature(
            self.body,
            {"paystack-signature": f"t={stale},v1=whk_test:{sig}"},
            webhook_secret=WEBHOOK_SECRET))

    def test_missing_signature_rejected(self):
        self.assertFalse(verify_paystack_signature(
            self.body, {}, secret_key=SECRET,
            webhook_secret=WEBHOOK_SECRET))


class ProviderTests(unittest.TestCase):
    def test_create_customer_then_dedicated_account(self):
        calls = []
        provider = make_provider(calls)
        va = provider.create_virtual_account(
            39500, "MS-ABC123", "Seller", buyer_name="Chinedu Okafor",
            buyer_phone="+2348000000000")
        self.assertEqual(va.account_number, "9930000737")
        self.assertEqual(va.bank_name, "Test Bank")
        self.assertEqual((va.amount, va.provider), (39500, "paystack"))
        self.assertEqual(va.provider_customer_code, "CUS_test123")
        self.assertEqual([c[1].rsplit("/", 1)[-1] for c in calls],
                         ["customer", "dedicated_account"])
        self.assertEqual(calls[0][3]["email"],
                         "ms-abc123@orders.example.com")
        self.assertEqual(calls[1][3], {"customer": "CUS_test123",
                                        "preferred_bank": "test-bank"})

    def test_wrong_amount_kobo_flagged_exact_verifies(self):
        provider = make_provider()
        va = provider.create_virtual_account(
            39500, "MS-ABC123", "Seller", buyer_name="Chinedu Okafor")
        wrong = provider.handle_webhook(charge_payload(950000, "txn_wrong"))
        self.assertEqual(wrong.status, "FLAGGED")
        self.assertEqual(va.status, "pending")
        ok = provider.handle_webhook(charge_payload(3950000, "txn_ok"))
        self.assertTrue(ok.verified, ok.reasons)
        self.assertEqual((ok.amount, va.status), (39500, "paid"))
        # Provider retry is idempotent; a second payment flags.
        self.assertTrue(
            provider.handle_webhook(charge_payload(3950000, "txn_ok")).verified)
        self.assertEqual(
            provider.handle_webhook(charge_payload(3950000, "txn_2")).status,
            "FLAGGED")

    def test_missing_buyer_identity_is_clear_error(self):
        provider = PaystackVirtualAccountProvider(
            SECRET, transport=fake_transport([]))
        with self.assertRaises(PaymentProviderError):
            provider.create_virtual_account(39500, "MS-ABC123", "Seller")


class ApiPaystackWebhookTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")

    def tearDown(self):
        self.tmp.cleanup()

    def _client_with_agreed_order(self):
        """App with the Paystack provider on a fake HTTP transport.

        Agreement issues the DVA through the fake transport; the signed
        webhook then tests signature + routing + exact-amount offline.
        """
        env = {"PAYSTACK_SECRET_KEY": SECRET}
        with mock.patch.dict(os.environ, env):
            client = TestClient(create_app(
                db_path=self.db, payment_provider=make_provider()))
            self.assertEqual(client.get("/health").json()
                             ["payment_provider"], "paystack")
            va = None
            for msg in ("How much be the sneakers?", "I get 30k abeg",
                        "35k na my last", "Make we do 37k",
                        "Oya 39,500, I go pay now"):
                r = client.post("/api/chat", json={
                    "buyer_id": "buyer-ps", "message": msg,
                    "expected_sender": "Chinedu Okafor"}).json()
                va = r["virtual_account"] or va
            return client, va

    def _post_signed(self, client, payload, sign=True):
        raw = json.dumps(payload).encode()
        headers = {"Content-Type": "application/json"}
        if sign:
            headers["x-paystack-signature"] = hmac.new(
                SECRET.encode(), raw, hashlib.sha512).hexdigest()
        with mock.patch.dict(os.environ, {"PAYSTACK_SECRET_KEY": SECRET}):
            return client.post("/webhook/paystack", content=raw,
                               headers=headers)

    def test_signed_wrong_then_exact_amount_releases(self):
        client, va = self._client_with_agreed_order()
        wrong = self._post_signed(
            client, charge_payload(950000, "txn_wrong",
                                   va["account_number"]))
        self.assertEqual(wrong.status_code, 200)
        self.assertEqual(wrong.json()["payment_status"], "FLAGGED")
        self.assertIsNone(wrong.json()["seller_notification"])

        ok = self._post_signed(
            client, charge_payload(3950000, "txn_ok", va["account_number"]))
        self.assertEqual(ok.json()["payment_status"], "VERIFIED")
        self.assertEqual(ok.json()["state"], "done")
        self.assertIn("Release goods", ok.json()["seller_notification"])

    def test_unsigned_webhook_rejected_when_key_configured(self):
        client, va = self._client_with_agreed_order()
        r = self._post_signed(
            client, charge_payload(3950000, "txn_x", va["account_number"]),
            sign=False)
        self.assertEqual(r.status_code, 401)

    def test_assign_event_acknowledged(self):
        client, _ = self._client_with_agreed_order()
        r = self._post_signed(client, {
            "event": "dedicatedaccount.assign.success", "data": {}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "received")


if __name__ == "__main__":
    unittest.main()
