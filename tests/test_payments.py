import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from maishago.app import create_app
from maishago.cli import run_va_demo
from maishago.engine import Session, State
from maishago.payments import MockVirtualAccountProvider


def agreed_session():
    s = Session(expected_sender="Chinedu Okafor")
    for msg in ("How much be the sneakers?", "I get 30k abeg",
                "35k na my last", "Make we do 37k",
                "Oya 39,500, I go pay now"):
        s.handle(msg)
    assert s.state == State.AWAITING_PAYMENT, s.state
    return s


class ProviderTests(unittest.TestCase):
    def test_unique_accounts_exact_amount(self):
        provider = MockVirtualAccountProvider()
        a = provider.create_virtual_account(39500, "MS-AAA111", "Seller")
        b = provider.create_virtual_account(39500, "MS-BBB222", "Seller")
        self.assertNotEqual(a.account_number, b.account_number)
        self.assertEqual(len(a.account_number), 10)
        self.assertTrue(a.account_number.isdigit())
        self.assertEqual((a.amount, a.status), (39500, "pending"))

    def test_wrong_amount_flagged_then_exact_verifies(self):
        provider = MockVirtualAccountProvider()
        va = provider.create_virtual_account(39500, "MS-AAA111", "Seller")
        wrong = provider.handle_webhook(
            provider.simulate_webhook(va, 9500, sender="Chinedu Okafor"))
        self.assertEqual(wrong.status, "FLAGGED")
        self.assertTrue(any("exact amount" in r for r in wrong.reasons))
        self.assertEqual(va.status, "pending")  # not settled by wrong pay

        ok = provider.handle_webhook(
            provider.simulate_webhook(va, 39500, sender="Chinedu Okafor"))
        self.assertTrue(ok.verified, ok.reasons)
        self.assertEqual(va.status, "paid")

    def test_unknown_account_and_reference_mismatch_flagged(self):
        provider = MockVirtualAccountProvider()
        va = provider.create_virtual_account(39500, "MS-AAA111", "Seller")
        payload = provider.simulate_webhook(va, 39500)
        payload["data"]["account_number"] = "9000000000"
        self.assertEqual(provider.handle_webhook(payload).status, "FLAGGED")

        payload = provider.simulate_webhook(va, 39500)
        payload["data"]["order_reference"] = "MS-WRONG1"
        result = provider.handle_webhook(payload)
        self.assertEqual(result.status, "FLAGGED")
        self.assertEqual(va.status, "pending")

    def test_duplicate_webhook_idempotent_second_payment_flagged(self):
        provider = MockVirtualAccountProvider()
        va = provider.create_virtual_account(39500, "MS-AAA111", "Seller")
        payload = provider.simulate_webhook(
            va, 39500, transaction_reference="MOCK-TXN1")
        self.assertTrue(provider.handle_webhook(payload).verified)
        self.assertTrue(provider.handle_webhook(payload).verified)  # retry
        second = provider.simulate_webhook(
            va, 39500, transaction_reference="MOCK-TXN2")
        self.assertEqual(provider.handle_webhook(second).status, "FLAGGED")


