"""OCR of scanned documents (requires the tesseract binary; skipped when it isn't installed)."""
import io
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import documents

pytestmark = pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")


def _scan(lines: list[str]) -> Image.Image:
    img = Image.new("RGB", (1240, 900), "white")
    d = ImageDraw.Draw(img)
    font = None
    for path in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"):
        try:
            font = ImageFont.truetype(path, 34)
            break
        except OSError:
            continue
    for i, line in enumerate(lines):
        d.text((60, 60 + i * 70), line, fill="black", font=font)
    return img


LINES = ["SALE DEED", "Document No: KA-BLR-2019-4471", "Vendor: Ramesh Kumar Gowda", "Purchaser: Anita Sharma",
         "Survey No: 42/1, Hebbal village", "Consideration Rs. 45,00,000"]


def test_scanned_pdf_is_ocrd():
    buf = io.BytesIO()
    _scan(LINES).save(buf, format="PDF", resolution=150)
    text, method = documents.extract_text(buf.getvalue(), "application/pdf", "deed-scan.pdf")
    assert method.startswith("tesseract:") and "eng" in method
    fields = documents.extract_fields(text)
    assert documents.classify(text) == "SALE_DEED"
    assert fields["survey_no"] == "42/1" and fields["registration_no"] == "KA-BLR-2019-4471"
    assert fields["vendor"] == "Ramesh Kumar Gowda" and fields["purchaser"] == "Anita Sharma" and "45,00,000" in fields["amount_inr"]


def test_phone_photo_image_is_ocrd():
    buf = io.BytesIO()
    _scan(LINES).resize((900, 650)).save(buf, format="JPEG", quality=70)
    text, method = documents.extract_text(buf.getvalue(), "image/jpeg", "photo.jpg")
    assert method.startswith("tesseract:") and "Survey" in text


def test_indian_script_digits_normalised():
    assert documents.normalise_digits("सर्वे नं. ४२/१, ೧೨") == "सर्वे नं. 42/1, 12"
    assert documents.classify("यह विक्रय पत्र है। विक्रेता और क्रेता") == "SALE_DEED"
    assert documents.classify("खतौनी की प्रति") == "KHATAUNI"


def test_village_field_extraction():
    assert documents.extract_fields("Survey No: 42/1, Hebbal village")["village"].lower() == "hebbal"
    assert documents.extract_fields("Village: Kengeri\nSurvey No. 7/2")["village"] == "Kengeri"
