"""Bounded page inspection for the separate, single-process visual lab."""

import base64
import json
import math
import resource
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from threading import BoundedSemaphore

import pymupdf as pdf

slot = BoundedSemaphore(1)
SCALE = 2
MAX_BYTES = 1 << 20
MAX_PIXELS = 4_000_000


def project(page, box, scale):
    return list((pdf.Rect(box) * page.rotation_matrix) * pdf.Matrix(scale, scale))


def scan(doc, fingerprint):
    if not doc.is_pdf or doc.is_repaired or doc.needs_pass or not 1 <= len(doc) <= 12:
        raise ValueError
    records = []
    for number, page in enumerate(doc, 1):
        w, h = [math.ceil(v * SCALE) for v in (page.rect.width, page.rect.height)]
        if min(w, h) < 1 or max(w, h) > 3500 or w * h > MAX_PIXELS:
            raise ValueError
        boundary = page.rect * page.derotation_matrix
        blocks = [b for b in page.get_text("blocks", sort=True) if b[6] == 0 and b[4].strip()]
        chars = sum(len(b[4].strip()) for b in blocks)
        if chars > 12800 or len(blocks) > 64:
            raise ValueError
        boxes = [("native", pdf.Rect(b[:4]) & boundary) for b in blocks]
        images = page.get_image_info()
        if len(images) > 24 or sum(i["width"] * i["height"] for i in images) > 8_000_000:
            raise ValueError
        for image in images:
            box = pdf.Rect(image["bbox"]) & boundary
            if min(box.width, box.height) < 16:
                continue
            if any(
                (box & b).get_area() >= 0.5 * min(box.get_area(), b.get_area()) for _, b in boxes
            ):
                continue
            boxes.append(("image", box))
        if not boxes:
            boxes = [("empty", boundary)]
        for method, area in boxes:
            if area.is_empty or len(records) >= 128:
                raise ValueError
            box = [round(x, 3) for x in area]
            key = json.dumps([fingerprint, number, method, box])
            records.append(
                {
                    "id": sha256(key.encode()).hexdigest()[:24],
                    "page": number,
                    "box": box,
                    "display_box": project(page, box, SCALE),
                    "width": w,
                    "height": h,
                    "rotation": page.rotation,
                    "method": method,
                    "density": "empty" if not chars else "low" if chars < 80 else "normal",
                }
            )
    return records


def render(doc, records, number, section, text):
    page = doc[number - 1]
    candidates = [r for r in records if r["page"] == number]
    if section.startswith("OCR transcription | "):
        key = section.split(" | ")[1]
        selected = next(r for r in candidates if r["method"] != "native" and r["id"] == key)
        meta = dict(selected, method="ocr")
    else:
        if not text.strip():
            raise ValueError
        matches = page.search_for(text)
        if len(matches) != 1:
            raise ValueError
        meta = next(
            r
            for r in candidates
            if r["method"] == "native" and pdf.Rect(r["box"]).intersects(matches[0])
        )
    page.draw_rect(
        meta["box"], color=(0.8, 0.32, 0.02), width=2, fill=(1, 0.78, 0.2), fill_opacity=0.19
    )
    pixels = page.get_pixmap(matrix=pdf.Matrix(SCALE, SCALE), alpha=False, annots=False)
    return [base64.b64encode(pixels.tobytes("png")).decode(), meta]


def inspect_pdf(raw, action, *args):
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Expected a PDF up to 1 MiB")
    if not slot.acquire(blocking=False):
        raise TimeoutError("Visual worker busy")
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).resolve()), action],
            check=False,
            input=json.dumps(args).encode() + b"\n" + raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=12,
            env={"PYTHONIOENCODING": "utf-8"},
        )
        if result.returncode:
            raise ValueError("Unsupported PDF or unavailable region")
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise TimeoutError("Page processing deadline exceeded") from None
    finally:
        slot.release()


def plan(raw):
    return inspect_pdf(raw, "plan")


def candidates(records, requested=()):
    """Prefer selectable text. Dense pages need explicit image IDs."""
    return [
        r
        for r in records
        if r["method"] != "native" and (r["density"] != "normal" or r["id"] in requested)
    ]


def crop(raw, region_id):
    return base64.b64decode(inspect_pdf(raw, "crop", region_id))


def preview(raw, page, section, text):
    data, meta = inspect_pdf(raw, "preview", page, section, text)
    return base64.b64decode(data), meta


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (9, 10))
    if sys.platform.startswith("linux"):
        resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    pdf.TOOLS.mupdf_display_errors(False)
    pdf.TOOLS.mupdf_display_warnings(False)
    args = json.loads(sys.stdin.buffer.readline(16384))
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    with pdf.open(stream=raw, filetype="pdf") as doc:
        records = scan(doc, sha256(raw).hexdigest())
        if sys.argv[1] == "crop":
            target = next(r for r in records if r["id"] == args[0] and r["method"] != "native")
            page = doc[target["page"] - 1]
            page.set_rotation(0)
            pix = page.get_pixmap(
                matrix=pdf.Matrix(SCALE, SCALE), clip=pdf.Rect(target["box"]), annots=False
            )
            print(json.dumps(base64.b64encode(pix.tobytes("png")).decode()))
        else:
            print(json.dumps(records if sys.argv[1] == "plan" else render(doc, records, *args)))
