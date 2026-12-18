# MaiShago 🛍️

**MaiShago dey shop, even when you dey sleep.**

A WhatsApp AI agent for Nigerian online sellers that does the two things
existing storefront/bookkeeping tools don't:

1. **Haggles** in Pidgin, Hausa, Yoruba or English — within a floor price
   the seller sets. The floor is enforced in code; the AI can never sell
   below it.
2. **Blocks fake transfer alerts** — verifies the payment alert against
   the agreed amount and sender before telling the seller to release goods.
3. **Seller monitor** — live dashboard at `/monitor`: active haggles
   (language, asking/floor/current/agreed), virtual-account payment
   status, sales today, flagged-payment count and an events feed,
   auto-refreshing every 3s. Seeded demo buyers on first open.
4. **Virtual account per deal (mock provider)** — on agreement MaiShago
   issues a one-time virtual account for the exact agreed amount; a
   simulated provider webhook confirms payment (wrong amount → flagged,
   exact amount → verified, seller told to release goods). No screenshot
   needed. Mock only: no real bank, API or credentials.


## Quick start (local, no WhatsApp needed)

```bash
cd ~/workspace/maishago
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 1) Scripted 2-minute demo in the terminal
.venv/bin/python -m maishago demo

# 1b) Virtual-account demo (mock provider webhook: wrong amount flagged,
#     exact amount verified -> "Release goods")
.venv/bin/python -m maishago demo-va

# 2) Interactive buyer simulator (type your own haggle; after a deal,
#    /pay simulates the exact-amount webhook, /pay 9500 a wrong amount)
.venv/bin/python -m maishago chat

# 3) Web backend + WhatsApp-style chat simulator + seller log
.venv/bin/python -m maishago serve          # http://127.0.0.1:8000
#    /demo    -> chat simulator (works offline, judge-proof)
#    /monitor -> seller monitoring dashboard (live haggles, floor,
#                virtual-account status, sales today, events; seeds
#                labelled demo buyers on first open of an empty DB,
#                MAISHAGO_SEED_DEMO=0 disables)
#    /        -> seller log (conversations, agreed prices, verdicts)

# Tests
.venv/bin/python -m pytest tests -q
```

The core engine (`engine.py`, `alerts.py`, `language.py`) is pure Python
with zero dependencies — the demo and core tests run on a bare Python 3.10+.

## The demo script (2 minutes)

1. Buyer: *"How much be the sneakers?"* → MaiShago quotes **₦45,000**.
2. Buyer: *"I get 30k abeg"* → counters **₦42,000** (floor is a secret ₦38,000).
3. *"35k na my last"* → **₦41,000**. *"Make we do 38k"* → **₦40,500**.
4. *"Oya 39,500, I go pay now"* → **Deal at ₦39,500**, one-time virtual
   account (exact amount) + reference sent. In `demo-va`, a ₦9,500 transfer
   is ⚠️ flagged by the mock provider webhook and the exact ₦39,500
   transfer is ✅ verified → seller notified: *"Release goods."*
5. Buyer sends a **fake alert** (₦9,500, wrong sender) → ⚠️ **FLAGGED**, goods not released.
6. Buyer sends the **correct alert** → ✅ **VERIFIED**, seller notified: *"Release goods."*

The web simulator at `/demo` has one-tap buttons for every step.

## Architecture

```
Buyer message (WhatsApp / Twilio / web simulator / CLI)
        │
        ▼
┌─────────────────┐   price decisions    ┌──────────────────┐
│ Negotiation     │ ───────────────────▶ │ Language layer   │
│ engine (code)   │   finished numbers   │ templates / LLM  │
│ floor, shrinking│                      │ phrasing only    │
│ concessions,    │                      └──────────────────┘
│ state machine   │
└────────┬────────┘
         │ agreed price
         ▼
┌─────────────────┐   alert text (pasted or OCR'd)
│ Fake-alert      │ ◀── OCR layer (tesseract if installed,
│ checker         │     honest stub otherwise — never faked)
│ amount/sender/  │
│ stale/duplicate │
└────────┬────────┘
         ▼
 VERIFIED → seller notification "Release goods"
 FLAGGED  → reasons to buyer, goods stay put
```

