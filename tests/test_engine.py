import random
import unittest

from maishago.engine import Session, State, parse_offer, parse_quantity
from maishago.language import detect_language, detect_language_signal


class ParseOfferTests(unittest.TestCase):
    def test_formats(self):
        cases = {
            "I get 30k abeg": 30000,
            "30.5k": 30500,
            "\u20a630,000": 30000,
            "NGN30000": 30000,
            "30000": 30000,
            "thirty thousand naira": 30000,
            "forty five thousand": 45000,
            "I fit pay thirty-five thousand": 35000,
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_offer(text), expected)

    def test_bare_number_needs_context(self):
        self.assertIsNone(parse_offer("size 42"))
        self.assertEqual(parse_offer("35", context_price=45000), 35000)

    def test_no_offer(self):
        self.assertIsNone(parse_offer("how much be the sneakers?"))


class LanguageTests(unittest.TestCase):
    def test_detection(self):
        self.assertEqual(detect_language("How much be the sneakers, abeg?"), "pidgin")
        self.assertEqual(detect_language("Sannu, nawa ne sneakers din?"), "hausa")
        self.assertEqual(detect_language("Nnoo, kedu onu ahia sneakers?"), "igbo")
        self.assertEqual(detect_language("Bawo, elo ni sneakers naa?"), "yoruba")
        self.assertEqual(detect_language("How much are the sneakers?"), "english")
        self.assertEqual(detect_language("30k"), "english")  # neutral -> default
        self.assertIsNone(detect_language_signal("30k"))


class DefaultLanguageTests(unittest.TestCase):
    def test_english_by_default(self):
        s = Session(expected_sender="Chinedu Okafor")
        r = s.handle("Hello")
        self.assertEqual(s.language, "english")
        self.assertIn("Welcome! This is MaiShago", r.text)
        r = s.handle("How much are the sneakers?")
        self.assertEqual(s.language, "english")
        self.assertIn("is \u20a645,000", r.text)
        r = s.handle("30k")  # neutral offer stays English
        self.assertEqual(s.language, "english")
        self.assertIn("That's a bit low", r.text)

    def test_switches_only_when_buyer_uses_language(self):
        s = Session(expected_sender="Chinedu Okafor")
        r = s.handle("Abeg, how much be the sneakers?")
        self.assertEqual(s.language, "pidgin")
        self.assertIn("na \u20a645,000", r.text)
        s.handle("30k")  # neutral keeps Pidgin
        self.assertEqual(s.language, "pidgin")
        r = s.handle("Please, I can pay 35k")  # explicit English switches back
        self.assertEqual(s.language, "english")

        h = Session(expected_sender="Aisha Bello")
        r = h.handle("Sannu, nawa ne sneakers din?")
        self.assertEqual(h.language, "hausa")
        self.assertIn("\u20a645,000 ne", r.text)


class QuantityTests(unittest.TestCase):
    def test_parse_quantity(self):
        from maishago.engine import default_catalogue
        ankara = default_catalogue()[1]
        self.assertEqual(parse_quantity("I need 10 Ankara fabrics", ankara), 10)
        self.assertEqual(parse_quantity("two sneakers please", default_catalogue()[0]), 2)
        self.assertIsNone(parse_quantity("I can pay 30k", ankara))

    def test_quantity_total_and_floor_scale(self):
        s = Session(expected_sender="Chinedu Okafor")
        r = s.handle("I need 10 Ankara fabrics")
        self.assertEqual(s.language, "english")
        self.assertEqual((s.quantity, r.price), (10, 180000))
        self.assertIn("10 x ankara", r.text)
        self.assertIn("\u20a6180,000 total", r.text)
        self.assertEqual(s.floor_total, 140000)
        for _ in range(8):  # lowball hard: never below 10 x floor
            r = s.handle("I can pay 100k")
            self.assertGreaterEqual(r.price, 140000)
        self.assertIsNone(s.agreed_price)
        r = s.handle("Okay, I will pay 145k")
        # within tolerance/final-offer rules or counter above floor; never < floor
        if s.agreed_price is not None:
            self.assertGreaterEqual(s.agreed_price, 140000)

    def test_quantity_change_requotes(self):
        s = Session()
        s.handle("How much are the sneakers?")
        r = s.handle("Make it 2 pieces")
        self.assertEqual((s.quantity, r.price), (2, 90000))


class NegotiationTests(unittest.TestCase):
    def session(self):
        return Session(expected_sender="Chinedu Okafor")

    def test_quote_and_counter_sequence(self):
        s = self.session()
        r = s.handle("How much be the sneakers?")
        self.assertEqual((r.state, r.price), (State.QUOTE, 45000))
        prices = []
        for offer in ("I get 30k abeg", "35k na my last", "Make we do 38k"):
            prices.append(s.handle(offer).price)
        self.assertEqual(prices, [42000, 41000, 40500])

    def test_concessions_shrink(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        prices = [45000]
        for offer in ("30k", "35k", "38k", "39k"):
            r = s.handle(offer)
            if r.price and r.price != prices[-1]:
                prices.append(r.price)
        drops = [a - b for a, b in zip(prices, prices[1:])]
        self.assertEqual(drops, sorted(drops, reverse=True))
        self.assertTrue(all(d > 0 for d in drops))

    def test_floor_never_breached_random_haggling(self):
        rng = random.Random(20261213)
        for _ in range(300):
            s = self.session()
            s.handle("How much be the sneakers?")
            for _ in range(12):
                offer = rng.randrange(5000, 60000, 500)
                r = s.handle(f"I get {offer // 1000}k abeg")
                if r.price is not None:
                    self.assertGreaterEqual(r.price, 38000)
                if s.agreed_price is not None:
                    self.assertGreaterEqual(s.agreed_price, 38000)
                    break

    def test_agreement_flow_and_payment(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        s.handle("I get 30k abeg")
        r = s.handle("Oya 39,500, I go pay now")
        # 39,500 is within 1,000 of the 42,000 counter? No: gap is 2,500,
        # so seller counters instead. Then buyer accepts the counter.
        if s.agreed_price is None:
            r = s.handle("Deal, send account")
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertGreaterEqual(s.agreed_price, 38000)
        self.assertIn("agreed", s.state_history)
        self.assertTrue(s.reference.startswith("MS-"))

    def test_buyer_meets_price(self):
        s = self.session()
        s.handle("How much are the sneakers?")
        s.handle("I will pay 45000")
        self.assertEqual(s.agreed_price, 45000)

    def test_max_rounds_final_offer(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        reply = None
        for _ in range(s.max_rounds):
            reply = s.handle("I get 20k abeg")
        self.assertTrue(s.final_offer_made)
        self.assertIn("last price", reply.text)
        self.assertGreaterEqual(reply.price, 38000)
        # Below-floor offers still never close after the final offer.
        s.handle("I get 25k abeg")
        self.assertIsNone(s.agreed_price)

    def test_walk_away_leaves_door_open(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        r = s.handle("Too expensive, forget it, bye")
        self.assertEqual(r.state, State.WALKED_AWAY)
        r = s.handle("How much be the earbuds?")
        self.assertEqual((r.state, r.price), (State.QUOTE, 25000))

    def test_greeting_lists_catalogue(self):
        s = self.session()
        r = s.handle("Hello")
        self.assertIn("sneakers", r.text)


if __name__ == "__main__":
    unittest.main()
