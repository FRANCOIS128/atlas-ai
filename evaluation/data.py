"""Read the original evaluation materials. Human decisions stay outside Git."""

import argparse
import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from evaluation.protocol import ROOT, digest, frozen

FIELDS = {"id", "family", "lang", "kind", "question", "answerable", "facts", "evidence"}
KINDS = {"exact", "paraphrase", "comparison", "conflict", "missing", "cross_language"}
EDITABLE = ("decision", "reviewer", "date", "notes")


@dataclass
class Dataset:
    split: str
    manuals: dict
    cases: list

    @property
    def fingerprint(self):
        return digest([self.split, self.manuals, self.cases])

    def passage(self, key):
        name, line = key.rsplit(":", 1)
        return self.manuals[name].splitlines()[int(line) - 1]


def validate(manuals, cases):
    seen = set()
    if not manuals or not cases:
        raise ValueError("Missing corpus or questions")
    for q in cases:
        if (
            set(q) != FIELDS | {"scope"}
            or not re.fullmatch(r"[A-Z][0-9]{2,3}", q["id"])
            or q["id"] in seen
            or not q["family"]
            or q["lang"] not in ("zh", "en")
            or q["kind"] not in KINDS
            or not 0 < len(q["question"].strip()) <= 800
            or q["scope"] != sorted(manuals)
        ):
            raise ValueError("Invalid or duplicate question")
        seen.add(q["id"])
        facts, evidence = q["facts"], q["evidence"]
        if (
            not isinstance(facts, list)
            or not isinstance(evidence, list)
            or (q["kind"] != "missing") is not q["answerable"]
            or bool(facts) is not q["answerable"]
            or len(facts) != len(evidence)
        ):
            raise ValueError("Inconsistent facts or answerability")
        used = set()
        for aliases, group in zip(facts, evidence, strict=True):
            if (
                not isinstance(aliases, list)
                or not isinstance(group, list)
                or not aliases
                or not group
                or not all(isinstance(s, str) and s.strip() for s in aliases)
            ):
                raise ValueError("Empty evidence or alias")
            for key in group:
                name, _, number = key.rpartition(":")
                if name not in manuals or not re.fullmatch("[1-9][0-9]*", number):
                    raise ValueError(f"Invalid locator for {q['id']}")
                lines = manuals[name].splitlines()
                if int(number) > len(lines) or not lines[int(number) - 1].strip():
                    raise ValueError(f"Missing evidence for {q['id']}")
                used.add(name)
        if q["kind"] in {"comparison", "conflict"} and len(used) < 2:
            raise ValueError(f"Expected multiple manuals for {q['id']}")


def read_material(split):
    if split not in {"smoke", "holdout"}:
        raise ValueError("Unknown split")
    folder = ROOT / split
    files = sorted(folder.rglob("*.txt"))
    manuals = {p.name: p.read_bytes().decode("utf-8") for p in files}
    if len(manuals) != len(files) or any(not re.fullmatch(r"[a-z0-9_-]+\.txt", p) for p in manuals):
        raise ValueError("Invalid or duplicate manual name")
    cases = []
    for path in sorted(folder.rglob("cases.jsonl")):
        for line in path.read_text().splitlines():
            q = json.loads(line)
            if set(q) != FIELDS:
                raise ValueError("Unexpected input fields")
            cases.append({**q, "scope": sorted(manuals)})
    validate(manuals, cases)
    return Dataset(split, manuals, cases)


def manifest(split):
    return json.loads((ROOT / "materials.json").read_text())[split]


def load(split):
    from hashlib import sha256

    data = read_material(split)
    expected = manifest(split)
    fingerprints = {k: sha256(v.encode()).hexdigest() for k, v in data.manuals.items()}
    if expected["fingerprint"] != data.fingerprint or expected["files"] != fingerprints:
        raise ValueError("Materials changed. Require a new manifest and review.")
    return data


def table(data):
    fingerprint = data.fingerprint
    for q in data.cases:
        evidence = [[(key, data.passage(key)) for key in group] for group in q["evidence"]]
        row = {
            **q,
            "scope": "All manuals in " + data.split,
            "evidence": evidence,
            "revision": digest([fingerprint, q["id"], frozen()["rules"]]),
        }
        yield {
            k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
            for k, v in row.items()
        }


def export(data, path):
    rows = list(table(data))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*rows[0], *EDITABLE])
        writer.writeheader()
        writer.writerows(rows)


def check_review(data, rows):
    expected = {r["id"]: r for r in table(data)}
    for row in rows:
        fixed = expected.pop(row["id"], None)
        if (
            not fixed
            or set(row) != set(fixed) | set(EDITABLE)
            or any(row[k] != v for k, v in fixed.items())
            or row["decision"] != "confirmed"
            or not row["reviewer"].strip()
            or not row["date"]
            or date.fromisoformat(row["date"]) > date.today()
        ):
            raise ValueError("Incomplete, duplicate or changed human review")
    if expected:
        raise ValueError("Missing review rows")


def lock(data, path, out):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    check_review(data, rows)
    payload = {"dataset": data.fingerprint, "rows": rows}
    with out.open("x") as handle:
        json.dump({**payload, "checksum": digest(payload)}, handle)
    out.chmod(0o444)


def admit(data, path):
    if not path:
        raise ValueError("Human review lock required")
    record = json.loads(Path(path).read_text())
    checksum = record.pop("checksum")
    if record["dataset"] != data.fingerprint or digest(record) != checksum:
        raise ValueError("Label revision changed")
    check_review(data, record["rows"])
    return checksum


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["export", "lock", "audit"])
    parser.add_argument("--csv", type=Path, default=Path(".cache/labels.csv"))
    parser.add_argument("--out", type=Path, default=Path(".cache/labels.lock"))
    args = parser.parse_args()
    dataset = load("holdout")
    if args.action == "export":
        export(dataset, args.csv)
    elif args.action == "lock":
        lock(dataset, args.csv, args.out)
    else:
        from evaluation.overlap import audit

        print(json.dumps(audit(dataset.manuals, dataset.cases), indent=2))
    print(dataset.fingerprint, len(dataset.cases))
