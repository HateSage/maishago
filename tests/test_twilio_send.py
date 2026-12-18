"""Twilio WhatsApp reply path: Messages API when configured, else TwiML.

The trial Tryout flow does not deliver direct TwiML replies, so with
TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN set the webhook must POST the
reply to Twilio's Messages API and return empty TwiML.  Transport is
faked: no network, no real credentials.
"""
import base64
import os
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from maishago.app import create_app

SID = "AC00000000000000000000000000000000"
TOKEN = "test-auth-token-not-real"


class TwilioSendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.tmp.name, "test.db")
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def fake_transport(self, url, headers, form, timeout):
        self.calls.append((url, headers, form, timeout))
        return {"sid": "SM00000000000000000000000000000000",
                "status": "queued"}

    def client(self, env):
        with mock.patch.dict(os.environ, env, clear=False):
            # create_app reads env lazily per request for Twilio, but
            # build inside the patch anyway for clarity.
            app = create_app(db_path=self.db,
                             twilio_transport=self.fake_transport)
        return TestClient(app)

    def post(self, client, env, body="How much are the sneakers?"):
        with mock.patch.dict(os.environ, env, clear=False):
            return client.post("/webhook/twilio", data={
                "From": "whatsapp:+2348000000000", "Body": body})

    def test_api_send_when_credentials_set(self):
        env = {"TWILIO_ACCOUNT_SID": SID, "TWILIO_AUTH_TOKEN": TOKEN}
        env.pop("TWILIO_WHATSAPP_FROM", None)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TWILIO_WHATSAPP_FROM", None)
            r = self.post(self.client(env), env)
        self.assertEqual(r.status_code, 200)
        # Empty TwiML: the reply went out via the API, not the response.
        self.assertIn("<Response></Response>", r.text)
        self.assertNotIn("45,000", r.text)
        self.assertEqual(len(self.calls), 1)
        url, headers, form, _timeout = self.calls[0]
        self.assertEqual(
            url,
            f"https://api.twilio.com/2010-04-01/Accounts/{SID}/Messages.json")
        expected_basic = base64.b64encode(
            f"{SID}:{TOKEN}".encode()).decode()
        self.assertEqual(headers["Authorization"],
                         f"Basic {expected_basic}")
        self.assertEqual(form["From"], "whatsapp:+17372508034")
        self.assertEqual(form["To"], "whatsapp:+2348000000000")
        self.assertIn("45,000", form["Body"])

    def test_configurable_from_number(self):
        env = {"TWILIO_ACCOUNT_SID": SID, "TWILIO_AUTH_TOKEN": TOKEN,
               "TWILIO_WHATSAPP_FROM": "+14155238886"}
        r = self.post(self.client(env), env)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.calls[0][2]["From"],
                         "whatsapp:+14155238886")

    def test_twiml_fallback_without_credentials(self):
        env = {"TWILIO_ACCOUNT_SID": "", "TWILIO_AUTH_TOKEN": ""}
        r = self.post(self.client(env), env)
        self.assertEqual(r.status_code, 200)
        self.assertIn("<Message>", r.text)
        self.assertIn("45,000", r.text)
        self.assertEqual(self.calls, [])

    def test_twiml_fallback_when_api_send_fails(self):
        def boom(url, headers, form, timeout):
            raise RuntimeError("twilio unreachable")

        env = {"TWILIO_ACCOUNT_SID": SID, "TWILIO_AUTH_TOKEN": TOKEN}
        with mock.patch.dict(os.environ, env, clear=False):
            app = create_app(db_path=self.db, twilio_transport=boom)
            r = TestClient(app).post("/webhook/twilio", data={
                "From": "whatsapp:+2348000000000",
                "Body": "How much are the sneakers?"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("45,000", r.text)

    def test_health_reports_reply_mode_without_secrets(self):
        env = {"TWILIO_ACCOUNT_SID": SID, "TWILIO_AUTH_TOKEN": TOKEN}
        client = self.client(env)
        with mock.patch.dict(os.environ, env, clear=False):
            health = client.get("/health").json()
        self.assertEqual(health["twilio_reply_mode"], "messages_api")
        self.assertNotIn(TOKEN, str(health))
        self.assertNotIn(SID, str(health))


if __name__ == "__main__":
    unittest.main()
