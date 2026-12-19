"""FastAPI backend: WhatsApp Cloud API + Twilio webhooks, seller log, demo.

No live connection is made by default.  Outbound WhatsApp sending only
happens if the relevant provider credentials are configured (via secure
storage / environment, never in chat); otherwise replies are returned in
the webhook response and logged, which is what local testing and the
demo need.

Twilio note: the trial Tryout/sandbox flow does not deliver a direct
TwiML ``<Message>`` response, so when TWILIO_ACCOUNT_SID +
TWILIO_AUTH_TOKEN are set the reply is sent through Twilio's Messages
API instead and the webhook returns an empty TwiML response.  Without
credentials it falls back to TwiML (classic sandbox behaviour).
"""
from __future__ import annotations

import base64
import json
import logging
import os
import urllib.parse
import urllib.request
from xml.sax.saxutils import escape

logger = logging.getLogger(__name__)

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from .llm import get_phrasing_provider, llm_status
from .ocr import get_ocr_provider
from .payments import verify_paystack_signature
from .store import Store
from .web import (CHAT_HTML, DEMO_CHAT_HTML, MONITOR_HTML,
                  SELLER_LOG_HTML, SELLER_PRODUCTS_HTML)


def _reply_payload(buyer_id: str, reply) -> dict:
    return {
        "buyer_id": buyer_id,
        "reply": reply.text,
        "state": reply.state.value,
        "price": reply.price,
        "agreed_price": reply.agreed_price,
        "verdict": reply.verdict.status if reply.verdict else None,
        "verdict_reasons": reply.verdict.reasons if reply.verdict else [],
        "seller_notification": reply.seller_notification,
        "virtual_account": reply.virtual_account,
        "payment_status": (reply.payment_result.status
                           if reply.payment_result else None),
        "excess_amount": (reply.payment_result.excess_amount
                          if reply.payment_result
                          else reply.verdict.excess_amount
                          if reply.verdict else 0),
        "refund_due": bool(
            (reply.payment_result and reply.payment_result.overpaid)
            or (reply.verdict and reply.verdict.overpaid)),
    }


