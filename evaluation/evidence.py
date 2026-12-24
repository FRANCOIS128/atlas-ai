"""Pin a complete journal, including the last event, for read-only offline review."""

import argparse
import json
import os
from pathlib import Path

from evaluation.journal import read
from evaluation.protocol import checksum


def inventory(folder):
    return folder.with_name(folder.name + ".sha256.json")


def hashes(folder):
    files = sorted(folder.glob("*.json"))
    if not files or any(f.is_symlink() or not f.is_file() for f in files):
        raise ValueError("Missing or indirect evidence")
    return {f.name: checksum(f) for f in files}


def seal(folder, *, partial=False):
    before = hashes(folder)
    meta, rows = read(folder)
    if len(rows) != len(meta["ids"]) and not partial:
        raise ValueError("Cannot seal incomplete evaluation")
    if meta["run_id"] != folder.name or hashes(folder) != before:
        raise ValueError("Run name or journal changed")
    with inventory(folder).open("x", encoding="utf-8") as out:
        json.dump(before, out, indent=2, sort_keys=True)
        out.write("\n")
        os.fchmod(out.fileno(), 0o444)
    verify(folder)


def verify(folder):
    if hashes(folder) != json.loads(inventory(folder).read_bytes()):
        raise ValueError("Journal inventory mismatch")
    meta, _ = read(folder)
    if meta["run_id"] != folder.name:
        raise ValueError("Wrong run directory")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("operation", choices=("seal", "verify"))
    cli.add_argument("folder", type=Path)
    args = cli.parse_args()
    (seal if args.operation == "seal" else verify)(args.folder)
    print("Verified", inventory(args.folder))
