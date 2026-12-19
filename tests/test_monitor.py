import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from maishago.app import create_app
from maishago.store import Store


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        self.client = TestClient(create_app(db_path=self.db))

    def tearDown(self):
        self.tmp.cleanup()

    def test_monitor_page_loads_with_auto_refresh(self):
        page = self.client.get("/monitor")
        self.assertEqual(page.status_code, 200)
        for needle in ("Seller Monitor", "Sales today", "Active",
                       "virtual accounts", "Recent events", "LIVE",
                       "/api/monitor"):
            self.assertIn(needle, page.text)

    def test_monitor_api_seeds_alive_demo_once(self):
        data = self.client.get("/api/monitor").json()
        summary = data["summary"]
        self.assertEqual(summary["conversations"], 6)
        self.assertEqual(summary["sales_today_count"], 2)
        # Chinedu agreed 39,500; Sarah agreed the 17,000 counter and
        # her 17,500 alert verified as an overpayment.
        self.assertEqual(summary["sales_today_total"], 39500 + 17000)
        self.assertGreaterEqual(summary["active_haggles"], 3)
        self.assertGreaterEqual(summary["flagged_blocked"], 2)
        self.assertEqual(summary["awaiting_payment"], 1)

        languages = {h["language"] for h in data["haggles"]}
        self.assertTrue(
            {"pidgin", "hausa", "yoruba", "igbo", "english"} <= languages)
        statuses = {h["payment_status"] for h in data["haggles"]}
        self.assertTrue(
            {"negotiating", "va_issued", "flagged", "verified"} <= statuses)

        sneakers = next(h for h in data["haggles"]
                        if h["buyer_id"] == "demo-monitor-chinedu")
        self.assertEqual(
            (sneakers["asking_price"], sneakers["floor_price"],
             sneakers["agreed_price"]),
            (45000, 38000, 39500))
        self.assertEqual(sneakers["virtual_account"]["status"], "paid")
        self.assertTrue(any("Release goods" in n
                            for n in sneakers["seller_notifications"]))
        self.assertTrue(data["events"])
        self.assertTrue(any(e["level"] == "alert" for e in data["events"]))
        self.assertTrue(any(e["level"] == "ok" for e in data["events"]))

        # Idempotent: second load / explicit seed adds nobody.
        again = self.client.get("/api/monitor").json()
        self.assertEqual(again["summary"]["conversations"], 6)
        self.assertFalse(self.client.post("/api/monitor/seed").json()["seeded"])

    def test_monitor_reflects_live_chat(self):
        os.environ["MAISHAGO_SEED_DEMO"] = "0"
        try:
            client = TestClient(create_app(
                db_path=os.path.join(self.tmp.name, "live.db")))
            self.assertEqual(
                client.get("/api/monitor").json()["summary"]["conversations"],
                0)
            client.post("/api/chat", json={
                "buyer_id": "judge-1",
                "message": "How much be the sneakers?"})
            client.post("/api/chat", json={
                "buyer_id": "judge-1", "message": "I get 30k abeg"})
            data = client.get("/api/monitor").json()
            haggle = data["haggles"][0]
            self.assertEqual(haggle["language"], "pidgin")
            self.assertEqual(haggle["last_buyer_offer"], 30000)
            self.assertEqual(haggle["current_offer"], 42000)
            self.assertEqual(haggle["floor_price"], 38000)
            self.assertEqual(data["summary"]["active_haggles"], 1)
        finally:
            os.environ.pop("MAISHAGO_SEED_DEMO", None)

    def test_store_dashboard_empty(self):
        store = Store(os.path.join(self.tmp.name, "empty.db"))
        data = store.dashboard()
        self.assertEqual(data["summary"]["sales_today_total"], 0)
        self.assertEqual(data["haggles"], [])


if __name__ == "__main__":
    unittest.main()


class BentoTemplateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(
            create_app(db_path=os.path.join(self.tmp.name, "t.db")))

    def tearDown(self):
        self.tmp.cleanup()

    def test_bento_tiles_on_all_pages_no_em_dash(self):
        for path in ("/", "/demo", "/monitor"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            for needle in ("5", "languages", "Floor held",
                           "Payment verified", "24/7"):
                self.assertIn(needle, page.text)
            self.assertNotIn("\u2014", page.text)
            self.assertNotIn("---", page.text)

    def test_seller_log_conversation_dropdown(self):
        page = self.client.get("/")
        self.assertIn("details", page.text)
        self.assertIn("conv", page.text)
        self.assertIn("openIds", page.text)

    def test_monitor_refresh_stays_10s(self):
        page = self.client.get("/monitor")
        self.assertIn("refresh", page.text)
        self.assertIn("let n=10", page.text)

    def test_health_reports_llm_status(self):
        health = self.client.get("/health").json()
        self.assertIn("llm", health)
        self.assertIn("llm_configured", health)