class EngineVirtualAccountTests(unittest.TestCase):
    def test_agreement_issues_virtual_account(self):
        s = agreed_session()
        va = s.virtual_account
        self.assertIsNotNone(va)
        self.assertEqual(va.amount, 39500)
        self.assertEqual(va.reference, s.reference)
        self.assertIn(va.account_number, s.history[-1]["text"])
        self.assertIn("exact", s.history[-1]["text"].lower())

    def test_wrong_amount_flags_exact_amount_releases(self):
        s = agreed_session()
        reply = s.simulate_payment(amount=9500)
        self.assertEqual(reply.payment_result.status, "FLAGGED")
        self.assertEqual(s.state, State.FLAGGED)
        self.assertIsNone(reply.seller_notification)
        self.assertEqual(s.seller_notifications, [])

        reply = s.simulate_payment()
        self.assertEqual(reply.payment_result.status, "VERIFIED")
        self.assertEqual(s.state, State.DONE)
        self.assertIn("Release goods", reply.seller_notification)
        self.assertIn(s.virtual_account.account_number,
                      reply.seller_notification)

    def test_each_deal_gets_its_own_account(self):
        numbers = {agreed_session().virtual_account.account_number
                   for _ in range(20)}
        self.assertEqual(len(numbers), 20)

    def test_virtual_account_survives_persistence(self):
        s = agreed_session()
        restored = Session.from_dict(s.to_dict(), s.catalogue,
                                     s.alert_checker)
        self.assertEqual(restored.virtual_account.account_number,
                         s.virtual_account.account_number)
        reply = restored.simulate_payment()
        self.assertEqual(reply.payment_result.status, "VERIFIED")
        self.assertEqual(restored.state, State.DONE)

    def test_va_demo_end_to_end(self):
        lines = []
        session = run_va_demo(print_fn=lines.append)
        transcript = "\n".join(lines)
        self.assertIn("virtual account", transcript.lower())
        self.assertIn("Payment not confirmed", transcript)
        self.assertIn("Release goods", transcript)
        self.assertEqual(session.state, State.DONE)


class ApiVirtualAccountTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(self.tmp.name, "test.db")
        self.client = TestClient(create_app(db_path=db))

    def tearDown(self):
        self.tmp.cleanup()

    def _agree(self, buyer="buyer-va"):
        def chat(msg):
            return self.client.post("/api/chat", json={
                "buyer_id": buyer, "message": msg,
                "expected_sender": "Chinedu Okafor"}).json()
        for msg in ("How much be the sneakers?", "I get 30k abeg",
                    "35k na my last", "Make we do 37k"):
            chat(msg)
        return chat("Oya 39,500, I go pay now")

    def test_mock_webhook_wrong_then_exact_amount(self):
        agreed = self._agree()
        va = agreed["virtual_account"]
        self.assertEqual(va["amount"], 39500)

        def webhook(amount, txn):
            return self.client.post("/webhook/mock-payment", json={
                "event": "charge.success",
                "data": {"account_number": va["account_number"],
                         "amount": amount, "sender": "Chinedu Okafor",
                         "order_reference": va["reference"],
                         "transaction_reference": txn}}).json()

        wrong = webhook(9500, "MOCK-WRONG")
        self.assertEqual(wrong["payment_status"], "FLAGGED")
        self.assertEqual(wrong["state"], "flagged")
        self.assertIsNone(wrong["seller_notification"])

        ok = webhook(39500, "MOCK-OK")
        self.assertEqual(ok["payment_status"], "VERIFIED")
        self.assertEqual(ok["state"], "done")
        self.assertIn("Release goods", ok["seller_notification"])

        log = self.client.get("/api/conversations").json()
        self.assertEqual(log["conversations"][0]["virtual_account"]
                         ["status"], "paid")

    def test_simulate_payment_endpoint(self):
        self._agree(buyer="buyer-sim")
        wrong = self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-sim", "amount": 9500}).json()
        self.assertEqual(wrong["payment_status"], "FLAGGED")
        ok = self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-sim"}).json()
        self.assertEqual(ok["payment_status"], "VERIFIED")
        self.assertIn("Release goods", ok["seller_notification"])

    def test_webhook_unknown_account_404(self):
        r = self.client.post("/webhook/mock-payment", json={
            "event": "charge.success",
            "data": {"account_number": "9000000000", "amount": 39500}})
        self.assertEqual(r.status_code, 404)
        self.assertEqual(r.json()["status"], "FLAGGED")


if __name__ == "__main__":
    unittest.main()


