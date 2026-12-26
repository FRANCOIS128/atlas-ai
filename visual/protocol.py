"""Frozen decision function for the optional experiment."""

import json
from pathlib import Path

from evaluation.protocol import checksum, digest, frozen, product
from evaluation.replay import replay_source

ROOT = Path(__file__).parent
RULES = ROOT.parent / "docs/VISUAL_PROTOCOL.md"


def lock(spec=None):
    if spec is None:
        spec = json.loads((ROOT / "design.json").read_text())
    actual = digest([spec, checksum(RULES), digest(frozen())])
    if actual != (ROOT / "design.sha256").read_text().strip() or not replay_source(product()):
        raise ValueError("Visual experiment freeze mismatch")
    return spec


def decision(*, lost, unsafe, absent, reviewed, **measured):
    spec = lock()
    if lost or unsafe or absent != 2:
        return "off"
    for level in ("limits", "default_limits"):
        for key, value in spec[level].items():
            enough = (
                measured[key] >= value
                if key in ("gain", "page_gain", "regions")
                else measured[key] <= value
            )
            if not enough:
                return "off" if level == "limits" else "on-demand"
    return "default-eligible" if reviewed else "on-demand"
