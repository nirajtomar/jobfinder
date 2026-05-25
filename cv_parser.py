"""Download and extract text from a CV hosted on Google Drive."""

import re
import io
import requests
import pypdf
from docx import Document


def _drive_direct_url(link: str) -> str:
    """Convert any Google Drive sharing URL to a direct download URL."""
    file_id_match = re.search(r"/d/([a-zA-Z0-9_-]+)", link)
    if file_id_match:
        file_id = file_id_match.group(1)
        return f"https://drive.google.com/uc?export=download&id={file_id}"
    if "id=" in link:
        return link
    raise ValueError(f"Cannot extract file ID from Drive link: {link}")


def _extract_from_pdf(content: bytes) -> str:
    reader = pypdf.PdfReader(io.BytesIO(content))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())
    return "\n\n".join(pages)


def _extract_from_docx(content: bytes) -> str:
    doc = Document(io.BytesIO(content))
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    return "\n".join(paragraphs)


def download_and_parse(drive_link: str) -> str:
    """Download CV from Google Drive and return extracted text."""
    url = _drive_direct_url(drive_link)

    session = requests.Session()
    response = session.get(url, stream=True, timeout=30)

    # Google Drive may redirect to a virus-scan warning page for large files
    if "confirm=" in response.url or b"virus scan warning" in response.content[:500]:
        confirm_token = None
        for key, value in response.cookies.items():
            if key.startswith("download_warning"):
                confirm_token = value
                break
        if not confirm_token:
            m = re.search(r'confirm=([0-9A-Za-z_-]+)', response.text)
            if m:
                confirm_token = m.group(1)
        if confirm_token:
            response = session.get(url + f"&confirm={confirm_token}", stream=True, timeout=30)

    response.raise_for_status()
    content = response.content

    content_type = response.headers.get("Content-Type", "")
    if "pdf" in content_type or content[:4] == b"%PDF":
        return _extract_from_pdf(content)
    elif "word" in content_type or "openxml" in content_type or content[:2] == b"PK":
        return _extract_from_docx(content)
    else:
        try:
            return _extract_from_pdf(content)
        except Exception:
            return _extract_from_docx(content)
