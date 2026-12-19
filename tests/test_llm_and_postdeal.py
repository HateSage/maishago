import os
import unittest
from unittest.mock import patch

from maishago.engine import Session, State
from maishago.llm import GeminiPhrasing, RuleBasedPhrasing, get_phrasing_provider


def gemini_reply(text):
    return {"candidates": [{"content": {"parts": [{"text": text}]}}]}


class GeminiPhrasingTests(unittest.TestCase):
    def test_preserves_numbers(self):
        seen = {}
        def transport(url, headers, payload, timeout):
            seen.update(url=url, headers=headers, payload=payload)
            return gemini_reply("Good news — ₦42,000 works for the sneakers!")
        g = GeminiPhrasing("test-key", transport=transport)
        out = g.phrase("Let's do ₦42,000.", "english",
                       {"state": "haggling", "recent": []})
        self.assertIn("₦42,000", out)
        self.assertIn("gemini-3.5-flash-lite", seen["url"])
        self.assertEqual(seen["headers"]["x-goog-api-key"], "test-key")

    def test_number_change_falls_back(self):
        g = GeminiPhrasing("k", transport=lambda *a: gemini_reply("Only ₦10,000!"))
        original = "Pay exactly ₦39,500 into account 9070618123, ref MS-ABC123."
        self.assertEqual(g.phrase(original, "english"), original)

    def test_my_friend_rephrasing_rejected(self):
        g = GeminiPhrasing(
            "k", transport=lambda *a: gemini_reply(
                "The earbuds are \u20a625,000, my friend."))
        original = "The wireless earbuds is \u20a625,000."
        self.assertEqual(g.phrase(original, "english"), original)

    def test_timeout_falls_back(self):
        def boom(*a):
            raise TimeoutError()
        g = GeminiPhrasing("k", transport=boom)
        self.assertEqual(g.phrase("Hello ₦45,000", "english"), "Hello ₦45,000")

    def test_provider_selection(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": "x"}, clear=False):
            self.assertEqual(get_phrasing_provider().name, "gemini")
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsInstance(get_phrasing_provider(), RuleBasedPhrasing)


class PostDealTests(unittest.TestCase):
    def agreed_session(self):
        s = Session(expected_sender="Chinedu Okafor")
        s.handle("How much are the sneakers?")
        s.handle("I will pay 45000")
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(s.agreed_price, 45000)
        return s

    def test_new_offer_reopens_haggle_not_alert(self):
        s = self.agreed_session()
        old_va = s.virtual_account
        r = s.handle("I go pay 44k")
        self.assertNotIn("Alert", r.text)
        self.assertNotIn("doesn't match", r.text)
        # 44k is within tolerance of 45k: re-agreed with a fresh VA
        self.assertEqual(s.agreed_price, 44000)
        self.assertEqual(old_va.status, "cancelled")
        self.assertIsNot(s.virtual_account, old_va)
        self.assertEqual(s.virtual_account.amount, 44000)

    def test_low_offer_counters_respecting_floor(self):
        s = self.agreed_session()
        r = s.handle("I can pay 30k")
        self.assertEqual(s.state, State.HAGGLING)
        self.assertIsNone(s.agreed_price)
        self.assertGreaterEqual(r.price, 38000)

    def test_plain_message_gets_pay_or_cancel(self):
        s = self.agreed_session()
        r = s.handle("okay thanks")
        self.assertIn("already agreed ₦45,000", r.text)
        self.assertIn("cancel", r.text)
        self.assertEqual(s.state, State.AWAITING_PAYMENT)

    def test_alert_still_checked_as_alert(self):
        s = self.agreed_session()
        r = s.handle("Credit Alert: ₦9,500 received from EMEKA FRAUD "
                     "via GTBank. Ref: FTFAKE1")
        self.assertEqual(s.state, State.FLAGGED)
        self.assertIn("doesn't match", r.text)


if __name__ == "__main__":
    unittest.main()


class VariedFallbackTests(unittest.TestCase):
    def test_counter_wording_varies_by_round_price(self):
        from maishago.language import Templates
        t = Templates()
        replies = {t.counter("english", p)
                   for p in (42000, 41000, 40500, 40000)}
        self.assertGreaterEqual(len(replies), 3)
        for r in replies:
            self.assertNotIn("\u2014", r)
            self.assertNotIn("---", r)

    def test_gemini_output_dash_separators_stripped(self):
        def transport(url, headers, payload, timeout):
            return gemini_reply("Good news \u2014 \u20a642,000 works --- deal!")
        g = GeminiPhrasing("k", transport=transport)
        out = g.phrase("Good news, \u20a642,000 works.", "english")
        self.assertNotIn("\u2014", out)
        self.assertNotIn("---", out)
        self.assertIn("\u20a642,000", out)


class GeminiStatusTests(unittest.TestCase):
    def test_default_model_is_flash_lite_with_thinking_off(self):
        from maishago.llm import DEFAULT_GEMINI_MODEL, llm_status
        seen = {}
        def transport(url, headers, payload, timeout):
            seen.update(url=url, payload=payload)
            return gemini_reply("No wahala, ₦45,000 for the sneakers.")
        g = GeminiPhrasing("test-key", transport=transport)
        self.assertEqual(g.model, DEFAULT_GEMINI_MODEL)
        out = g.phrase("The sneakers is ₦45,000.", "english")
        self.assertIn("No wahala", out)
        self.assertIn("gemini-3.5-flash-lite:generateContent", seen["url"])
        config = seen["payload"]["generationConfig"]
        self.assertEqual(config["thinkingConfig"]["thinkingLevel"],
                         "minimal")
        self.assertGreaterEqual(config["maxOutputTokens"], 1024)
        status = llm_status()
        self.assertEqual(status["model"], DEFAULT_GEMINI_MODEL)
        self.assertIsNone(status["last_error"])
        self.assertIsNotNone(status["last_success_at"])

    def test_failure_reason_recorded_without_key(self):
        import io
        import urllib.error
        from maishago.llm import llm_status
        def transport(url, headers, payload, timeout):
            body = io.BytesIO(
                b'{"error": {"status": "PERMISSION_DENIED",'
                b' "message": "API key not valid"}}')
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, body)
        g = GeminiPhrasing("secret-test-key", transport=transport)
        original = "The sneakers is ₦45,000."
        self.assertEqual(g.phrase(original, "english"), original)
        status = llm_status()
        self.assertIn("HTTP 403", status["last_error"])
        self.assertIn("PERMISSION_DENIED", status["last_error"])
        self.assertNotIn("secret-test-key", str(status))

    def test_asking_what_buyer_can_pay_rejected(self):
        g = GeminiPhrasing("k", transport=lambda *a: gemini_reply(
            "The sneakers is \u20a645,000, what can you pay?"))
        original = "The sneakers is \u20a645,000."
        self.assertEqual(g.phrase(original, "english"), original)

    def test_empty_reply_reason_recorded(self):
        from maishago.llm import llm_status
        g = GeminiPhrasing("k", transport=lambda *a: {
            "candidates": [{"finishReason": "MAX_TOKENS",
                            "content": {"parts": []}}]})
        self.assertEqual(g.phrase("Hello ₦45,000", "english"),
                         "Hello ₦45,000")
        self.assertIn("MAX_TOKENS", llm_status()["last_error"])
