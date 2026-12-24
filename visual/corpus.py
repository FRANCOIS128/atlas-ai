"""Rebuild the original Nacre PDFs in memory. Only fingerprints and labels go in Git."""

import json
from hashlib import sha256

import pymupdf as pdf

from visual.protocol import ROOT, lock

MANIFEST = ROOT / "manifest.json"
INK = (0.05, 0.13, 0.23)
TEAL = (0.02, 0.39, 0.42)
LIGHT = (0.88, 0.95, 0.95)


def sheet(doc):
    page = doc.new_page(width=600, height=400)
    page.draw_rect((0, 0, 510, 12), fill=INK, color=None)
    page.draw_rect((510, 0, 600, 12), fill=TEAL, color=None)
    page.draw_line((30, 370), (570, 370), color=TEAL)
    return page


def raster(page, box, paint):
    """Discard the temporary vector source, including text and font streams."""
    rect = pdf.Rect(box)
    with pdf.open() as temp:
        source = temp.new_page(width=rect.width, height=rect.height)
        paint(source)
        pixels = source.get_pixmap(matrix=pdf.Matrix(3, 3), alpha=False)
        page.insert_image(rect, pixmap=pixels)


def grid(page, delay):
    page.insert_text((14, 30), "Nacre channel delay", fontsize=22, fontname="hebo", color=INK)
    page.draw_rect((10, 48, 510, 100), color=None, fill=LIGHT)
    for y in (48, 100, 152, 204):
        page.draw_line((10, y), (510, y), color=TEAL)
    for x in (10, 190, 350, 510):
        page.draw_line((x, 48), (x, 204), color=TEAL)
    for y, fields in (
        (82, ("Channel", "Normal", "Boost")),
        (134, ("Blue", "65 ms", f"{delay} ms")),
        (186, ("Amber", "73 ms", "48 ms")),
    ):
        for x, field in zip((28, 208, 368), fields, strict=True):
            page.insert_text((x, y), field, fontsize=21, color=INK)


def transfer(page, reverse):
    page.insert_text((14, 30), "Nacre transfer", fontsize=22, fontname="hebo", color=INK)
    for x, name in ((12, "INLET"), (358, "OUTLET")):
        page.draw_rect((x, 60, x + 150, 140), color=TEAL, fill=LIGHT, width=2)
        page.insert_text((x + 28, 109), name, fontsize=22, color=INK)
    page.draw_line((184, 100), (336, 100), color=INK, width=5)
    tip, tail = (182, 212) if reverse else (338, 308)
    page.draw_polyline([(tip, 100), (tail, 83), (tail, 117)], color=INK, fill=INK)


def add_edition(data, cases, edition, seconds, delay, ports, minutes):
    leaf, guide = (f"{stem}-{edition.lower()}.pdf" for stem in ("leaf", "guide"))

    def record(number, page, box, fact, *allowed):
        cases[edition + str(number)] = {
            "file": leaf if number == 1 else guide,
            "page": page.number + 1,
            "box": list(box) if box else None,
            "fact": fact,
            "allowed": list(allowed),
        }

    replay = f"The Nacre replay buffer stores {seconds} seconds."
    timing = (replay, f"{seconds} seconds", f"{seconds} s")
    with pdf.open() as control:
        page = sheet(control)
        page.insert_text((58, 204), replay, fontsize=24, color=INK)
        record(1, page, page.search_for(replay)[0], *timing)
        data[leaf] = control.tobytes(deflate=True, no_new_id=True)
    with pdf.open() as field:
        page = sheet(field)
        box = (46, 168, 554, 226)
        raster(page, box, lambda p: p.insert_text((12, 36), replay, fontsize=24, color=INK))
        if edition == "B":
            page.set_rotation(90)
        record(2, page, box, *timing)
        page = sheet(field)
        box = (40, 90, 560, 308)
        raster(page, box, lambda p: grid(p, delay))
        record(
            3,
            page,
            box,
            f"Nacre blue channel delay in boost mode is {delay} ms.",
            f"{delay} ms",
            f"{delay} milliseconds",
        )
        page = sheet(field)
        box = (40, 120, 560, 272)
        raster(page, box, lambda p: transfer(p, edition == "B"))
        direction = "inlet to outlet" if edition == "A" else "outlet to inlet"
        record(4, page, box, f"The Nacre transfer arrow points from {direction}.", direction)
        page = sheet(field)
        page.draw_line((280, 90), (280, 310), color=TEAL)
        panel = f"The Nacre panel has {ports} ports."
        page.insert_text((30, 205), panel, fontsize=18, color=INK)
        record(5, page, page.search_for(panel)[0], panel, f"{ports} ports")
        box = (302, 160, 574, 237)
        purge = f"Nacre runs a purge cycle for {minutes} minutes."
        raster(
            page,
            box,
            lambda p: p.insert_text(
                (12, 30), purge.replace(" for ", "\nfor "), fontsize=20, color=INK
            ),
        )
        record(6, page, box, purge, f"{minutes} minutes", f"{minutes} min")
        page = sheet(field)
        page.insert_text(
            (50, 205), "Store the Nacre case in a dry cabinet.", fontsize=24, color=INK
        )
        record(7, page, None, None)
        data[guide] = field.tobytes(deflate=True, no_new_id=True)


def build():
    data, cases = {}, {}
    for edition, seconds, delay, ports, minutes in (
        ("A", 24, 36, 4, 12),
        ("B", 57, 82, 6, 35),
    ):
        add_edition(data, cases, edition, seconds, delay, ports, minutes)
    return data, {
        "files": {name: sha256(raw).hexdigest() for name, raw in data.items()},
        "cases": cases,
    }


def manifest():
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def files() -> dict[str, bytes]:
    data, labels = build()
    if labels != manifest() or set(labels["cases"]) != set(lock()["questions"]):
        raise ValueError("Generated PDF or label differs from the frozen Nacre manifest")
    return data


if __name__ == "__main__":
    files()
    print("Verified four PDF digests and 14 original machine-authored labels.")