class OverpaymentTests(unittest.TestCase):
    def test_provider_overpayment_verifies_with_excess(self):
        provider = MockVirtualAccountProvider()
        va = provider.create_virtual_account(39500, "MS-OVER01", "Seller")
        result = provider.handle_webhook(
            provider.simulate_webhook(va, 45000, sender="Chinedu Okafor"))
        self.assertEqual(result.status, "VERIFIED")
        self.assertTrue(result.overpaid)
        self.assertEqual(result.excess_amount, 5500)
        self.assertEqual((va.status, va.paid_amount, va.excess_amount),
                         ("paid", 45000, 5500))
        # Provider retry stays verified and keeps the excess.
        retry = provider.handle_webhook(
            provider.simulate_webhook(
                va, 45000, sender="Chinedu Okafor",
                transaction_reference=result.transaction_reference))
        self.assertTrue(retry.verified)
        self.assertEqual(retry.excess_amount, 5500)

    def test_provider_underpayment_still_flagged(self):
        provider = MockVirtualAccountProvider()
        va = provider.create_virtual_account(39500, "MS-UNDER1", "Seller")
        result = provider.handle_webhook(
            provider.simulate_webhook(va, 39000, sender="Chinedu Okafor"))
        self.assertEqual(result.status, "FLAGGED")
        self.assertEqual(result.excess_amount, 0)
        self.assertEqual(va.status, "pending")

    def test_engine_overpayment_releases_and_refunds_excess(self):
        s = agreed_session()
        reply = s.simulate_payment(amount=45000)
        self.assertEqual(reply.payment_result.status, "VERIFIED")
        self.assertEqual(s.state, State.DONE)
        self.assertIn("Release goods", reply.seller_notification)
        self.assertIn("Refund excess", reply.seller_notification)
        self.assertIn("5,500", reply.seller_notification)
        self.assertIn("extra", reply.text.lower())
        self.assertIn("5,500", reply.text)
        self.assertNotIn("---", reply.text)
        self.assertNotIn("---", reply.seller_notification)

    def test_exact_payment_has_no_refund(self):
        s = agreed_session()
        reply = s.simulate_payment()
        self.assertEqual(reply.payment_result.excess_amount, 0)
        self.assertNotIn("Refund", reply.seller_notification)

    def test_overpaid_alert_verifies_with_excess(self):
        from datetime import datetime
        s = agreed_session()
        stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
        reply = s.handle(
            f"Credit Alert: ₦45,000.00 received from CHINEDU OKAFOR via "
            f"GTBank on {stamp}. Ref: FTOVERPAY1")
        self.assertEqual(reply.verdict.status, "VERIFIED")
        self.assertEqual(reply.verdict.excess_amount, 5500)
        self.assertIn("Refund excess", reply.seller_notification)

    def test_api_overpayment_and_monitor_refund(self):
        tmp = tempfile.TemporaryDirectory()
        try:
            client = TestClient(create_app(
                db_path=os.path.join(tmp.name, "test.db")))
            buyer = "buyer-overpay"
            for msg in ("How much be the sneakers?", "I get 30k abeg",
                        "35k na my last", "Make we do 37k",
                        "Oya 39,500, I go pay now"):
                client.post("/api/chat", json={
                    "buyer_id": buyer, "message": msg,
                    "expected_sender": "Chinedu Okafor"})
            paid = client.post("/api/simulate-payment", json={
                "buyer_id": buyer, "amount": 45000}).json()
            self.assertEqual(paid["payment_status"], "VERIFIED")
            self.assertEqual(paid["excess_amount"], 5500)
            self.assertTrue(paid["refund_due"])
            monitor = client.get("/api/monitor").json()
            entry = [h for h in monitor["haggles"]
                     if h["buyer_id"] == buyer][0]
            self.assertEqual(entry["refund_due"], 5500)
            self.assertIn("refund excess", entry["payment_label"])
            self.assertGreaterEqual(
                monitor["summary"]["refunds_due_total"], 5500)
        finally:
            tmp.cleanup()
