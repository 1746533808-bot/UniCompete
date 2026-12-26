import pytest

fitz = pytest.importorskip("fitz")

from parser import pdf_parser


def _make_pdf_bytes(lines):
    document = fitz.open()
    page = document.new_page()
    y = 72
    for line in lines:
        page.insert_text((72, y), line, fontsize=12)
        y += 20
    data = document.tobytes()
    document.close()
    return data


def test_extract_text_from_bytes_and_parse():
    data = _make_pdf_bytes(["Notice for Contest", "2026-03-01 - 2026-03-20"])
    text = pdf_parser.extract_text(data)
    assert "Notice for Contest" in text
    assert "2026-03-01" in text
    parsed = pdf_parser.parse_pdf(data)
    assert parsed["title"] == "Notice for Contest"
    assert parsed["registration_start"] == "2026-03-01"
    assert parsed["registration_end"] == "2026-03-20"
    assert parsed["requirements"] is None
    assert "Notice for Contest" in parsed["text"]


def test_extract_text_from_file_and_missing(tmp_path):
    data = _make_pdf_bytes(["Competition Notice"])
    path = tmp_path / "notice.pdf"
    path.write_bytes(data)
    assert "Competition Notice" in pdf_parser.extract_text(path)
    parsed = pdf_parser.parse_pdf(str(path))
    assert parsed["title"] == "Competition Notice"
    assert parsed["registration_start"] is None
    with pytest.raises(FileNotFoundError):
        pdf_parser.extract_text(tmp_path / "missing.pdf")


def test_extract_text_normalizes_whitespace():
    data = _make_pdf_bytes(["   Title with spaces   ", "", "Second line"])
    text = pdf_parser.extract_text(data)
    assert "\n" in text
    assert "Title with spaces" in text
    assert "Second line" in text
