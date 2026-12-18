"""OCR layer for alert screenshots -- pluggable, never faked.

If pytesseract *and* the tesseract binary are available, screenshots are
OCR'd and the extracted text feeds the same matcher as pasted text.
Otherwise the provider honestly reports that it cannot read the image and
the buyer is asked to paste the alert text instead.  No OCR result is ever
invented.
"""
from __future__ import annotations

import io
import shutil
from dataclasses import dataclass


@dataclass
class OCRResult:
    text: str | None
    available: bool
    error: str | None = None


class StubOCR:
    """Used when no OCR engine is installed."""

    name = "stub (no OCR engine installed)"

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        return OCRResult(
            text=None, available=False,
            error="No OCR engine available (install tesseract + pytesseract, "
                  "or a vision model). Ask the buyer to paste the alert text.")


class TesseractOCR:
    name = "tesseract"

    def extract_text(self, image_bytes: bytes) -> OCRResult:
        try:
            import pytesseract
            from PIL import Image
            image = Image.open(io.BytesIO(image_bytes))
            text = pytesseract.image_to_string(image).strip()
        except Exception as exc:  # unreadable image, missing binary, ...
            return OCRResult(text=None, available=True, error=str(exc))
        if not text:
            return OCRResult(text=None, available=True,
                             error="OCR found no text in the image.")
        return OCRResult(text=text, available=True)


def get_ocr_provider():
    try:
        import pytesseract  # noqa: F401
        from PIL import Image  # noqa: F401
    except ImportError:
        return StubOCR()
    if shutil.which("tesseract") is None:
        return StubOCR()
    return TesseractOCR()
