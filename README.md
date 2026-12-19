# MaiShago 🛍️

**MaiShago dey shop, even when you dey sleep.**

**Live demo:** https://maishago.onrender.com/demo (no sign-in) · [Chat](https://maishago.onrender.com/chat) · [Seller monitor](https://maishago.onrender.com/monitor) · [Products](https://maishago.onrender.com/seller) · [Seller log](https://maishago.onrender.com/)

> Free-tier hosting sleeps when idle, so the first load can take up to a minute.

A WhatsApp AI agent for Nigerian online sellers that does the two things
existing storefront/bookkeeping tools don't:

1. **Haggles** in English by default, switching to Pidgin, Hausa, Yoruba or Igbo only when the buyer writes in that language — within a floor price
   the seller sets. The floor is enforced in code; the AI can never sell
   below it.
2. **Blocks fake transfer alerts** — verifies the payment alert against
   the agreed amount and sender before telling the seller to release goods.
3. **Seller monitor** — live dashboard at `/monitor`: active haggles
   (language, asking/floor/current/agreed), virtual-account payment
   status, sales today, flagged-payment count and an events feed,
   auto-refreshing every 10s. Seeded demo buyers on first open.
4. **Virtual account per deal** — on agreement MaiShago issues a
   dedicated virtual account for the agreed amount; the provider
   webhook confirms payment (underpayment flagged, exact payment
   verified, overpayment verified with the excess flagged for refund,
   seller told to release goods). No screenshot needed.
   Paystack Dedicated Virtual Accounts in production (env-key gated,
   signed webhooks); offline mock provider by default, so the demo
   needs no keys.


## Quick start (local, no WhatsApp needed)

```bash
git clone https://github.com/HateSage/maishago.git
cd maishago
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
#    /demo    -> demo landing page
#    /chat    -> buyer chat (minimal tap selections, typing always works)
#    /seller  -> seller products: add/edit/delete, asking price, secret floor, stock count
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
3. *"35k na my last"* → **₦41,000**. *"Make we do 37k"* → **₦40,500** (any offer at or above the ₦38,000 floor is accepted immediately and goes straight to payment).
4. *"Oya 39,500, I go pay now"* → **Deal at ₦39,500**, one-time virtual
   account (exact amount) + reference sent. In `demo-va`, a ₦9,500 transfer
   is ⚠️ flagged by the mock provider webhook and the exact ₦39,500
   transfer is ✅ verified → seller notified: *"Release goods."*
5. Buyer sends a **fake alert** (₦9,500, wrong sender) → ⚠️ **FLAGGED**, goods not released.
6. Buyer sends the **correct alert** → ✅ **VERIFIED**, seller notified: *"Release goods."*

The web demo at `/demo` links to the buyer chat at `/chat`, with minimal tap selections at each step (typing always works). Sellers manage products and stock at `/seller`; stock decrements only on a verified payment.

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
| `maishago/language.py` | English-default + Pidgin/Hausa/Igbo/Yoruba templates + language detection |
| `maishago/llm.py` | Optional LLM rephrasing (Gemini free tier or any OpenAI-compatible provider, env key); numbers validated, template fallback. Prices never touch the LLM |
| `maishago/ocr.py` | Pluggable OCR: pytesseract+tesseract if present, else honest stub asking buyer to paste alert text |
| `maishago/store.py` | SQLite: products (seeded), conversations, messages, orders, seen alert references |
| `maishago/app.py` | FastAPI: WhatsApp Cloud API webhook, Twilio webhook, `/api/chat`, `/api/alert-image`, `/webhook/paystack` (signed) + `/webhook/mock-payment` + `/api/simulate-payment`, seller log, demo simulator, `/monitor` |
| `maishago/payments.py` | Virtual-account providers behind one interface: Paystack DVA (customer + dedicated account per order, signed `charge.success` webhook, kobo exact-amount validation) and offline mock fallback. Duplicate settlement blocked, wrong amount never settles |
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
| `GEMINI_API_KEY` | Optional; enables Gemini rephrasing. Free key from Google AI Studio — add it in Render env, never commit it |
| `GEMINI_MODEL` | Optional; default `gemini-3.5-flash-lite` |
| `MAISHAGO_LLM_API_KEY` | Optional alternative; any OpenAI-compatible provider |
| `MAISHAGO_LLM_MODEL` / `MAISHAGO_LLM_BASE_URL` | Optional LLM model/endpoint |
| `MAISHAGO_PAYMENT_PROVIDER` | `auto` (default: Paystack if key set, else mock) / `mock` / `paystack` |
| `PAYSTACK_SECRET_KEY` | Paystack secret key (test or live); enables real DVAs |
| `PAYSTACK_WEBHOOK_SECRET` | `whsec_...` signing secret for `Paystack-Signature` (legacy `x-paystack-signature` uses the secret key) |
| `PAYSTACK_PREFERRED_BANK` | DVA bank slug (test mode: `test-bank`; verify live slug via Paystack Fetch Providers) |
| `PAYSTACK_SUBACCOUNT` | Optional subaccount code to settle/split into |
| `PAYSTACK_CUSTOMER_EMAIL_DOMAIN` | Optional; order-scoped buyer emails `<reference>@domain` |

The public demo is deployed on Render from this repo (`render.yaml`;
`Dockerfile` also included). Note the SQLite file needs a persistent
disk in production, or swap `store.py` for Postgres; on the free tier
seller-added products reset when the host restarts.

## Paystack virtual accounts (go-live checklist)

With no keys set, MaiShago uses the mock provider and everything runs
offline. To take real transfers:

1. Register the business on Paystack and complete their **go-live
   process** — Dedicated Virtual Accounts are only available to
   registered Nigerian/Ghanaian businesses that have gone live.
2. Put `PAYSTACK_SECRET_KEY` (and `PAYSTACK_WEBHOOK_SECRET`, generated
   under Developers → API configuration) in secure storage / host env.
   Never commit them, never paste them in chat.
3. Deploy the backend publicly and set the Paystack webhook URL to
   `https://<your-host>/webhook/paystack`. Signatures are verified on
   the raw body before anything is trusted; unsigned/forged events get
   `401`.
