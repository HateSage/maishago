import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from maishago.alerts import AlertChecker, lagos_now, parse_alert
from maishago.cli import run_demo

NOW = datetime(2026, 12, 13, 12, 55)


def alert(amount="39,500", sender="CHINEDU OKAFOR", when=NOW,
          ref="FT20261213OK", bank="GTBank"):
    return (f"Credit Alert: \u20a6{amount}.00 received from {sender} via "
            f"{bank} on {when:%d/%m/%Y %H:%M}. Ref: {ref}")


class ParseTests(unittest.TestCase):
    def test_parse_fields(self):
        a = parse_alert(alert())
        self.assertEqual(a.amount, 39500)
        self.assertEqual(a.sender, "CHINEDU OKAFOR")
        self.assertEqual(a.bank, "GTBank")
        self.assertEqual(a.timestamp, NOW)
        self.assertEqual(a.reference, "FT20261213OK")

    def test_parse_alt_format(self):
        a = parse_alert(
            "Acct: **1234 Amt: NGN39,500 CR Sender: Okafor Chinedu "
            "Bank: Access Bank Date: 2026-12-13 12:55 Ref: ABC123456")
        self.assertEqual(a.amount, 39500)
        self.assertEqual(a.bank, "Access Bank")
        self.assertEqual(a.reference, "ABC123456")
        self.assertEqual(a.timestamp, NOW)


class CheckerTests(unittest.TestCase):
    def check(self, text, checker=None):
        checker = checker or AlertChecker()
        return checker.check(text, expected_amount=39500,
                             expected_sender="Chinedu Okafor", now=NOW)

    def test_correct_alert_verified(self):
        v = self.check(alert())
        self.assertTrue(v.verified, v.reasons)

    def test_sender_name_order_irrelevant(self):
        self.assertTrue(self.check(alert(sender="OKAFOR CHINEDU")).verified)

    def test_wrong_amount_flagged(self):
        v = self.check(alert(amount="9,500"))
        self.assertEqual(v.status, "FLAGGED")
        self.assertTrue(any("amount" in r for r in v.reasons))

    def test_wrong_sender_flagged(self):
        v = self.check(alert(sender="EMEKA FRAUD"))
        self.assertEqual(v.status, "FLAGGED")
        self.assertTrue(any("sender" in r for r in v.reasons))

    def test_duplicate_reference_flagged(self):
        checker = AlertChecker()
        self.assertTrue(self.check(alert(), checker).verified)
        v = self.check(alert(), checker)
        self.assertEqual(v.status, "FLAGGED")
        self.assertTrue(any("already been used" in r for r in v.reasons))

    def test_wat_alert_not_future_on_utc_server(self):
        # Regression: buyer in Nigeria stamps 08:18 WAT while the
        # Render server clock reads 07:18 UTC. The checker must
        # compare in Africa/Lagos time, not server time.
        checker = AlertChecker()
        v = checker.check(
            alert(when=datetime(2026, 12, 19, 8, 18)),
            expected_amount=39500, expected_sender="Chinedu Okafor",
            now=datetime(2026, 12, 19, 7, 18, tzinfo=timezone.utc))
        self.assertTrue(v.verified, v.reasons)

    def test_genuinely_future_alert_still_flagged(self):
        v = self.check(alert(when=NOW + timedelta(hours=2)))
        self.assertEqual(v.status, "FLAGGED")
        self.assertTrue(any("future" in r for r in v.reasons))

    def test_lagos_now_is_utc_plus_one(self):
        delta = lagos_now() - datetime.now(timezone.utc).replace(tzinfo=None)
        self.assertTrue(timedelta(minutes=55) < delta
                        < timedelta(minutes=65), delta)

    def test_stale_alert_flagged(self):
        v = self.check(alert(when=NOW - timedelta(days=3)))
        self.assertEqual(v.status, "FLAGGED")
        self.assertTrue(any("stale" in r for r in v.reasons))

    def test_missing_reference_flagged(self):
        v = self.check("Credit Alert: \u20a639,500 received from "
                       "CHINEDU OKAFOR via GTBank on 13/12/2026 12:55.")
        self.assertEqual(v.status, "FLAGGED")

    def test_seen_references_persist_to_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "seen.json")
            self.check(alert(), AlertChecker(path=path))
            v = self.check(alert(), AlertChecker(path=path))
            self.assertEqual(v.status, "FLAGGED")


class DemoTests(unittest.TestCase):
    def test_scripted_demo_end_to_end(self):
        lines = []
        session = run_demo(print_fn=lines.append)
        transcript = "\n".join(lines)
        self.assertEqual(session.agreed_price, 39500)
        self.assertIn("That alert doesn't match", transcript)
        self.assertIn("Payment confirmed", transcript)
        self.assertIn("Seller notification", transcript)
        self.assertEqual(
            session.state_history,
            ["greeting", "quote", "haggling", "agreed",
             "awaiting_payment", "flagged", "verified", "done"])


if __name__ == "__main__":
    unittest.main()
