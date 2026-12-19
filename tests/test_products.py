import os
import tempfile
import unittest

from fastapi.testclient import TestClient

from maishago.app import create_app


class ProductAndChatWindowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.client = TestClient(
            create_app(db_path=os.path.join(self.tmp.name, "t.db")))

    def tearDown(self):
        self.tmp.cleanup()

    def chat(self, buyer, message):
        return self.client.post("/api/chat", json={
            "buyer_id": buyer, "message": message}).json()

    def stock(self, name):
        products = self.client.get("/api/products").json()
        return next(p["stock"] for p in products if p["name"] == name)

    def test_chat_is_its_own_window_separate_from_landing(self):
        landing = self.client.get("/demo").text
        self.assertIn("Open chat", landing)
        # Chat is a separate page but opens in the same tab, never a
        # new tab every time.
        self.assertIn('href="/chat"', landing)
        self.assertNotIn('target="_blank"', landing)
        self.assertNotIn('id="phone"', landing)
        chat = self.client.get("/chat")
        self.assertEqual(chat.status_code, 200)
        self.assertIn('id="phone"', chat.text)
        # No option buttons at all: MaiShago lists options as text
        # in its messages and the customer types their decision.
        self.assertNotIn('id="chips"', chat.text)
        self.assertNotIn('id="quick"', chat.text)
        self.assertNotIn('onclick="quick(this)"', chat.text)
        self.assertNotIn('target="_blank"', chat.text)
        self.assertNotIn("showOptions", chat.text)
        self.assertNotIn('className="options"', chat.text)
        for needle in ("productListText",
                       "showPayButtons", "pay agreed amount",
                       'id="msg"'):  # manual typing stays
            self.assertIn(needle, chat.text)
        # No examples and no duplicate price bubble after a quote.
        self.assertNotIn("for example", chat.text)
        self.assertNotIn("haggleText", chat.text)
        # Catalogue once on load only: show() must not auto-append it
        # after a reply (that made Hello repeat the list twice).
        self.assertNotIn("else showProducts()", chat.text)
        self.assertEqual(chat.text.count("showProducts();"), 2)
        # Pay buttons are tap-to-send and only appear after agreement.
        self.assertNotIn("paymentText", chat.text)
        self.assertIn('d.state==="awaiting_payment"', chat.text)
        self.assertIn("showPayButtons();", chat.text)
        for label in ("Pay agreed amount", "underpay",
                      "Overpay agreed amount", "Send fake alert",
                      "Send correct alert"):
            self.assertIn(label, chat.text)
        self.assertNotIn("doneText", chat.text)
        self.assertNotIn("Floor held", chat.text)  # no landing tiles
        self.assertNotIn("---", chat.text)

    def test_seller_page_has_add_product_form(self):
        page = self.client.get("/seller")
        self.assertEqual(page.status_code, 200)
        for needle in ("Add a product", "p-name", "p-asking",
                       "p-floor", "p-stock", "Products in the shop"):
            self.assertIn(needle, page.text)
        self.assertNotIn("---", page.text)

    def test_add_edit_delete_product(self):
        r = self.client.post("/api/products", json={
            "name": "leather sandals", "asking_price": 15000,
            "floor_price": 11000, "stock": 7,
            "aliases": ["sandals", "slippers"]})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["stock"], 7)
        dup = self.client.post("/api/products", json={
            "name": "Leather Sandals", "asking_price": 1,
            "floor_price": 1, "stock": 1})
        self.assertEqual(dup.status_code, 400)
        bad = self.client.post("/api/products", json={
            "name": "bad", "asking_price": 1000,
            "floor_price": 2000, "stock": 1})
        self.assertEqual(bad.status_code, 400)
        r = self.client.put("/api/products/leather sandals", json={
            "asking_price": 16000, "floor_price": 12000, "stock": 9})
        self.assertEqual(r.json()["stock"], 9)
        self.assertEqual(r.json()["asking_price"], 16000)
        self.assertEqual(
            self.client.put("/api/products/nope", json={"stock": 1})
            .status_code, 404)
        self.assertEqual(
            self.client.delete("/api/products/leather sandals")
            .status_code, 200)
        self.assertNotIn("leather sandals",
                         [p["name"] for p in
                          self.client.get("/api/products").json()])

    def test_chat_haggles_seller_product_at_its_floor(self):
        self.client.post("/api/products", json={
            "name": "leather sandals", "asking_price": 15000,
            "floor_price": 11000, "stock": 3, "aliases": ["sandals"]})
        reply = self.chat("buyer-1", "How much are the sandals?")
        self.assertIn("15,000", reply["reply"])
        reply = self.chat("buyer-1", "I can pay 5k")
        self.assertGreaterEqual(reply["price"], 11000)

    def test_out_of_stock_and_quantity_cap(self):
        self.client.put("/api/products/sneakers", json={"stock": 0})
        reply = self.chat("buyer-2", "How much are the sneakers?")
        self.assertIn("out of stock", reply["reply"].lower())
        self.assertIn("ankara", reply["reply"].lower())
        self.client.put("/api/products/phone case", json={"stock": 2})
        reply = self.chat("buyer-3", "I need 10 phone cases")
        self.assertIn("Only 2 left", reply["reply"])
        self.assertIn("12,000", reply["reply"])

    def test_stock_decrements_once_on_verified_payment(self):
        before = self.stock("sneakers")
        self.chat("buyer-4", "How much are the sneakers?")
        self.chat("buyer-4", "Okay I accept, I will pay now")
        under = self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-4", "amount": 9500}).json()
        self.assertEqual(under["verdict"], "FLAGGED")
        self.assertEqual(self.stock("sneakers"), before)
        paid = self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-4", "amount": None}).json()
        self.assertEqual(paid["verdict"], "VERIFIED")
        self.assertEqual(self.stock("sneakers"), before - 1)
        # Provider retry must not deduct twice.
        self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-4", "amount": None})
        self.assertEqual(self.stock("sneakers"), before - 1)

    def test_quantity_decrements_stock(self):
        before = self.stock("ankara fabric (6 yards)")
        self.chat("buyer-5", "I need 3 ankara fabrics")
        self.chat("buyer-5", "Okay I accept, I will pay now")
        paid = self.client.post("/api/simulate-payment", json={
            "buyer_id": "buyer-5", "amount": None}).json()
        self.assertEqual(paid["verdict"], "VERIFIED")
        self.assertEqual(self.stock("ankara fabric (6 yards)"),
                         before - 3)


if __name__ == "__main__":
    unittest.main()