4. Test first with test keys (`preferred_bank` defaults to `test-bank`)
   and Paystack's demo bank, then switch to live keys and confirm the
   live `preferred_bank` slug via their Fetch Providers endpoint.
5. Know the shape of the product: a Paystack DVA is a **permanent
   account per customer**, capped at 1,000 accounts by default
   (increasable on review). MaiShago creates one customer per order so
   every deal gets its own account number tied to the exact amount —
   that consumes the cap per deal, and using a buyer's name/email/phone
   for DVA creation needs their express consent. Some business
   categories also require customer identity validation (BVN/bank
   account) before assignment.

On `charge.success`, MaiShago checks the receiver account and compares
`data.amount` (kobo) with the agreed price: exact payment, seller
notified "Release goods"; overpayment, verified with the excess
flagged for refund to the buyer; underpayment, flagged, goods stay
put, and the buyer can still pay the full amount. Duplicate webhooks are
idempotent; a second different payment to a settled account flags.

## WhatsApp setup

### Option A — Twilio WhatsApp sandbox (fastest to get running)
1. Create a free Twilio account, open **Messaging → Try it out → WhatsApp sandbox**.
2. Note the sandbox number and join code; send the join code from your phone.
3. Expose the backend publicly (deploy, or a tunnel like ngrok for testing).
4. In the sandbox settings, set **"When a message comes in"** to
   `https://<your-host>/webhook/twilio` (POST).
5. Set `TWILIO_ACCOUNT_SID` + `TWILIO_AUTH_TOKEN` in the host env
   (secure storage only, never in chat/repo). The trial Tryout flow
   receives the webhook but does **not** deliver a direct TwiML reply,
   so with credentials set MaiShago sends each reply through Twilio's
   Messages API (`From` defaults to `whatsapp:+17372508034`, override
   with `TWILIO_WHATSAPP_FROM`) and returns empty TwiML. Without
   credentials it falls back to a TwiML reply (classic sandbox).
6. Message the sandbox number — MaiShago replies on WhatsApp.
   `/health` reports `twilio_reply_mode` (`messages_api`/`twiml`).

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
  not a screenshot. That flow is built (`payments.py`, `demo-va`) with a
  Paystack DVA provider behind the same interface as the mock; it has
  not been run against live Paystack keys yet.
- **OCR** needs the tesseract binary + pytesseract (see `Dockerfile`
  comment); without them the buyer is asked to paste the alert text.
  WhatsApp image-media download also needs `WHATSAPP_TOKEN` configured.
- **Hausa/Yoruba templates** are simple functional phrasing and should get
  a native-speaker review; language detection is marker-based, not a model.
- **One seller** with a seeded catalogue (sneakers ₦45,000/₦38,000 floor,
  ankara, earbuds, phone case); the seller can add/edit products and stock
  at `/seller`. Multi-seller onboarding is future work.
- Without Paystack keys, demo bank details are placeholders from the
  mock provider (`MockPay Virtual Bank (demo)`, random 10-digit number
  per deal). With keys, real DVAs are issued per order (see the
  go-live checklist and the per-customer/cap caveats there).
- The web demo is deployed (link above) with the mock payment provider;
  no live payment has been taken yet, and WhatsApp replies need the
  Twilio or Meta credentials described above.

## AI tools and open source used

- **AI agents/tools:** Muse (Meta AI) for building, testing and reviewing
  the code, with every change checked against the test suite and the live
  demo; Google Gemini (`gemini-3.5-flash-lite`, optional, env-key gated)
  only rephrases replies in the running app. Prices, floor, stock and
  payment verdicts are decided in code before any phrasing, and numbers in
  rephrased text are validated, with template fallback on any failure.
- **Open-source libraries:** FastAPI, Uvicorn, python-multipart and Pillow
  (see `requirements.txt`); pytest and httpx for tests. Optional OCR uses
  pytesseract plus the tesseract binary when installed.
- **Design assets:** individual inline SVG icons from the Neat Icons free
  set (commercial use allowed, set not redistributed), and seller-monitor
  UI patterns adapted from AffectUI free MIT components
  (github.com/flohoeller/affectui). No copied site content or templates.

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
