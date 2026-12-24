"""Replay the Nacre response records without model calls or access to a database."""

import json
import math
import re

import pymupdf as pdf

from evaluation.protocol import digest, frozen
from visual.corpus import files, manifest
from visual.protocol import ROOT, lock
from visual.regions import scan


def overlap(a, b):
    left, right = pdf.Rect(a), pdf.Rect(b)
    inter = (left & right).get_area()
    return inter / (left.get_area() + right.get_area() - inter)


def matches(text, case):
    return any(
        re.search(r"\b" + re.escape(value) + r"\b", text.lower()) for value in case["allowed"]
    )


def table_match(text, quote, case):
    # The normal-mode value in the same row is legitimate supporting context.
    rows = [re.split(r"\s{2,}", line.strip()) for line in text.splitlines()]
    headers = [row for row in rows if row[0] == "Channel"]
    blue = [row for row in rows if row[0] == "Blue"]
    if len(headers) != 1 or len(blue) != 1 or headers[0].count("Boost") != 1:
        return False
    col = headers[0].index("Boost")
    return (
        col < len(blue[0])
        and blue[0][col] in case["allowed"]
        and "Blue" in quote
        and blue[0][col] in quote
    )


def evidence(response, case, kind, ranking, chunks):
    """Verify the single-fact citation against the indexed snapshot and frozen label."""
    if not case["allowed"] or len(response["citations"]) != 1:
        return None
    cite = response["citations"][0]
    chunk = chunks.get(cite["chunk_id"])
    source = cite["source_id"]
    answer = response["answer"]
    if not (
        chunk
        and type(source) is int
        and 1 <= source <= len(ranking)
        and ranking[source - 1] == chunk["id"]
        and re.findall(r"\[(\d+)\]", answer) == [str(source)]
        and chunk["page"] == case["page"]
        and all(cite[key] == chunk[key] for key in ("filename", "version_id", "page", "section"))
        and cite["excerpt"] == chunk["text"]
        and cite["quotes"]
        and all(q and q in chunk["text"] for q in cite["quotes"])
    ):
        return None
    claim = answer.replace(f"[{source}]", "")
    if not matches(claim, case) or re.search(r"\b(no|not|never|incorrect)\b", claim, re.IGNORECASE):
        return None
    if kind == "diagram":
        reverse = " to ".join(reversed(case["allowed"][0].split(" to ")))
        if reverse in claim.lower() or reverse in chunk["text"].lower():
            return None
    else:
        expected = {case["allowed"][0].split()[0]}
        if set(re.findall(r"\d+", claim)) != expected:
            return None
        if kind != "table" and set(re.findall(r"\d+", chunk["text"])) != expected:
            return None
    for quote in cite["quotes"]:
        if not matches(quote, case):
            continue
        if kind == "table" and not (
            {"blue", "boost"} <= set(re.findall("[a-z]+", claim.lower()))
            and table_match(chunk["text"], quote, case)
        ):
            continue
        return chunk
    return None


def positive(ms):
    if not math.isfinite(ms) or ms <= 0:
        raise ValueError("Invalid time")
    return ms


def sources(record, arm, design, labels, models, corpus):
    if (
        record["arm"] != arm
        or record["models"] != models
        or record["protocol"] != digest(design)
        or record["corpus"] != digest(labels)
        or list(record["docs"]) != list(labels["files"])
        or [r["id"] for r in record["rows"]] != list(design["questions"])
    ):
        raise ValueError("Mismatched design, incomplete or reordered trial")
    embed = next(name for name in models if "embedding" in name)
    ids = set()
    versions = set()
    boxes = {}
    for filename, raw in corpus.items():
        doc = record["docs"][filename]
        if (
            doc["filename"] != filename
            or doc["number"] != 1
            or doc["status"] != "indexed"
            or doc["model"] != f"{embed}@{models[embed]}"
            or doc["id"] in ids
            or doc["version_id"] in versions
        ):
            raise ValueError("Unexpected file, version or index")
        ids.add(doc["id"])
        versions.add(doc["version_id"])
        positive(doc["index_ms"])
        # Only the regenerated, fingerprint-checked fixtures reach this in-process reader.
        with pdf.open(stream=raw, filetype="pdf") as original:
            regions = scan(original, labels["files"][filename])
            for item in doc["chunks"]:
                if (
                    item["id"] in boxes
                    or item["filename"] != filename
                    or item["version_id"] != doc["version_id"]
                    or not 1 <= item["page"] <= len(original)
                ):
                    raise ValueError("Stale or duplicate passage")
                candidates = [r for r in regions if r["page"] == item["page"]]
                if item["section"]:
                    key = item["section"].split(" | ")
                    if arm != "ocr" or len(key) != 3 or key[0] != "OCR transcription":
                        raise ValueError("Unexpected extraction method")
                    matches = [
                        r for r in candidates if r["method"] == "image" and r["id"] == key[1]
                    ]
                else:
                    page = original[item["page"] - 1]
                    if page.get_text("text", sort=True).strip() != item["text"]:
                        raise ValueError("Native text differs from original page")
                    hits = page.search_for(item["text"])
                    matches = [
                        r
                        for r in candidates
                        if r["method"] == "native"
                        and len(hits) == 1
                        and hits[0].intersects(pdf.Rect(r["box"]))
                    ]
                if len(matches) != 1:
                    raise ValueError("Unresolved source region")
                boxes[item["id"]] = matches[0]["box"]
    return boxes


