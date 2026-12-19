"""SQLite persistence: catalogue, conversations, orders, seen references."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone

from .alerts import AlertChecker, lagos_now
from .engine import Product, Session, default_catalogue
from .llm import get_phrasing_provider
from .payments import get_payment_provider

_SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    name TEXT PRIMARY KEY, asking_price INTEGER NOT NULL,
    floor_price INTEGER NOT NULL, stock INTEGER NOT NULL,
    aliases TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conversations (
    buyer_id TEXT PRIMARY KEY, state TEXT NOT NULL,
    session_json TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, buyer_id TEXT NOT NULL,
    role TEXT NOT NULL, text TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, buyer_id TEXT NOT NULL,
    product TEXT NOT NULL, agreed_price INTEGER NOT NULL,
    reference TEXT, alert_reference TEXT, verdict TEXT NOT NULL,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS seen_references (
    reference TEXT PRIMARY KEY, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS stock_deductions (
    reference TEXT PRIMARY KEY, product TEXT NOT NULL,
    quantity INTEGER NOT NULL, created_at TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Store:
    def __init__(self, db_path: str = "maishago.db", payment_provider=None):
        self.db_path = db_path
        # One provider per store: auto = Paystack if keys set, else mock.
        self.payment_provider = payment_provider or get_payment_provider()
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock, self._conn:
            self._conn.executescript(_SCHEMA)
        self.seed_catalogue()

    # -- catalogue ---------------------------------------------------------
    def seed_catalogue(self) -> None:
        with self._lock, self._conn:
            count = self._conn.execute(
                "SELECT COUNT(*) FROM products").fetchone()[0]
            if count == 0:
                for p in default_catalogue():
                    self._conn.execute(
                        "INSERT INTO products VALUES (?,?,?,?,?)",
                        (p.name, p.asking_price, p.floor_price, p.stock,
                         json.dumps(list(p.aliases))))

    def catalogue(self) -> list[Product]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM products ORDER BY name").fetchall()
        return [Product(r["name"], r["asking_price"], r["floor_price"],
                        r["stock"], tuple(json.loads(r["aliases"])))
                for r in rows]

    @staticmethod
    def _aliases_for(name: str, aliases) -> tuple[str, ...]:
        found = [str(a).strip().lower() for a in (aliases or [])
                 if str(a).strip()]
        base = name.strip().lower()
        for extra in (base, base[:-1] if base.endswith("s") else base):
            if extra and extra not in found:
                found.append(extra)
        return tuple(found)

    @staticmethod
    def _clean_product(name, asking_price, floor_price, stock) -> Product:
        name = str(name or "").strip()
        if not name:
            raise ValueError("product name is required")
        try:
            asking, floor, count = (int(asking_price), int(floor_price),
                                    int(stock))
        except (TypeError, ValueError):
            raise ValueError(
                "asking price, floor price and stock must be numbers")
        # Product validates 0 < floor <= asking and stock >= 0.
        return Product(name, asking, floor, count)

    def add_product(self, name, asking_price, floor_price, stock,
                    aliases=None) -> Product:
        product = self._clean_product(name, asking_price, floor_price,
                                      stock)
        product.aliases = self._aliases_for(product.name, aliases)
        with self._lock, self._conn:
            exists = self._conn.execute(
                "SELECT 1 FROM products WHERE lower(name)=lower(?)",
                (product.name,)).fetchone()
            if exists:
                raise ValueError(
                    f"a product called {product.name} already exists, "
                    "edit it instead")
            self._conn.execute(
                "INSERT INTO products VALUES (?,?,?,?,?)",
                (product.name, product.asking_price, product.floor_price,
                 product.stock, json.dumps(list(product.aliases))))
        return product

    def update_product(self, name: str, asking_price=None,
                       floor_price=None, stock=None, aliases=None,
                       new_name=None) -> Product | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM products WHERE lower(name)=lower(?)",
                (name,)).fetchone()
        if row is None:
            return None
        product = self._clean_product(
            new_name if new_name is not None else row["name"],
            row["asking_price"] if asking_price is None else asking_price,
            row["floor_price"] if floor_price is None else floor_price,
            row["stock"] if stock is None else stock)
        product.aliases = self._aliases_for(
            product.name,
            json.loads(row["aliases"]) if aliases is None else aliases)
        with self._lock, self._conn:
            clash = self._conn.execute(
                "SELECT 1 FROM products WHERE lower(name)=lower(?) "
                "AND lower(name)<>lower(?)",
                (product.name, row["name"])).fetchone()
            if clash:
                raise ValueError(
                    f"a product called {product.name} already exists")
            self._conn.execute(
                "UPDATE products SET name=?, asking_price=?, "
                "floor_price=?, stock=?, aliases=? WHERE name=?",
                (product.name, product.asking_price, product.floor_price,
                 product.stock, json.dumps(list(product.aliases)),
                 row["name"]))
        return product

    def delete_product(self, name: str) -> bool:
        with self._lock, self._conn:
            cur = self._conn.execute(
                "DELETE FROM products WHERE lower(name)=lower(?)", (name,))
        return cur.rowcount > 0

    def _deduct_stock_once(self, session: Session) -> None:
        """Decrement stock on verified payment, once per order ref.

        Called inside save_session's transaction. The deductions table
        makes provider retries and repeated saves idempotent.
        """
        if not session.product or not session.reference:
            return
        cur = self._conn.execute(
            "INSERT OR IGNORE INTO stock_deductions VALUES (?,?,?,?)",
            (session.reference, session.product.name,
             max(1, int(session.quantity or 1)), _now()))
        if cur.rowcount:
            self._conn.execute(
                "UPDATE products SET stock=max(0, stock-?) "
                "WHERE lower(name)=lower(?)",
                (max(1, int(session.quantity or 1)), session.product.name))

    # -- alert references --------------------------------------------------
    def alert_checker(self) -> AlertChecker:
        with self._lock:
            seen = {r[0] for r in self._conn.execute(
                "SELECT reference FROM seen_references")}
        return AlertChecker(seen=seen, on_verified=self._record_reference)

    def _record_reference(self, reference: str) -> None:
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT OR IGNORE INTO seen_references VALUES (?,?)",
                (reference, _now()))

    # -- conversations -----------------------------------------------------
    def get_session(self, buyer_id: str,
                    expected_sender: str | None = None) -> Session:
        with self._lock:
            row = self._conn.execute(
                "SELECT session_json FROM conversations WHERE buyer_id=?",
                (buyer_id,)).fetchone()
        if row:
            session = Session.from_dict(
                json.loads(row[0]), self.catalogue(), self.alert_checker(),
                phrasing=get_phrasing_provider(),
                payment_provider=self.payment_provider)
        else:
            session = Session(buyer_id=buyer_id, catalogue=self.catalogue(),
                              alert_checker=self.alert_checker(),
                              phrasing=get_phrasing_provider(),
                              payment_provider=self.payment_provider)
        if expected_sender:
            session.expected_sender = expected_sender
        return session

    def save_session(self, session: Session, buyer_text: str,
                     reply_text: str, verdict_status: str | None = None,
                     alert_reference: str | None = None) -> None:
        data = session.to_dict()
        with self._lock, self._conn:
            self._conn.execute(
                "INSERT INTO conversations VALUES (?,?,?,?) "
                "ON CONFLICT(buyer_id) DO UPDATE SET state=excluded.state, "
                "session_json=excluded.session_json, "
                "updated_at=excluded.updated_at",
                (session.buyer_id, session.state.value,
                 json.dumps(data), _now()))
            self._conn.executemany(
                "INSERT INTO messages (buyer_id, role, text, created_at) "
                "VALUES (?,?,?,?)",
                [(session.buyer_id, "buyer", buyer_text, _now()),
                 (session.buyer_id, "maishago", reply_text, _now())])
            if verdict_status and session.product and session.agreed_price:
                self._conn.execute(
                    "INSERT INTO orders (buyer_id, product, agreed_price, "
                    "reference, alert_reference, verdict, created_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (session.buyer_id, session.product.name,
                     session.agreed_price, session.reference,
                     alert_reference, verdict_status, _now()))
                if verdict_status == "VERIFIED":
                    self._deduct_stock_once(session)

    def handle_message(self, buyer_id: str, text: str,
                       expected_sender: str | None = None):
        """Load session, run engine, persist.  Returns the Reply."""
        session = self.get_session(buyer_id, expected_sender)
        reply = session.handle(text)
        self.save_session(
            session, text, reply.text,
            verdict_status=reply.verdict.status if reply.verdict else None,
            alert_reference=(reply.verdict.alert.reference
                             if reply.verdict and reply.verdict.alert else None))
        return reply

    # -- virtual-account payment (mock provider) ---------------------------
    def _save_payment_reply(self, session, reply, label: str):
        self.save_session(
            session, label, reply.text,
            verdict_status=reply.verdict.status if reply.verdict else None,
            alert_reference=(reply.verdict.alert.reference
                             if reply.verdict and reply.verdict.alert
                             else None))
        return reply

    def handle_payment_webhook(self, payload: dict,
                               buyer_id: str | None = None):
        """Route a (mock) provider webhook to the right conversation.

        Real providers identify the order by virtual account number /
        reference, so buyer_id is optional routing help for the demo.
        Returns (buyer_id, Reply); buyer_id is None if no session matches.
        """
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, dict):
            data = payload if isinstance(payload, dict) else {}
        if not buyer_id:
            auth = data.get("authorization") or {}
            buyer_id = self._find_buyer(
                data.get("account_number")
                or auth.get("receiver_bank_account_number"),
                data.get("order_reference"))
        if not buyer_id:
            return None, None
        session = self.get_session(buyer_id)
        reply = session.handle_payment_webhook(payload)
        amount = data.get("amount")
        label = (f"[payment webhook] \u20a6{amount:,}"
                 if isinstance(amount, (int, float))
                 else "[payment webhook]")
        return buyer_id, self._save_payment_reply(session, reply, label)

    def simulate_payment(self, buyer_id: str,
                         amount: int | None = None):
        """Offline simulator: fabricate + deliver a provider webhook."""
        session = self.get_session(buyer_id)
        reply = session.simulate_payment(amount=amount)
        paid = session.agreed_price if amount is None else amount
        label = (f"[simulated transfer] \u20a6{paid:,}"
                 if paid is not None else "[simulated transfer]")
        return self._save_payment_reply(session, reply, label)

    def _find_buyer(self, account_number, reference) -> str | None:
        with self._lock:
            rows = self._conn.execute(
                "SELECT buyer_id, session_json FROM conversations").fetchall()
        for r in rows:
            data = json.loads(r["session_json"])
            va = data.get("virtual_account") or {}
            if account_number and va.get("account_number") == str(account_number):
                return r["buyer_id"]
            if reference and data.get("reference") == reference:
                return r["buyer_id"]
        return None

    # -- seller monitoring dashboard ---------------------------------------
    def dashboard(self) -> dict:
        """Live seller-monitoring snapshot for /monitor (offline, local DB).

        Sales today = distinct VERIFIED order references created today
        (UTC date of the stored timestamp).  Payment status is derived
        from conversation state + virtual account + latest order verdict,
        so the monitor reflects the real engine, not a separate mock.
        """
        catalogue = {p.name: p for p in self.catalogue()}
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
            orders = [dict(o) for o in self._conn.execute(
                "SELECT * FROM orders ORDER BY id DESC")]
            messages = [dict(m) for m in self._conn.execute(
                "SELECT * FROM messages ORDER BY id DESC LIMIT 60")]
        today = datetime.now(timezone.utc).date().isoformat()
        latest_verdict: dict[str, dict] = {}
        for o in orders:                      # newest first
            latest_verdict.setdefault(o["buyer_id"], o)
        verified_today: dict[str, dict] = {}
        for o in orders:
            if o["verdict"] == "VERIFIED" and \
                    str(o["created_at"])[:10] == today:
                verified_today.setdefault(o["reference"] or str(o["id"]), o)
        flagged = [o for o in orders if o["verdict"] == "FLAGGED"]

        haggles, payments = [], []
        for r in rows:
            d = json.loads(r["session_json"])
            product = catalogue.get(d.get("product_name") or "")
            va = d.get("virtual_account") or None
            verdict = (latest_verdict.get(r["buyer_id"]) or {}).get("verdict")
            state = r["state"]
            excess = int((va or {}).get("excess_amount") or 0)
            if state in ("done", "verified") or verdict == "VERIFIED" \
                    and state == "done":
                pay_status = "verified"
                pay_label = ("Verified, release goods, refund excess "
                             f"₦{excess:,}" if excess > 0
                             else "Verified, release goods")
            elif state == "flagged":
                pay_status, pay_label = "flagged", "Flagged, do NOT release"
            elif va:
                pay_status = "va_issued"
                pay_label = "Virtual account issued, awaiting payment"
            elif state in ("quote", "haggling"):
                pay_status, pay_label = "negotiating", "Haggling, no payment yet"
            else:
                pay_status, pay_label = "none", "No payment yet"
            entry = {
                "buyer_id": r["buyer_id"], "state": state,
                "language": d.get("language") or "english",
                "product": d.get("product_name"),
                "quantity": int(d.get("quantity") or 1),
                "asking_price": (product.asking_price * int(d.get("quantity") or 1)
                                 if product else None),
                "floor_price": (product.floor_price * int(d.get("quantity") or 1)
                                if product else None),
                "current_offer": d.get("current_offer"),
                "last_buyer_offer": d.get("last_buyer_offer"),
                "agreed_price": d.get("agreed_price"),
                "rounds": d.get("rounds", 0),
                "reference": d.get("reference"),
                "virtual_account": va,
                "payment_status": pay_status,
                "payment_label": pay_label,
                "paid_amount": (va or {}).get("paid_amount"),
                "excess_amount": excess,
                "refund_due": excess if pay_status == "verified" else 0,
                "latest_verdict": verdict,
                "seller_notifications": d.get("seller_notifications", []),
                "updated_at": r["updated_at"],
            }
            if state not in ("greeting",):
                haggles.append(entry)
            if va or verdict or state in ("awaiting_payment", "flagged",
                                          "verified", "done"):
                payments.append(entry)

        events = []
        for o in orders[:30]:
            events.append({
                "at": o["created_at"], "kind": "payment",
                "level": "ok" if o["verdict"] == "VERIFIED" else "alert",
                "buyer_id": o["buyer_id"],
                "text": (f"{'✅ Payment verified' if o['verdict'] == 'VERIFIED' else '⚠️ Payment FLAGGED'}"
                         f", {o['product']} ₦{o['agreed_price']:,} "
                         f"(ref {o['reference'] or 'not yet'})"
                         + (" · Release goods" if o["verdict"] == "VERIFIED" else " · Goods NOT released")),
            })
        for m in messages:
            if m["role"] == "buyer":
                events.append({
                    "at": m["created_at"], "kind": "buyer", "level": "info",
                    "buyer_id": m["buyer_id"], "text": f"💬 {m['text'][:140]}"})
        events.sort(key=lambda e: e["at"], reverse=True)

        active = [h for h in haggles if h["state"] in
                  ("quote", "haggling", "awaiting_payment", "flagged")]
        return {
            "generated_at": _now(),
            "summary": {
                "sales_today_total": sum(o["agreed_price"]
                                         for o in verified_today.values()),
                "sales_today_count": len(verified_today),
                "active_haggles": len(active),
                "awaiting_payment": sum(1 for h in haggles
                                        if h["payment_status"] == "va_issued"),
                "flagged_blocked": len(flagged),
                "refunds_due_total": sum(h["refund_due"] for h in haggles),
                "refunds_due_count": sum(1 for h in haggles
                                         if h["refund_due"] > 0),
                "verified_total": len({o["reference"] or o["id"]
                                       for o in orders
                                       if o["verdict"] == "VERIFIED"}),
                "conversations": len(rows),
            },
            "products": [{"name": p.name, "asking_price": p.asking_price,
                          "floor_price": p.floor_price, "stock": p.stock}
                         for p in catalogue.values()],
            "haggles": haggles,
            "payments": payments,
            "events": events[:40],
            "orders": orders[:20],
        }

    def seed_demo(self) -> dict:
        """Idempotent demo seed: buyers in 5 languages across every state.

        Runs the real engine (haggle -> VA -> webhook), so the monitor
        shows genuine states.  Demo buyers are labelled demo-*; calling
        again does not duplicate them.
        """
        with self._lock:
            existing = {r[0] for r in self._conn.execute(
                "SELECT buyer_id FROM conversations")}
        if any(b.startswith("demo-monitor-") for b in existing):
            return {"seeded": False, "reason": "demo data already present"}
        stamp = lagos_now().strftime("%d/%m/%Y %H:%M")
        scripts = [
            # English (default), sneakers: full haggle -> VA -> wrong flagged -> exact verified
            ("demo-monitor-chinedu", "Chinedu Okafor",
             ["How much are the sneakers?", "I can pay 30k",
              "35k is my last price", "Let's do 37k",
              "Okay, 39,500. I will pay now"], [9500, None]),
            # Hausa, ankara: mid-haggle
            ("demo-monitor-aisha", "Aisha Bello",
             ["Sannu, ina son ankara, nawa ne?", "Zan biya 10000 kacal"], []),
            # Yoruba, earbuds: agreed, VA issued, wrong amount flagged
            ("demo-monitor-tunde", "Tunde Adeyemi",
             ["E ku ise, mo fe earbuds, elo ni?", "Mo ni 15000 naira nikan",
              "E jo, 18000 naira, mo gba", "18500 naira, e jo",
              "21500 naira, mo gba"], [5000]),
            # Igbo, phone case: agreed, awaiting payment
            ("demo-monitor-ngozi", "Ngozi Eze",
             ["Ndeewo, achoro m phone case, ego ole?",
              "Aga m akwuo 3000 naira", "5000 naira, aga m akwuo ugbu a"], []),
            # English, ankara: verified sale today via alert text
            ("demo-monitor-sarah", "Sarah Johnson",
             ["Hello, how much is the ankara fabric?",
              "I can pay 13000", "Okay I accept, I will pay now",
              f"Credit Alert: ₦17,500.00 received from SARAH JOHNSON via "
              f"GTBank on {stamp}. Ref: FTDEMO{int(datetime.now().timestamp())}"],
             []),
            # Pidgin, earbuds: still haggling hard
            ("demo-monitor-emeka", "Emeka Obi",
             ["How much be the earbuds?", "I get 12k abeg, na wetin dey my hand"],
             []),
        ]
        for buyer_id, sender, messages, payments in scripts:
            for msg in messages:
                self.handle_message(buyer_id, msg, expected_sender=sender)
            for amount in payments:
                self.simulate_payment(buyer_id, amount=amount)
        return {"seeded": True, "buyers": [s[0] for s in scripts]}


    # -- seller log --------------------------------------------------------
    def conversations(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM conversations ORDER BY updated_at DESC"
            ).fetchall()
            orders = self._conn.execute(
                "SELECT * FROM orders ORDER BY id DESC").fetchall()
        convs = []
        for r in rows:
            data = json.loads(r["session_json"])
            convs.append({
                "buyer_id": r["buyer_id"], "state": r["state"],
                "product": data.get("product_name"),
                "current_offer": data.get("current_offer"),
                "agreed_price": data.get("agreed_price"),
                "reference": data.get("reference"),
                "virtual_account": data.get("virtual_account"),
                "language": data.get("language"),
                "history": data.get("history", []),
                "seller_notifications": data.get("seller_notifications", []),
                "updated_at": r["updated_at"],
            })
        return {"conversations": convs,
                "orders": [dict(o) for o in orders]}
