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
        self.assertIn("Welcome! What would you like to buy?", r.text)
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
        # 145k is above the 140k quantity floor: accepted immediately.
        # Counters had already reached the 140k floor, so the deal
        # closes at the seller's lower price, never above the offer.
        self.assertEqual(s.agreed_price, 140000)
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(s.virtual_account.amount, 140000)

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
        for offer in ("I get 30k abeg", "35k na my last", "Make we do 37k"):
            prices.append(s.handle(offer).price)
        self.assertEqual(prices, [42000, 41000, 40500])

    def test_concessions_shrink(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        prices = [45000]
        # All below the 38k floor, so each gets a shrinking counter.
        for offer in ("30k", "35k", "36k", "37k"):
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
        # 39,500 is above the 38,000 floor: accepted immediately at the
        # buyer's price, no counter above it, straight to payment.
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(s.agreed_price, 39500)
        self.assertEqual(r.virtual_account["amount"], 39500)
        self.assertIn("agreed", s.state_history)
        self.assertTrue(s.reference.startswith("MS-"))

    def test_offer_equal_to_floor_accepted_immediately(self):
        s = self.session()
        s.handle("How much are the sneakers?")
        r = s.handle("I can pay 38k")
        self.assertEqual(s.agreed_price, 38000)
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(r.virtual_account["amount"], 38000)

    def test_offer_above_floor_below_asking_accepted_at_offer(self):
        s = self.session()
        s.handle("How much are the sneakers?")
        s.handle("I can pay 30k")  # below floor: counter 42,000
        r = s.handle("Okay, 40k")
        # Above floor, below asking and below the counter: the buyer's
        # price wins, MaiShago does not counter above it.
        self.assertEqual(s.agreed_price, 40000)
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(r.virtual_account["amount"], 40000)

    def test_offer_below_floor_countered_never_below_floor(self):
        s = self.session()
        s.handle("How much are the sneakers?")
        r = s.handle("I can pay 37,500")
        self.assertIsNone(s.agreed_price)
        self.assertEqual(s.state, State.HAGGLING)
        self.assertGreaterEqual(r.price, 38000)
        self.assertIsNone(s.virtual_account)

    def test_first_message_product_and_offer_at_floor(self):
        s = self.session()
        r = s.handle("Abeg, I fit pay 38k for the sneakers")
        self.assertEqual(s.agreed_price, 38000)
        self.assertEqual(s.state, State.AWAITING_PAYMENT)
        self.assertEqual(r.virtual_account["amount"], 38000)

    def test_first_message_product_and_below_floor_offer_counters(self):
        s = self.session()
        r = s.handle("I fit pay 30k for the sneakers")
        self.assertIsNone(s.agreed_price)
        self.assertEqual(s.state, State.HAGGLING)
        self.assertGreaterEqual(r.price, 38000)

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

    def test_last_price_ask_concedes_shrinking_above_floor(self):
        s = self.session()
        s.handle("Earbuds")
        s.handle("I want 3")
        prices = [75000]
        for ask in ("Last price?", "Whats the last price?",
                    "Last price?", "Last price?"):
            r = s.handle(ask)
            self.assertNotIn("my friend", r.text.lower())
            prices.append(r.price)
        drops = [a - b for a, b in zip(prices, prices[1:])]
        self.assertTrue(all(d > 0 for d in drops), prices)
        self.assertEqual(drops, sorted(drops, reverse=True))
        # Floor for 3 earbuds is 57,000: never reached or revealed.
        self.assertTrue(all(p > 57000 for p in prices))
        self.assertIsNone(s.agreed_price)

    def test_last_price_repeated_never_breaches_floor(self):
        s = self.session()
        s.handle("How much are the sneakers?")
        for _ in range(15):
            r = s.handle("Last price?")
            self.assertGreater(r.price, 38000)
        self.assertEqual(r.price, 38500)

    def test_walk_away_leaves_door_open(self):
        s = self.session()
        s.handle("How much be the sneakers?")
        r = s.handle("Too expensive, forget it, bye")
        self.assertEqual(r.state, State.WALKED_AWAY)
        r = s.handle("How much be the earbuds?")
        self.assertEqual((r.state, r.price), (State.QUOTE, 25000))

    def test_greeting_short_no_catalogue(self):
        # Catalogue shows once on chat load; a greeting must not repeat it.
        s = self.session()
        r = s.handle("Hello")
        self.assertNotIn("sneakers", r.text)
        self.assertNotIn("45,000", r.text)
        self.assertLessEqual(len(r.text.split()), 8)

    def test_quote_price_only_never_asks_what_buyer_can_pay(self):
        s = self.session()
        r = s.handle("How much are the sneakers?")
        self.assertIn("45,000", r.text)
        self.assertNotIn("?", r.text)
        for ask in ("what can you pay", "make me an offer",
                    "what works for you"):
            self.assertNotIn(ask, r.text.lower())


if __name__ == "__main__":
    unittest.main()