| File | What it does |
|---|---|
| `maishago/engine.py` | Catalogue, state machine (greeting → quote → haggling → agreed → awaiting payment → verified/flagged → done), floor enforcement, shrinking concessions (20%→15%→10%→5% of gap), max rounds → final offer, walk-away, offer parsing (`30k`, `₦30,000`, `thirty thousand`, …) |
| `maishago/alerts.py` | Alert text parser (amount/sender/bank/date/reference) + matcher: wrong amount, wrong sender, stale (>24h), future-dated, duplicate reference → FLAGGED with reasons |
| `maishago/language.py` | Pidgin/English/Hausa/Yoruba templates + language detection |
| `maishago/llm.py` | Optional LLM rephrasing (env key); numbers validated, template fallback. Prices never touch the LLM |
| `maishago/ocr.py` | Pluggable OCR: pytesseract+tesseract if present, else honest stub asking buyer to paste alert text |
| `maishago/store.py` | SQLite: products (seeded), conversations, messages, orders, seen alert references |
| `maishago/app.py` | FastAPI: WhatsApp Cloud API webhook, Twilio webhook, `/api/chat`, `/api/alert-image`, `/webhook/mock-payment` + `/api/simulate-payment`, seller log, demo simulator |
| `maishago/payments.py` | Mock virtual-account provider: unique one-time account per deal + exact amount, simulated provider webhook, validation (exact amount, order reference, duplicate settlement). No real bank/API/credentials |
| `maishago/cli.py` | `demo` / `demo-va` / `chat` (`/pay [amount]` simulates webhook) / `serve` commands |
| `samples/` | Sample real/fake alert texts + generated demo alert images |
| `scripts/make_sample_alert.py` | Regenerate the sample alert images (PIL) |

## Configuration

Copy `.env.example` and set values in your environment / host settings.
**Tokens go through secure storage — never paste them in chat, never commit them.**

| Variable | Purpose |
|---|---|
| `MAISHAGO_DB` | SQLite path (default `maishago.db`) |
| `WHATSAPP_VERIFY_TOKEN` | String you invent; must match the Meta webhook setup |
| `WHATSAPP_TOKEN` | Meta Cloud API access token (live sending only) |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta phone number ID (live sending only) |
| `MAISHAGO_LLM_API_KEY` | Optional; enables LLM rephrasing (OpenAI-compatible) |
| `MAISHAGO_LLM_MODEL` / `MAISHAGO_LLM_BASE_URL` | Optional LLM model/endpoint |

Deployment configs are included but **nothing is deployed**: `Dockerfile`
and `render.yaml` (Render/Railway-style). Note the SQLite file needs a
persistent disk in production, or swap `store.py` for Postgres.

## WhatsApp setup (what Abdullahi must do)

### Option A — Twilio WhatsApp sandbox (fastest to get running)
1. Create a free Twilio account, open **Messaging → Try it out → WhatsApp sandbox**.
2. Note the sandbox number and join code; send the join code from your phone.
3. Expose the backend publicly (deploy, or a tunnel like ngrok for testing).
4. In the sandbox settings, set **"When a message comes in"** to
   `https://<your-host>/webhook/twilio` (POST).
5. Message the sandbox number — MaiShago replies. No tokens needed in code
   for sandbox replies (TwiML).

### Option B — WhatsApp Cloud API (Meta, production path)
1. Create a Meta developer app → add the **WhatsApp** product.
2. Use the free test number first; add your phone as a test recipient.
3. In **WhatsApp → Configuration**, set the webhook callback URL to
   `https://<your-host>/webhook/whatsapp` and the verify token to the same
   string as `WHATSAPP_VERIFY_TOKEN`; subscribe to `messages`.
4. Copy the **access token** and **phone number ID** into secure storage /
   host env vars (`WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`) — never in chat.
5. For a real seller number: business verification in Meta Business Suite
   (can take days — start early), then register the number.

Until then everything runs locally: CLI demo, web simulator, seller log.

## Honest limitations

- **Alert checking is a first line of defence, not proof of payment.** It
  parses alert *text* (pasted or OCR'd) and matches amount/sender/date/
  reference, catching edited amounts, wrong senders and reused alerts.
  A determined scammer can fabricate a matching text. The production
  upgrade is bank-verified confirmation: a virtual account per order
  (Paystack/Flutterwave webhook) so confirmation comes from the bank,
  not a screenshot. That flow is now built against a **mock provider**
  (`payments.py`, `demo-va`) — swapping in a real provider means issuing
  the account via their API and verifying webhook signatures; the
  validation logic stays the same.
- **OCR** needs the tesseract binary + pytesseract (see `Dockerfile`
  comment); without them the buyer is asked to paste the alert text.
  WhatsApp image-media download also needs `WHATSAPP_TOKEN` configured.
- **Hausa/Yoruba templates** are simple functional phrasing and should get
  a native-speaker review; language detection is marker-based, not a model.
- **One seller, seeded catalogue** (sneakers ₦45,000/₦38,000 floor, ankara,
  earbuds, phone case). Multi-seller onboarding is future work.
- Demo bank details in messages are placeholders: the virtual account is
  issued by the mock provider (`MockPay Virtual Bank (demo)`, random
  10-digit number per deal).
- No real payments are taken by this code, and nothing is deployed.

## Tests

```bash
.venv/bin/python -m pytest tests -q
```

Covers: floor never breached across 300 random haggling sequences,
shrinking concessions, agreement/payment flow, walk-away, offer parsing,
alert parsing, flagged fake alerts (wrong amount/sender/duplicate/stale),
verified correct alert, reference persistence, scripted demo end-to-end,
and API smoke tests (webhook verify, chat flow, seller log, Twilio TwiML,
image-upload fallback).