def _send_whatsapp_text(to: str, text: str) -> bool:
    """Send via WhatsApp Cloud API if configured; else no-op (local mode)."""
    token = os.environ.get("WHATSAPP_TOKEN", "").strip()
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    if not token or not phone_id:
        return False
    payload = json.dumps({
        "messaging_product": "whatsapp", "to": to,
        "type": "text", "text": {"body": text}}).encode()
    req = urllib.request.Request(
        f"https://graph.facebook.com/v21.0/{phone_id}/messages",
        data=payload,
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {token}"})
    try:
        with urllib.request.urlopen(req, timeout=10):
            return True
    except Exception:
        return False


DEFAULT_TWILIO_WHATSAPP_FROM = "whatsapp:+17372508034"


def _whatsapp_address(value: str) -> str:
    """Normalise a number to Twilio's ``whatsapp:+<E.164>`` form."""
    value = (value or "").strip()
    if value.lower().startswith("whatsapp:"):
        return "whatsapp:" + value.split(":", 1)[1].strip()
    return f"whatsapp:{value}"


def _twilio_api_transport(url: str, headers: dict, form: dict,
                          timeout: float) -> dict:
    """Default transport: form-encoded POST, parsed JSON response."""
    req = urllib.request.Request(
        url, data=urllib.parse.urlencode(form).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode() or "{}")


def _send_twilio_whatsapp_text(to: str, text: str,
                               transport=None) -> bool:
    """Send a WhatsApp reply via Twilio's Messages API.

    Returns True only if credentials are configured and Twilio accepted
    the message.  ``transport(url, headers, form, timeout) -> dict`` is
    injectable so tests never touch the network or real credentials.
    """
    account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    if not account_sid or not auth_token:
        return False
    sender = _whatsapp_address(
        os.environ.get("TWILIO_WHATSAPP_FROM", "").strip()
        or DEFAULT_TWILIO_WHATSAPP_FROM)
    url = (f"https://api.twilio.com/2010-04-01/Accounts/"
           f"{urllib.parse.quote(account_sid, safe='')}/Messages.json")
    basic = base64.b64encode(
        f"{account_sid}:{auth_token}".encode()).decode()
    headers = {"Authorization": f"Basic {basic}",
               "Content-Type": "application/x-www-form-urlencoded"}
    form = {"From": sender, "To": _whatsapp_address(to), "Body": text}
    try:
        (transport or _twilio_api_transport)(url, headers, form, 10.0)
        return True
    except Exception:
        # Never log credentials or the message body; caller falls back
        # to TwiML so classic sandbox setups still get a reply.
        logger.exception("Twilio Messages API send failed")
        return False


def _twilio_reply_response(buyer_id: str, text: str, transport=None):
    """API send + empty TwiML when configured, else TwiML reply."""
    if _send_twilio_whatsapp_text(buyer_id, text, transport=transport):
        return PlainTextResponse(
            "<?xml version='1.0' encoding='UTF-8'?><Response></Response>",
            media_type="application/xml")
    return PlainTextResponse(_twiml(text), media_type="application/xml")


def create_app(db_path: str | None = None, payment_provider=None,
               twilio_transport=None) -> FastAPI:
    store = Store(db_path or os.environ.get("MAISHAGO_DB", "maishago.db"),
                  payment_provider=payment_provider)
    ocr = get_ocr_provider()
    app = FastAPI(title="MaiShago")
    app.state.store = store
    app.state.ocr = ocr

    @app.get("/health")
    def health():
        provider = get_phrasing_provider()
        return {"status": "ok", "ocr": ocr.name,
                "llm": provider.name,
                "llm_model": getattr(provider, "model", None),
                "llm_last": llm_status(),
                "llm_configured": bool(
                    os.environ.get("GEMINI_API_KEY", "").strip()
                    or os.environ.get("MAISHAGO_LLM_API_KEY", "").strip()),
                "payment_provider": store.payment_provider.name,
                "twilio_reply_mode": (
                    "messages_api"
                    if os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
                    and os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
                    else "twiml")}

    @app.get("/", response_class=HTMLResponse)
    def seller_log():
        return SELLER_LOG_HTML

    @app.get("/demo", response_class=HTMLResponse)
    def demo_chat():
        return DEMO_CHAT_HTML

    @app.get("/chat", response_class=HTMLResponse)
    def chat_window():
        # Focused buyer chat on its own page (same tab), separate from the
        # landing tiles on /demo.
        return CHAT_HTML

    @app.get("/seller", response_class=HTMLResponse)
    def seller_products():
        return SELLER_PRODUCTS_HTML

    @app.get("/monitor", response_class=HTMLResponse)
    def monitor():
        return MONITOR_HTML

    @app.get("/api/monitor")
    def monitor_data():
        # First open on an empty DB seeds labelled demo buyers so the
        # dashboard is alive for judges; MAISHAGO_SEED_DEMO=0 disables.
        data = store.dashboard()
        if (data["summary"]["conversations"] == 0
                and os.environ.get("MAISHAGO_SEED_DEMO", "1") != "0"):
            store.seed_demo()
            data = store.dashboard()
        return data

    @app.post("/api/monitor/seed")
    def monitor_seed():
        return store.seed_demo()

    def _product_payload(p):
        return {"name": p.name, "asking_price": p.asking_price,
                "floor_price": p.floor_price, "stock": p.stock,
                "aliases": list(p.aliases)}

    @app.get("/api/products")
    def products():
        return [_product_payload(p) for p in store.catalogue()]

    @app.post("/api/products", status_code=201)
    async def add_product(request: Request):
        body = await request.json()
        try:
            product = store.add_product(
                body.get("name"), body.get("asking_price"),
                body.get("floor_price"), body.get("stock", 0),
                aliases=body.get("aliases"))
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        return _product_payload(product)

    @app.put("/api/products/{name}")
    async def update_product(name: str, request: Request):
        body = await request.json()
        try:
            product = store.update_product(
                name, asking_price=body.get("asking_price"),
                floor_price=body.get("floor_price"),
                stock=body.get("stock"), aliases=body.get("aliases"),
                new_name=body.get("new_name"))
        except ValueError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        if product is None:
            return JSONResponse({"detail": "product not found"},
                                status_code=404)
        return _product_payload(product)

    @app.delete("/api/products/{name}")
    def delete_product(name: str):
        if not store.delete_product(name):
            return JSONResponse({"detail": "product not found"},
                                status_code=404)
        return {"deleted": name}

    @app.get("/api/conversations")
    def conversations():
        return store.conversations()

    @app.post("/api/chat")
    async def chat(request: Request):
        body = await request.json()
        buyer_id = str(body.get("buyer_id") or "web-demo")
        message = str(body.get("message") or "")
        reply = store.handle_message(
            buyer_id, message,
            expected_sender=body.get("expected_sender") or None)
        return _reply_payload(buyer_id, reply)

    @app.post("/api/alert-image")
    async def alert_image(buyer_id: str = Form("web-demo"),
                          file: UploadFile = File(...)):
        """Alert screenshot upload -> OCR -> same matcher as pasted text."""
        data = await file.read()
        result = ocr.extract_text(data)
        if not result.text:
            session = store.get_session(buyer_id)
            text = session.templates.ask_alert_text(session.language)
            return {"buyer_id": buyer_id, "reply": text, "ocr_available": result.available,
                    "ocr_error": result.error, "verdict": None}
        reply = store.handle_message(buyer_id, result.text)
        payload = _reply_payload(buyer_id, reply)
        payload["ocr_text"] = result.text
        return payload

    # -- Mock virtual-account provider ---------------------------------------
    @app.post("/webhook/mock-payment")
    async def mock_payment_webhook(request: Request):
        """Simulated provider webhook (no real bank/API/credentials).

        Payload: {"event": "charge.success", "data": {"account_number": ...,
        "amount": 39500, "sender": ..., "order_reference": "MS-...",
        "transaction_reference": "..."}}.  Routed by account number /
        order reference, like a real provider callback.
        """
        body = await request.json()
        buyer_id, reply = store.handle_payment_webhook(
            body, buyer_id=body.get("buyer_id") or None)
        if reply is None:
            return JSONResponse(
                {"status": "FLAGGED",
                 "reasons": ["no order matches this virtual account"]},
                status_code=404)
        return _reply_payload(buyer_id, reply)

    @app.post("/api/simulate-payment")
    async def simulate_payment(request: Request):
        """Demo simulator button: buyer 'transfers' to the virtual account."""
        body = await request.json()
        buyer_id = str(body.get("buyer_id") or "web-demo")
        amount = body.get("amount")
        reply = store.simulate_payment(
            buyer_id, amount=int(amount) if amount is not None else None)
        return _reply_payload(buyer_id, reply)

    # -- Paystack Dedicated Virtual Account webhook -------------------------
    @app.post("/webhook/paystack")
    async def paystack_webhook(request: Request):
        """Signed Paystack webhook: charge.success -> amount check.

        Signature is verified on the raw body (Paystack-Signature whsec_
        or legacy x-paystack-signature) before anything is trusted.
        Underpayment is FLAGGED (goods not released), overpayment
        VERIFIES with the excess flagged for refund. Either way answered
        200 so Paystack does not retry a processed event.
        """
        raw = await request.body()
        secret_key = os.environ.get("PAYSTACK_SECRET_KEY", "").strip()
        webhook_secret = os.environ.get(
            "PAYSTACK_WEBHOOK_SECRET", "").strip()
        if secret_key or webhook_secret:
            if not verify_paystack_signature(
                    raw, request.headers, secret_key=secret_key,
                    webhook_secret=webhook_secret):
                return JSONResponse(
                    {"status": "FLAGGED",
                     "reasons": ["invalid Paystack webhook signature"]},
                    status_code=401)
        try:
            body = json.loads(raw.decode() or "{}")
        except (ValueError, UnicodeDecodeError):
            return JSONResponse({"status": "FLAGGED",
                                 "reasons": ["invalid JSON"]},
                                status_code=400)
        event = body.get("event")
        if event != "charge.success":
            # dedicatedaccount.assign.success/failed etc.: acknowledge;
            # account details are already stored at creation time.
            return {"status": "received", "event": event}
        buyer_id, reply = store.handle_payment_webhook(body)
        if reply is None:
            return {"status": "FLAGGED",
                    "reasons": ["no order matches this virtual account"]}
        payload = _reply_payload(buyer_id, reply)
        payload["status"] = reply.payment_result.status if reply.payment_result else None
        return payload

    # -- WhatsApp Cloud API -------------------------------------------------
    @app.get("/webhook/whatsapp")
    def whatsapp_verify(request: Request):
        params = request.query_params
        expected = os.environ.get("WHATSAPP_VERIFY_TOKEN", "maishago-verify")
        if (params.get("hub.mode") == "subscribe"
                and params.get("hub.verify_token") == expected):
            return PlainTextResponse(params.get("hub.challenge", ""))
        return PlainTextResponse("verification failed", status_code=403)

    @app.post("/webhook/whatsapp")
    async def whatsapp_message(request: Request):
        body = await request.json()
        replies = []
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for msg in value.get("messages", []):
                    buyer_id = msg.get("from", "unknown")
                    if msg.get("type") == "text":
                        text = msg.get("text", {}).get("body", "")
                        reply = store.handle_message(buyer_id, text)
                    elif msg.get("type") == "image":
                        # Media download needs WHATSAPP_TOKEN; without it we
                        # honestly ask for pasted text instead of faking OCR.
                        from .engine import Reply
                        session = store.get_session(buyer_id)
                        text = session.templates.ask_alert_text(session.language)
                        reply = Reply(text=text, state=session.state,
                                      price=session.current_offer,
                                      agreed_price=session.agreed_price)
                    else:
                        continue
                    _send_whatsapp_text(buyer_id, reply.text)
                    replies.append(_reply_payload(buyer_id, reply))
        return {"status": "received", "replies": replies}

    # -- Twilio WhatsApp sandbox ---------------------------------------------
    @app.post("/webhook/twilio")
    async def twilio_message(request: Request):
        form = await request.form()
        buyer_id = str(form.get("From", "twilio-unknown"))
        body_text = str(form.get("Body", "") or "")
        media_url = form.get("MediaUrl0")
        if media_url and not body_text:
            result = _ocr_from_url(str(media_url), ocr)
            if result and result.text:
                body_text = result.text
            else:
                session = store.get_session(buyer_id)
                text = session.templates.ask_alert_text(session.language)
                return _twilio_reply_response(
                    buyer_id, text, transport=twilio_transport)
        reply = store.handle_message(buyer_id, body_text)
        return _twilio_reply_response(
            buyer_id, reply.text, transport=twilio_transport)

    return app


def _ocr_from_url(url: str, ocr):
    try:
        with urllib.request.urlopen(url, timeout=10) as resp:
            return ocr.extract_text(resp.read())
    except Exception:
        return None


def _twiml(text: str) -> str:
    return ("<?xml version='1.0' encoding='UTF-8'?>"
            f"<Response><Message>{escape(text)}</Message></Response>")


app = create_app()
