import shutil

import pytest

from app.ingestion.parsers import UnsupportedFileTypeError, extract_text

RESUME_TEXT = "Jane Doe\nSenior Backend Engineer\nSkills: Python, FastAPI, AWS"


def _make_pdf(path):
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(path))
    text_obj = c.beginText(72, 720)
    for line in RESUME_TEXT.split("\n"):
        text_obj.textLine(line)
    c.drawText(text_obj)
    c.showPage()
    c.save()


def _make_docx(path):
    import docx

    document = docx.Document()
    for line in RESUME_TEXT.split("\n"):
        document.add_paragraph(line)
    document.save(str(path))


def _make_png(path):
    # Render with a larger, scalable font on a roomy canvas so Tesseract reads
    # the text reliably — the tiny default bitmap font OCRs poorly (e.g. "Jane"
    # -> "sane").
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=32)
    img = Image.new("RGB", (1000, 320), color="white")
    draw = ImageDraw.Draw(img)
    draw.multiline_text((25, 25), RESUME_TEXT, fill="black", font=font, spacing=12)
    img.save(str(path))


def test_extract_pdf(tmp_path):
    p = tmp_path / "r.pdf"
    _make_pdf(p)
    result = extract_text(p)
    assert result.ok
    assert "Jane Doe" in result.text


def test_extract_docx(tmp_path):
    p = tmp_path / "r.docx"
    _make_docx(p)
    result = extract_text(p)
    assert result.ok
    assert "FastAPI" in result.text


def test_parsed_text_is_capped(tmp_path, monkeypatch):
    # A small file can still contain a huge amount of text; the parser must cap
    # what it returns to bound memory/CPU on untrusted uploads.
    from app.ingestion import parsers

    monkeypatch.setattr(parsers, "MAX_PARSED_TEXT_CHARS", 50)
    p = tmp_path / "long.docx"
    _make_docx(p)
    import docx

    document = docx.Document()
    document.add_paragraph("A" * 5000)
    document.save(str(p))

    result = parsers.extract_text(p)
    assert result.ok
    assert len(result.text) <= 50


def test_unsupported_type_raises(tmp_path):
    p = tmp_path / "r.txt"
    p.write_text("hello")
    with pytest.raises(UnsupportedFileTypeError):
        extract_text(p)


def test_corrupt_pdf_is_graceful(tmp_path):
    p = tmp_path / "broken.pdf"
    p.write_bytes(b"not really a pdf")
    result = extract_text(p)
    assert result.ok is False
    assert result.error


@pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="tesseract OCR not installed"
)
def test_extract_image(tmp_path):
    # Real OCR functionality check: the rendered resume text must round-trip
    # back out through Tesseract, not merely parse without raising.
    p = tmp_path / "r.png"
    _make_png(p)
    result = extract_text(p)
    assert result.ok
    assert "Jane Doe" in result.text
    assert "Backend Engineer" in result.text
    assert "Python" in result.text
    assert "FastAPI" in result.text


def test_image_without_tesseract_is_graceful(tmp_path, monkeypatch):
    monkeypatch.setattr("app.ingestion.parsers.shutil.which", lambda _: None)
    p = tmp_path / "r.png"
    _make_png(p)
    result = extract_text(p)
    assert result.ok is False
    assert "Tesseract" in result.error
