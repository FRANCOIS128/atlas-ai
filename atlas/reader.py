"""Read untrusted bytes from stdin. Only structured extraction results go to stdout."""

import json
import resource
import sys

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


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (12, 13))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    reader = {"pdf": pdf}[sys.argv[1]]
    print(json.dumps(reader(sys.stdin.buffer.read())))
