"""Audit relational gaps and local capability without sending images or loading models."""

import json
import re
from hashlib import sha256

from fastapi import HTTPException

from atlas.config import Settings
from atlas.models import Ollama
from visual.corpus import files, manifest
from visual.protocol import ROOT
from visual.regions import crop


def inventory(service):
    result = {"fallback": "ocr", "inference": "unmeasured"}
    try:
        tags = service.request("tags")["models"]
        count = 0
        for model in tags:
            if model.get("remote_host") or model.get("remote_model"):
                continue
            info = service.request("show", model=model["name"])
            abilities = set(info["capabilities"])
            if (
                not info.get("remote_host")
                and not info.get("remote_model")
                and {"vision", "completion"} <= abilities
            ):
                count += 1
        return result | {
            "count": count,
            "status": "manual_review_required" if count else "no_local_vision",
        }
    except HTTPException as exc:
        return result | {"status": "timeout" if exc.status_code == 504 else "unavailable"}
    except (TypeError, KeyError):
        return result | {"status": "unknown_inventory"}


def relationships():
    docs = json.loads((ROOT / "ocr.json").read_text())["docs"]
    data = files()
    cases = manifest()["cases"]
    values, labels, images = [], [], []
    for edition in "AB":
        table = cases[edition + "3"]
        arrow = cases[edition + "4"]
        chunks = docs[table["file"]]["chunks"]
        grid = next(c["text"] for c in chunks if c["page"] == table["page"])
        rows = [re.split(" {2,}", line) for line in grid.splitlines()]
        header = next(r for r in rows if r[0] == "Channel")
        blue = next(r for r in rows if r[0] == "Blue")
        cell = blue[header.index("Boost")]
        if not re.fullmatch(r"[0-9]+\s*ms", cell) or cell not in table["allowed"]:
            raise ValueError("Unexpected unit or incorrect table cell")
        values.append(int(cell.split("ms")[0]))
        chunk = next(c for c in chunks if c["page"] == arrow["page"])
        labels.append(chunk["text"])
        rid = chunk["section"].split(" | ")[1]
        images.append(sha256(crop(data[arrow["file"]], rid)).hexdigest())
    return {
        "boost_ms": values,
        "same_node_text": labels[0] == labels[1],
        "distinct_arrow_images": images[0] != images[1],
        "direction": "unsupported" if labels[0] == labels[1] else "requires_review",
    }


if __name__ == "__main__":
    local = Ollama(Settings(model_timeout=3))
    print(json.dumps({"relations": relationships(), "vision": inventory(local)}, indent=2))
