"""
mcp_server/tools.py
MCP (Model Context Protocol) tool implementations:
  - scrape_url   : fetches and cleans web page content
  - read_pdf     : extracts text from a PDF file (bytes)
  - read_docx    : extracts text from a DOCX file (bytes)
  - save_artifact: persists a text artifact to disk
"""
from __future__ import annotations

import io
import os
from pathlib import Path
from typing import Optional

import html2text
import httpx
import PyPDF2
import structlog

log = structlog.get_logger()

ARTIFACTS_DIR = Path(os.getenv("ARTIFACTS_DIR", "./artifacts"))
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)


async def scrape_url(url: str, timeout: int = 15) -> dict:
    """
    Fetch a URL and convert its HTML to clean markdown text.
    Returns {"url": str, "content": str, "status_code": int}.
    """
    log.info("mcp.scrape_url", url=url)
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
            resp = await client.get(url, headers={"User-Agent": "JobCopilot/1.0"})
            resp.raise_for_status()

        converter = html2text.HTML2Text()
        converter.ignore_links = False
        converter.ignore_images = True
        converter.body_width = 0
        content = converter.handle(resp.text)

        return {"url": url, "content": content.strip(), "status_code": resp.status_code}
    except httpx.HTTPError as exc:
        log.error("mcp.scrape_url.error", url=url, error=str(exc))
        return {"url": url, "content": "", "status_code": getattr(exc.response, "status_code", 0)}


def read_pdf(file_bytes: bytes) -> dict:
    """
    Extract plain text from a PDF byte string.
    Returns {"text": str, "pages": int}.
    """
    log.info("mcp.read_pdf", size_bytes=len(file_bytes))
    reader = PyPDF2.PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        extracted = page.extract_text()
        if extracted:
            pages.append(extracted)
    text = "\n\n".join(pages)
    return {"text": text, "pages": len(reader.pages)}


def read_docx(file_bytes: bytes) -> dict:
    """
    Extract plain text from a DOCX byte string.
    Returns {"text": str, "paragraphs": int}.
    """
    log.info("mcp.read_docx", size_bytes=len(file_bytes))
    try:
        from docx import Document  # python-docx
        doc = Document(io.BytesIO(file_bytes))
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        text = "\n".join(paragraphs)
        return {"text": text, "paragraphs": len(paragraphs)}
    except Exception as exc:  # noqa: BLE001
        log.error("mcp.read_docx.error", error=str(exc))
        return {"text": "", "paragraphs": 0}


def save_artifact(filename: str, content: str, subdir: Optional[str] = None) -> dict:
    """
    Save a text artifact to ARTIFACTS_DIR (or a subdirectory).
    Returns {"path": str, "size_bytes": int}.
    """
    target_dir = ARTIFACTS_DIR / subdir if subdir else ARTIFACTS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / filename
    file_path.write_text(content, encoding="utf-8")
    log.info("mcp.save_artifact", path=str(file_path))
    return {"path": str(file_path), "size_bytes": len(content.encode())}
