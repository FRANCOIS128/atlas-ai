"""Read raster evidence, keeping dubious OCR out of retrieval."""

import itertools
import json
import re
import subprocess
from pathlib import Path
from threading import BoundedSemaphore
from time import monotonic

from atlas.database import Chunk
from atlas.documents import parse_file
from visual.regions import candidates, crop, plan

ENGINE = Path(".cache/nacre-vision")
worker = BoundedSemaphore(1)


def recognize(raw, fast):
    try:
        result = subprocess.run(
            [str(ENGINE), *(["fast"] if fast else [])],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=4,
            env={},
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise TimeoutError from None
    except subprocess.CalledProcessError:
        raise OSError("Offline Vision engine failed") from None


def assess(lines, second):
    if not lines or len(lines) > 64:
        return None
    rows = []
    for line in lines:
        if not rows or abs(line["y"] - rows[-1][0]["y"]) > 0.5 * line["height"]:
            rows.append([])
        rows[-1].append(line)
    # Preserve visible row and column breaks without inventing new sentences.
    joiner = "\n" if any(len(row) > 1 for row in rows) else " "
    value = joiner.join("  ".join(" ".join(r["text"].split()) for r in row) for row in rows)
    minimum = min(line["confidence"] for line in lines)
    if not 0.75 <= minimum <= 1 or len(value) > 800 or not re.search("[A-Za-z]{3}", value):
        return None

    def numbers(blocks):
        return list(itertools.chain.from_iterable(re.findall(r"[0-9]+", r["text"]) for r in blocks))

    if numbers(lines) != numbers(second):
        return None
    return value, minimum


def extract(version, raw):
    if not worker.acquire(blocking=False):
        raise TimeoutError
    try:
        deadline = monotonic() + 42
        regions = plan(raw)
        native = list(parse_file(version, raw))
        yield from native
        uncertain = set()
        for region in candidates(regions):
            if monotonic() > deadline:
                raise TimeoutError
            image = crop(raw, region["id"])
            outcome = None
            for attempt in range(2):
                try:
                    outcome = assess(recognize(image, False), recognize(image, True))
                    break
                except (OSError, TimeoutError):
                    if attempt or monotonic() > deadline:
                        raise
            if monotonic() > deadline:
                raise TimeoutError
            if outcome is None:
                uncertain.add(region["page"])
                continue
            value, confidence = outcome
            yield Chunk(
                page=region["page"],
                text=value,
                section=f"OCR transcription | {region['id']} | Vision confidence {confidence:.2f}",
            )
        version.ocr_pages = sorted(uncertain)
    finally:
        worker.release()
