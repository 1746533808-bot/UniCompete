from __future__ import annotations

from pathlib import Path

from parser.date_parser import extract_registration_window
from parser.html_parser import clean_text, extract_requirements


def _import_fitz():
    # PDF 解析是可选的辅助功能，延迟导入 PyMuPDF，未安装时只在使用该功能时提示。
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("未安装 PyMuPDF，请先执行 pip install PyMuPDF") from exc
    return fitz


def _normalize_pdf_text(raw: str) -> str:
    lines = [clean_text(line) for line in (raw or "").splitlines()]
    return "\n".join(line for line in lines if line)


def extract_text(source) -> str:
    fitz = _import_fitz()
    if isinstance(source, (bytes, bytearray)):
        document = fitz.open(stream=bytes(source), filetype="pdf")
    else:
        path = Path(source)
        if not path.exists():
            raise FileNotFoundError(f"PDF 文件不存在：{path}")
        document = fitz.open(str(path))
    try:
        chunks = [page.get_text("text") for page in document]
    finally:
        document.close()
    return _normalize_pdf_text("\n".join(chunks))


def parse_pdf(source, default_year: int | None = None) -> dict:
    text = extract_text(source)
    plain = " ".join(text.split())
    window = extract_registration_window(plain, default_year=default_year)
    lines = [line for line in text.splitlines() if line]
    title = lines[0][:120] if lines else ""
    return {
        "title": title,
        "text": text,
        "registration_start": window["start"],
        "registration_end": window["end"],
        "requirements": extract_requirements(plain),
    }
