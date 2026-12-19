import os
import tempfile
import unittest
from datetime import datetime

from fastapi.testclient import TestClient

from maishago.app import create_app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = os.path.join(self.tmp.name, "test.db")
        os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
        self.client = TestClient(create_app(db_path=db))

    def tearDown(self):
        self.tmp.cleanup()

    def test_health_and_pages_load(self):
        self.assertEqual(self.client.get("/health").json()["status"], "ok")
        self.assertIn("Seller Log", self.client.get("/").text)
        self.assertIn("MaiShago", self.client.get("/demo").text)
        products = self.client.get("/api/products").json()
        self.assertTrue(any(p["name"] == "sneakers" for p in products))

    def test_webhook_verify(self):
        ok = self.client.get("/webhook/whatsapp", params={
            "hub.mode": "subscribe", "hub.verify_token": "test-verify-token",
            "hub.challenge": "12345"})
        self.assertEqual((ok.status_code, ok.text), (200, "12345"))
        bad = self.client.get("/webhook/whatsapp", params={
            "hub.mode": "subscribe", "hub.verify_token": "wrong",
            "hub.challenge": "12345"})
        self.assertEqual(bad.status_code, 403)

    def test_chat_flow_and_seller_log(self):
        def chat(msg):
            return self.client.post("/api/chat", json={
                "buyer_id": "buyer-1", "message": msg,
                "expected_sender": "Chinedu Okafor"}).json()

        self.assertEqual(chat("How much be the sneakers?")["price"], 45000)
        self.assertEqual(chat("I get 30k abeg")["price"], 42000)
        chat("35k na my last")
        chat("Make we do 37k")
        agreed = chat("Oya 39,500, I go pay now")
        self.assertEqual(agreed["agreed_price"], 39500)
        self.assertEqual(agreed["state"], "awaiting_payment")

        stamp = datetime.now().strftime("%d/%m/%Y %H:%M")
        fake = chat(f"Credit Alert: \u20a69,500.00 received from EMEKA FRAUD "
                    f"via GTBank on {stamp}. Ref: FTFAKE1")
        self.assertEqual(fake["verdict"], "FLAGGED")
        real = chat(f"Credit Alert: \u20a639,500.00 received from "
                    f"CHINEDU OKAFOR via GTBank on {stamp}. Ref: FTREAL1")
        self.assertEqual(real["verdict"], "VERIFIED")
        self.assertIn("Release goods", real["seller_notification"])

        log = self.client.get("/api/conversations").json()
        self.assertEqual(len(log["conversations"]), 1)
        self.assertEqual(log["conversations"][0]["agreed_price"], 39500)
        self.assertEqual([o["verdict"] for o in log["orders"]],
                         ["VERIFIED", "FLAGGED"])  # newest first

    def test_whatsapp_webhook_message(self):
        payload = {"entry": [{"changes": [{"value": {"messages": [
            {"from": "2348000000000", "type": "text",
             "text": {"body": "How much be the sneakers?"}}]}}]}]}
        r = self.client.post("/webhook/whatsapp", json=payload)
        self.assertEqual(r.status_code, 200)
        replies = r.json()["replies"]
        self.assertEqual(replies[0]["price"], 45000)
        self.assertIn("45,000", replies[0]["reply"])

    def test_twilio_webhook_message(self):
        r = self.client.post("/webhook/twilio", data={
            "From": "whatsapp:+2348000000000",
            "Body": "How much be the sneakers?"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("45,000", r.text)
        self.assertIn("<Response>", r.text)

    def test_alert_image_without_ocr_asks_for_text(self):
        r = self.client.post(
            "/api/alert-image", data={"buyer_id": "buyer-1"},
            files={"file": ("alert.png", b"not-a-real-image", "image/png")})
        self.assertEqual(r.status_code, 200)
        body = r.json()
        # Honest fallback: no invented OCR, buyer asked to paste text.
        self.assertIsNone(body["verdict"])
        self.assertIn("paste", body["reply"].lower())


if __name__ == "__main__":
    unittest.main()
