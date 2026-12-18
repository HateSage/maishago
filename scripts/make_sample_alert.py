"""Generate sample bank-alert images (real + fake) for the demo.

Usage: python scripts/make_sample_alert.py
Writes samples/alert-real.png and samples/alert-fake.png.
These are clearly-labelled demo graphics, not imitations of any bank's UI.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def make(filename: str, amount: str, sender: str, ref: str) -> None:
    img = Image.new("RGB", (720, 420), "#ffffff")
    draw = ImageDraw.Draw(img)
    try:
        title = ImageFont.truetype("DejaVuSans-Bold.ttf", 34)
        body = ImageFont.truetype("DejaVuSans.ttf", 27)
        small = ImageFont.truetype("DejaVuSans.ttf", 20)
    except OSError:
        title = body = small = ImageFont.load_default()
    draw.rectangle([0, 0, 720, 84], fill="#075e54")
    draw.text((28, 22), "DEMO BANK — Credit Alert", fill="#ffffff", font=title)
    lines = [
        f"Amount: NGN {amount}",
        f"Sender: {sender}",
        "Bank: GTBank",
        "Date: 13/12/2026 12:55",
        f"Ref: {ref}",
    ]
    y = 120
    for line in lines:
        draw.text((28, y), line, fill="#1c2b21", font=body)
        y += 48
    draw.text((28, 378), "MaiShago demo sample — not a real bank alert",
              fill="#888888", font=small)
    SAMPLES.mkdir(exist_ok=True)
    img.save(SAMPLES / filename)
    print("wrote", SAMPLES / filename)


if __name__ == "__main__":
    make("alert-real.png", "39,500.00", "CHINEDU OKAFOR", "FT20261213OK")
    make("alert-fake.png", "9,500.00", "EMEKA FRAUD", "FTFAKE20261213")
