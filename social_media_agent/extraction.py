from __future__ import annotations

import re
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree


class ExtractionError(RuntimeError):
    pass


def extract_text(path: str | Path) -> str:
    file_path = Path(path)
    suffix = file_path.suffix.lower()
    if suffix == ".docx":
        return extract_docx_text(file_path)
    if suffix == ".pptx":
        return extract_pptx_text(file_path)
    if suffix == ".pdf":
        return extract_pdf_text(file_path)
    raise ExtractionError(f"Unsupported attachment type: {suffix}")


def extract_docx_text(path: Path) -> str:
    try:
        from docx import Document  # type: ignore

        document = Document(str(path))
        parts = [paragraph.text for paragraph in document.paragraphs if paragraph.text]
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        text = _normalize_text("\n".join(parts))
        if text:
            return text
    except Exception:
        pass

    with zipfile.ZipFile(path) as archive:
        names = ["word/document.xml"]
        names.extend(
            name
            for name in archive.namelist()
            if name.startswith("word/header") or name.startswith("word/footer")
        )
        parts = []
        for name in names:
            if name in archive.namelist():
                parts.extend(_text_nodes(archive.read(name)))
    return _normalize_text("\n".join(parts))


def extract_pptx_text(path: Path) -> str:
    try:
        from pptx import Presentation  # type: ignore

        presentation = Presentation(str(path))
        slides = []
        for index, slide in enumerate(presentation.slides, start=1):
            parts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    parts.append(shape.text)
            text = _normalize_text("\n".join(parts))
            if text:
                slides.append(f"Slide {index}\n{text}")
        extracted = _normalize_text("\n\n".join(slides))
        if extracted:
            return extracted
    except Exception:
        pass

    with zipfile.ZipFile(path) as archive:
        slide_names = sorted(
            name
            for name in archive.namelist()
            if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
        )
        slides = []
        for index, name in enumerate(slide_names, start=1):
            text = _normalize_text("\n".join(_text_nodes(archive.read(name))))
            if text:
                slides.append(f"Slide {index}\n{text}")
    return _normalize_text("\n\n".join(slides))


def extract_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise ExtractionError(
            "PDF extraction requires pypdf. Install it or run with the bundled Codex Python."
        ) from exc

    reader = PdfReader(str(path))
    pages = []
    for index, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        text = _normalize_text(text)
        if text:
            pages.append(f"Page {index}\n{text}")
    return _normalize_text("\n\n".join(pages))


def _text_nodes(xml_bytes: bytes) -> list[str]:
    root = ElementTree.fromstring(xml_bytes)
    text = []
    for node in root.iter():
        if node.tag.endswith("}t") and node.text:
            text.append(node.text)
    return text


def _normalize_text(text: Any) -> str:
    value = str(text or "")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = re.sub(r"[ \t]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()
