"""Single-writer event journal for a dedicated local run directory."""

import fcntl
import json
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

from evaluation.protocol import digest


def _publish(path, body, fd):
    # A crash can leave an ignored dot file, never a partly written event.
    with NamedTemporaryFile(dir=path.parent, prefix=".", mode="w") as handle:
        json.dump(
            {"body": body, "checksum": digest(body)}, handle, ensure_ascii=False, sort_keys=True
        )
        handle.flush()
        os.fchmod(handle.fileno(), 0o444)
        os.fsync(handle.fileno())
        os.link(handle.name, path)
        os.fsync(fd)


def _checked(path):
    record = json.loads(path.read_bytes())
    if digest(record["body"]) != record["checksum"]:
        raise ValueError("Invalid journal checksum")
    return record["body"]


class _History:
    def __init__(self, folder):
        self.meta = _checked(folder / "meta.json")
        ids = self.meta["ids"]
        self.attempts = dict.fromkeys(ids, 0)
        if len(ids) != len(self.attempts):
            raise ValueError("Duplicate query IDs")
        self.previous = digest(self.meta)
        self.count = 0
        self.rows = {}
        self.warm = []
        for path in sorted(folder.glob("[0-9]*.json")):
            if path.name != f"{self.count + 1:08}.json":
                raise ValueError("Missing or duplicate journal event")
            self.accept(_checked(path))

    def accept(self, event):
        kind, data = event["kind"], event["data"]
        if event["previous"] != self.previous:
            raise ValueError("Broken journal chain")
        if kind == "warmup":
            self.warm.append(data)
        else:
            key = data["query_id"]
            if key not in self.attempts or key in self.rows:
                raise ValueError("Unexpected or already committed query")
            if kind == "start":
                self.attempts[key] += 1
            elif kind == "commit" and self.attempts[key]:
                self.rows[key] = data
            else:
                raise ValueError("Missing start event")
            if not self.identity(key).items() <= data.items():
                raise ValueError("Inconsistent attempt identity")
        self.count += 1
        self.previous = digest(event)

    def identity(self, key, *, starting=False):
        number = self.attempts[key] + int(starting)
        return {
            "query_id": key,
            "run_id": self.meta["run_id"],
            "config_id": self.meta["config_id"],
            "attempt": number,
            "retry_reason": "interrupted" if number > 1 else None,
        }


def read(folder: Path):
    log = _History(folder)
    return log.meta, [log.rows[key] for key in log.meta["ids"] if key in log.rows]


def warmups(folder: Path):
    return _History(folder).warm


class Journal:
    def __init__(self, folder: Path, meta: dict):
        self.folder = folder
        self.meta = meta
        self.active = None
        self.fd = None

    def __enter__(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.folder, os.O_RDONLY)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            path = self.folder / "meta.json"
            if not path.exists():
                if any(self.folder.glob("*.json")):
                    raise ValueError("Missing run metadata")
                _publish(path, self.meta, fd)
            self.log = _History(self.folder)
            if digest(self.log.meta) != digest(self.meta):
                raise ValueError("Run configuration changed")
        except BaseException:
            os.close(fd)
            raise
        self.fd = fd
        return self

    def __exit__(self, *_):
        os.close(self.fd)
        self.fd = None

    def done(self, key):
        return key in self.log.rows

    def _append(self, kind, data):
        if self.fd is None:
            raise RuntimeError("Journal is closed")
        event = {"previous": self.log.previous, "kind": kind, "data": data}
        _publish(self.folder / f"{self.log.count + 1:08}.json", event, self.fd)
        self.log.accept(event)

    def warmup(self, payload):
        self._append("warmup", payload)

    @contextmanager
    def attempt(self, key):
        if self.active or key not in self.log.attempts or self.done(key):
            raise ValueError("Invalid or already committed attempt")
        row = self.log.identity(key, starting=True)
        self._append("start", row)
        self.active = key
        try:
            yield row["attempt"]
        finally:
            self.active = None

    def commit(self, key, payload):
        if self.active != key or self.done(key):
            raise ValueError("Commit requires an open attempt")
        self._append("commit", {**payload, **self.log.identity(key)})
