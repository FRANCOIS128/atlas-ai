"""Read only the manifest-bound development inputs."""

import json
from hashlib import sha256
from pathlib import Path

from atlas.documents import split_text

ROOT = Path(__file__).parent / "dev"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read_set(root=ROOT):
    manifest = json.loads((root / "manifest.json").read_bytes())
    manuals = sorted((root / "manuals").glob("*.txt"))
    files = [*manuals, root / "queries.jsonl", root / "protocol.md"]
    if {p.relative_to(root).as_posix(): digest(p) for p in files} != manifest["sha256"]:
        raise ValueError("Development set digest mismatch")
    keys = set()
    for path in manuals:
        for chunk in split_text(path.read_text(encoding="utf8"), False):
            key = f"{path.stem}:{chunk.line_start}"
            if chunk.line_start != chunk.line_end or key in keys:
                raise ValueError(f"Ambiguous paragraph {key}")
            keys.add(key)
    cases = [json.loads(row) for row in (root / "queries.jsonl").read_bytes().splitlines()]
    names = {p.stem for p in manuals}
    seen = set()
    questions = set()
    for q in cases:
        evidence = q["evidence"]
        scope = set(q["scope"])
        if (
            q["id"] in seen
            or q["language"] not in {"en", "zh"}
            or not 1 <= len(q["query"].strip()) <= 800
            or q["query"] in questions
            or not scope
            or not scope <= names
            or bool(evidence) == (q["kind"] == "unanswerable")
            or len(set(evidence)) != len(evidence)
            or any(k not in keys or k.split(":")[0] not in scope for k in evidence)
        ):
            raise ValueError(f"Invalid development case {q['id']}")
        seen.add(q["id"])
        questions.add(q["query"])
    return manifest, cases
