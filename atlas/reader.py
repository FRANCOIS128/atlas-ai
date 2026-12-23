"""Read untrusted bytes from stdin. Only structured extraction results go to stdout."""

import json
import re
import resource
import sys
from io import BytesIO

MAX_CHARS = 800 * 4096


def pdf(raw):
    import pymupdf

    pymupdf.TOOLS.mupdf_display_errors(False)
    pymupdf.TOOLS.mupdf_display_warnings(False)
    parts, missing = [], []
    with pymupdf.open(stream=raw, filetype="pdf") as doc:
        if not doc.is_pdf or doc.needs_pass or doc.is_repaired or not len(doc):
            return {"status": 422, "error": "Re-export the PDF without damage or encryption."}
        if len(doc) > 500:
            return {"status": 413, "error": "Split the PDF into at most 500 pages per upload."}
        remaining = MAX_CHARS
        for number, page in enumerate(doc, 1):
            text = page.get_text("text", sort=True).strip()
            if not text:
                missing.append(number)
                continue
            remaining -= len(text)
            if remaining < 0:
                return {"status": 413, "error": "Too much extracted text. Split the PDF."}
            parts.append({"page": number, "section": "", "text": text})
    if not parts:
        return {"status": 422, "error": {"code": "needs_ocr", "pages": missing}}
    return {"parts": parts, "ocr_pages": missing}


class NestedTable(Exception):
    pass


def word_blocks(document):
    from docx.text.paragraph import Paragraph

    for element in document.iter_inner_content():
        if isinstance(element, Paragraph):
            style = element.style
            heading = (
                re.fullmatch(r"Heading ?([1-9])", style.name, re.IGNORECASE) if style else None
            )
            if not heading and style:
                heading = re.fullmatch(r"Heading([1-9])", style.style_id, re.IGNORECASE)
            yield int(heading[1]) if heading else 0, element.text
        else:
            seen = set()
            for row in element.rows:
                values = []
                for cell in row.cells:
                    # Word's layout grid repeats a merged cell at each covered position.
                    if cell._tc in seen:
                        continue
                    seen.add(cell._tc)
                    if cell.tables:
                        raise NestedTable
                    if cell.text.strip():
                        values.append(cell.text.strip())
                yield 0, " | ".join(values)


def word(raw):
    from docx import Document

    document = Document(BytesIO(raw))
    sections = []
    parts = []
    remaining = MAX_CHARS
    try:
        for index, (level, text) in enumerate(word_blocks(document), 1):
            if not text.strip():
                continue
            if level:
                while sections and sections[-1][0] >= level:
                    sections.pop()
                sections.append((level, text.strip()))
                continue
            section = " / ".join(title for _, title in sections)
            remaining -= len(text)
            if remaining < 0 or len(parts) >= 4096 or len(section) > 1024:
                return {"status": 413, "error": "Split the DOCX or shorten its headings."}
            parts.append({"block": index, "section": section, "text": text})
    except NestedTable:
        return {"status": 422, "error": "Flatten nested tables before importing the DOCX."}
    if not parts:
        return {"status": 422, "error": "No body text. Include paragraphs or simple tables."}
    return {"parts": parts, "ocr_pages": []}


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    reader = {"pdf": pdf, "docx": word}[sys.argv[1]]
    print(json.dumps(reader(sys.stdin.buffer.read())))