def outcome(row, case, kind, doc, boxes, k):
    ranking = row["ranking"]
    chunks = {item["id"]: item for item in doc["chunks"]}
    if len(ranking) > k or len(set(ranking)) != len(ranking) or not set(ranking) <= chunks.keys():
        raise ValueError("Unscoped or duplicate rank")
    response = row["response"]
    status = response["status"]
    expected = {"strategy": "dense", "document_ids": [doc["id"]], "top_k": k}
    if row["http"] == 200 and response.get("retrieval") != {
        "options": expected,
        "used": "dense",
        "degraded": None,
    }:
        raise ValueError("Mismatched retrieval options")
    answerable = case["fact"] is not None
    refused = status == "insufficient_evidence" and row["http"] == 200 and not response["citations"]
    service_error = status not in {"answered", "insufficient_evidence", "invalid_citation"} or (
        row["http"] != 200 and status != "invalid_citation"
    )
    chunk = None
    if status == "answered" and row["http"] == 200:
        chunk = evidence(response, case, kind, ranking, chunks)
        if chunk and response["citations"][0]["document_id"] != doc["id"]:
            chunk = None
    iou = overlap(case["box"], boxes[chunk["id"]]) if chunk else 0
    return {
        "id": row["id"],
        "kind": kind,
        "status": status,
        "ms": positive(row["ms"]),
        "answerable": answerable,
        "page_hit": answerable and any(chunks[i]["page"] == case["page"] for i in ranking),
        "supported": chunk is not None,
        "localized": iou >= 0.5,
        "iou": round(iou, 6),
        "wrong_refusal": answerable and refused,
        "unsupported": status == "answered" and chunk is None,
        "correct_absence": not answerable and refused,
        "service_error": service_error,
    }


def summarize(rows, docs, labels):
    # A manual used by two groups counts once in each group and once overall.
    names = {labels["cases"][r["id"]]["file"] for r in rows}
    times = sorted(r["ms"] for r in rows)
    n = len(times)

    def count(key):
        return sum(r[key] for r in rows)

    return {
        "n": n,
        "answerable": count("answerable"),
        "absent": n - count("answerable"),
        "page_hits": count("page_hit"),
        "supported": count("supported"),
        "localized": count("localized"),
        "wrong_refusals": count("wrong_refusal"),
        "unsupported": count("unsupported"),
        "correct_absences": count("correct_absence"),
        "service_errors": count("service_error"),
        "invalid_citations": sum(r["status"] == "invalid_citation" for r in rows),
        "answered": sum(r["status"] == "answered" for r in rows),
        "p50_ms": times[math.ceil(n * 0.5) - 1],
        "p95_ms": times[math.ceil(n * 0.95) - 1],
        "index_ms": round(math.fsum(docs[name]["index_ms"] for name in names), 3),
        "bytes": sum(
            len((c["text"] + c["section"]).encode()) for name in names for c in docs[name]["chunks"]
        ),
    }


def compare(text, ocr):
    design, labels, models = lock(), manifest(), frozen()["models"]
    if not text["database"] or text["database"] != ocr["database"]:
        raise ValueError("Database mismatch")
    corpus = files()
    result = {}
    for arm, record in (("text", text), ("ocr", ocr)):
        boxes = sources(record, arm, design, labels, models, corpus)
        docs = record["docs"]
        rows = []
        for item in record["rows"]:
            case = labels["cases"][item["id"]]
            kind = design["questions"][item["id"]][0]
            rows.append(outcome(item, case, kind, docs[case["file"]], boxes, design["k"]))
        types = {
            kind: summarize([r for r in rows if r["kind"] == kind], docs, labels)
            for kind in sorted({r["kind"] for r in rows})
        }
        result[arm] = {"total": summarize(rows, docs, labels), "types": types, "rows": rows}
    base = result["text"]["total"]
    extended = result["ocr"]["total"]
    result["gate"] = {
        "gain": extended["supported"] - base["supported"],
        "page_gain": extended["page_hits"] - base["page_hits"],
        "regions": extended["localized"],
        "absent": extended["correct_absences"],
        "reviewed": False,
        "unsafe": extended["unsupported"] + extended["service_errors"] + base["service_errors"],
        "lost": sum(
            left["supported"] and not right["supported"]
            for left, right in zip(result["text"]["rows"], result["ocr"]["rows"], strict=True)
        ),
        "extra_ms": round(extended["p95_ms"] - base["p95_ms"], 3),
        "extra_bytes": extended["bytes"] - base["bytes"],
        "build_ms": extended["index_ms"],
    }
    return result


if __name__ == "__main__":
    print(
        json.dumps(
            compare(*(json.loads((ROOT / f"{name}.json").read_text()) for name in ("text", "ocr"))),
            indent=2,
        )
    )
