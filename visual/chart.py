"""Render the saved paired results as a self-contained, scalable figure."""

import json
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
TARGET = ROOT.parent / "docs/images/nacre-comparison.svg"
INK, MUTED = "#142742", "#495e73"
COLORS = ("#5266bd", "#00766a")


def chart(report: dict) -> str:
    records = report["text"]["total"], report["ocr"]["total"]
    n = records[0]["n"]
    parts = [
        (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 680" role="img" '
            'aria-labelledby="title description" font-family="sans-serif">'
        ),
        '<title id="title">Nacre paired results with and without OCR</title>',
        (
            '<desc id="description">Each block represents one question. '
            "Fewer wrong refusals and shorter times are better.</desc>"
        ),
        '<rect width="1024" height="680" rx="20" fill="#f5f8fc"/>',
        '<rect x="28" y="130" width="636" height="450" rx="16" fill="white"/>',
        '<rect x="678" y="130" width="318" height="450" rx="16" fill="#e7eef7"/>',
    ]

    def label(x, y, value, size=18, color=INK, weight=400, align="start"):
        parts.append(
            f'<text x="{x}" y="{y}" fill="{color}" text-anchor="{align}" '
            f'font-size="{size}" font-weight="{weight}">{escape(str(value))}</text>'
        )

    label(46, 42, f"NACRE    /    FIRST RUN    /    {n} PAIRED REQUESTS", 16, COLORS[1], 700)
    label(46, 93, "What OCR changed", 38, INK, 700)
    for i, name in enumerate(("Text only", "Text + OCR")):
        x = 693 + 144 * i
        parts.append(f'<circle cx="{x}" cy="81" r="8" fill="{COLORS[i]}"/>')
        label(x + 16, 88, name, 18, COLORS[i], 700)

    label(50, 169, "Evidence and answers", 22, INK, 700)
    label(640, 168, "One block per question", 16, MUTED, 400, "end")
    for row, (metric, name) in enumerate(
        (
            ("page_hits", "Page hits at 5"),
            ("supported", "Supported answers"),
            ("localized", "Located evidence"),
            ("wrong_refusals", "Wrong refusals"),
            ("correct_absences", "Correct refusals"),
        )
    ):
        y = 222 + row * 78
        label(50, y + 6, name, 18, INK, 600)
        for i, record in enumerate(records):
            count = record[metric]
            base = record["absent" if metric == "correct_absences" else "answerable"]
            line = y - 12 + i * 24
            for amount, shade in ((base, "#e3e9f0"), (count, COLORS[i])):
                parts.append(
                    f'<path d="M268 {line}h{amount * 24}" stroke="{shade}" '
                    'stroke-width="15" stroke-dasharray="20 4"/>'
                )
            label(640, line + 6, f"{count}/{base}", 18, COLORS[i], 700, "end")

    label(704, 169, "Time per operation", 22, INK, 700)
    for row, (metric, name) in enumerate(
        (
            ("p50_ms", "Query p50"),
            ("p95_ms", "Query p95"),
            ("index_ms", "Import all four PDFs"),
        )
    ):
        y = 219 + row * 108
        label(704, y, name, 18, MUTED, 600)
        for i, record in enumerate(records):
            label(704 + 144 * i, y + 40, f"{record[metric] / 1000:.2f} s", 27, COLORS[i], 700)
    label(704, 526, "At this sample size, p95 is", 17, MUTED)
    label(704, 549, "the slowest response.", 17, MUTED)
    rejected = [r["id"] for r in report["ocr"]["rows"] if r["status"] == "invalid_citation"]
    if rejected:
        label(
            46, 620, "OCR citation validation failed on " + ", ".join(rejected) + ".", 18, INK, 600
        )
    label(
        46,
        650,
        "Automatic checks on original examples. Human review pending. No VLM run.",
        17,
        MUTED,
    )
    return "\n".join([*parts, "</svg>", ""])


if __name__ == "__main__":
    TARGET.write_text(chart(json.loads((ROOT / "comparison.json").read_text())), encoding="utf-8")
