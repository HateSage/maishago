"""CLI: scripted 2-minute demo + interactive buyer simulator."""
from __future__ import annotations

import argparse
from datetime import datetime

from .alerts import lagos_now
from .engine import Session

BUYER_NAME = "Chinedu Okafor"


def _stamp(now: datetime) -> str:
    return now.strftime("%d/%m/%Y %H:%M")


def demo_script(now: datetime | None = None) -> list[str]:
    now = now or lagos_now()
    return [
        "How much are the sneakers?",
        "I can pay 30k",
        "35k is my last price",
        "Let's do 37k",
        "Okay, 39,500. I will pay now",
        # Fake alert: edited amount + wrong sender.
        (f"Credit Alert: \u20a69,500.00 received from EMEKA FRAUD via "
         f"GTBank on {_stamp(now)}. Ref: FTFAKE20261213"),
        # Genuine alert.
        (f"Credit Alert: \u20a639,500.00 received from CHINEDU OKAFOR via "
         f"GTBank on {_stamp(now)}. Ref: FT20261213OK"),
    ]


def run_demo(print_fn=print) -> Session:
    """Run the PLAN.md demo end-to-end; returns the finished session."""
    session = Session(buyer_id="demo-buyer", expected_sender=BUYER_NAME)
    print_fn("=" * 62)
    print_fn("MaiShago demo, haggling + fake-alert shield (English by default)")
    print_fn("Sneakers: asking \u20a645,000 · seller floor \u20a638,000 (secret)")
    print_fn("=" * 62)
    for message in demo_script():
        print_fn(f"\nBuyer:    {message}")
        reply = session.handle(message)
        print_fn(f"MaiShago: {reply.text}")
        if reply.seller_notification:
            print_fn(f"\n\U0001f4e9 Seller notification: {reply.seller_notification}")
    print_fn("\n" + "-" * 62)
    print_fn(f"Final state: {session.state.value} · agreed "
              f"\u20a6{session.agreed_price:,} (floor \u20a638,000 never breached)")
    print_fn("States visited: " + " → ".join(session.state_history))
    assert session.agreed_price == 39500, session.agreed_price
    assert session.state.value == "done"
    return session


def run_va_demo(print_fn=print) -> Session:
    """Virtual-account demo: agree -> VA issued -> wrong amount flagged
    by the (mock) provider webhook -> exact amount verified -> release."""
    session = Session(buyer_id="demo-buyer", expected_sender=BUYER_NAME)
    print_fn("=" * 62)
    print_fn("MaiShago demo, virtual account payment (mock provider)")
    print_fn("No screenshot, no alert text: the provider webhook confirms.")
    print_fn("=" * 62)
    for message in demo_script()[:5]:          # haggle to agreement
        print_fn(f"\nBuyer:    {message}")
        reply = session.handle(message)
        print_fn(f"MaiShago: {reply.text}")
    va = session.virtual_account
    assert va is not None and va.amount == 39500
    print_fn(f"\n[Mock provider] One-time virtual account {va.account_number} "
             f"issued for exactly \u20a6{va.amount:,} (ref {va.reference})")

    print_fn("\n[Buyer transfers \u20a69,500, wrong amount]")
    reply = session.simulate_payment(amount=9500)
    print_fn(f"[Provider webhook] MaiShago: {reply.text}")
    assert reply.payment_result.status == "FLAGGED"
    assert session.state.value == "flagged"

    print_fn("\n[Buyer transfers exactly \u20a639,500]")
    reply = session.simulate_payment()
    print_fn(f"[Provider webhook] MaiShago: {reply.text}")
    if reply.seller_notification:
        print_fn(f"\n\U0001f4e9 Seller notification: {reply.seller_notification}")
    print_fn("\n" + "-" * 62)
    print_fn(f"Final state: {session.state.value} · agreed "
              f"\u20a6{session.agreed_price:,} · virtual account "
              f"{va.account_number} status={va.status}")
    print_fn("States visited: " + " \u2192 ".join(session.state_history))
    assert session.state.value == "done" and va.status == "paid"
    return session


def run_chat() -> None:
    print("MaiShago interactive simulator. Type buyer messages; "
          "'quit' to exit, 'reset' to start over.")
    print("After a deal: '/pay' simulates the provider webhook for the "
          "exact amount, '/pay 9500' simulates a wrong-amount transfer.")
    name = input("Buyer name (for alert sender check) [Chinedu Okafor]: ").strip()
    session = Session(buyer_id="cli-buyer",
                      expected_sender=name or BUYER_NAME)
    while True:
        try:
            message = input("\nBuyer: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if message.lower() in ("quit", "exit"):
            return
        if message.lower() == "reset":
            session = Session(buyer_id="cli-buyer",
                              expected_sender=name or BUYER_NAME)
            print("(new conversation)")
            continue
        if not message:
            continue
        if message.lower().startswith("/pay"):
            parts = message.split()
            amount = None
            if len(parts) > 1:
                try:
                    amount = int(parts[1].replace(",", ""))
                except ValueError:
                    print("(usage: /pay  or  /pay 9500)")
                    continue
            reply = session.simulate_payment(amount=amount)
            print(f"[Provider webhook] MaiShago: {reply.text}")
            if reply.seller_notification:
                print(f"\U0001f4e9 Seller notification: "
                      f"{reply.seller_notification}")
            continue
        reply = session.handle(message)
        print(f"MaiShago: {reply.text}")
        if reply.seller_notification:
            print(f"\U0001f4e9 Seller notification: {reply.seller_notification}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="maishago")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", help="run the scripted 2-minute demo")
    sub.add_parser("demo-va",
                   help="virtual-account demo (mock provider webhook)")
    sub.add_parser("chat", help="interactive buyer simulator")
    serve = sub.add_parser("serve", help="run the FastAPI backend")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    if args.command == "demo-va":
        run_va_demo()
    elif args.command == "chat":
        run_chat()
    elif args.command == "serve":
        import uvicorn
        uvicorn.run("maishago.app:app", host=args.host, port=args.port)
    else:
        run_demo()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
