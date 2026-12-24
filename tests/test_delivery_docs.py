"""Validate offline navigation and shell entry points from the developer guides."""

import re
import subprocess
from pathlib import Path

import pytest


@pytest.mark.parametrize("page", [Path("README.md"), *sorted(Path("docs").glob("*.md"))])
def test_local_links_and_command_targets(page):
    text = page.read_text(encoding="utf-8")
    for url in re.findall(r"\]\(([^)\s]+)\)", text):
        if "://" in url:
            continue
        target, _, anchor = url.partition("#")
        path = page.parent / target if target else page
        assert path.exists(), url
        if not anchor:
            continue
        body = path.read_text(encoding="utf-8")
        if re.fullmatch(r"L\d+", anchor):
            assert 0 < int(anchor[1:]) <= len(body.splitlines())
        else:
            headings = re.findall(r"^#{1,6} (.+)$", body, re.MULTILINE)
            assert anchor in [
                re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings
            ], url
    targets = sorted(set(re.findall(r"(?:^|`|&& )make ([a-z][a-z0-9-]+)", text, re.MULTILINE)))
    if targets:
        subprocess.run(["make", "-n", *targets], check=True, stdout=subprocess.DEVNULL)


def test_demo_links_point_at_the_quoted_source_lines():
    document = Path("README.md").read_text()
    for edition, seconds in [("r1", 20), ("r2", 47)]:
        link = re.search(rf"\((examples/finch-{edition}.md)#L(\d+)\)", document)
        line = Path(link[1]).read_text().splitlines()[int(link[2]) - 1]
        assert edition.upper() in line and f"{seconds} seconds" in line


def test_unit_job_commands_match_the_quality_guide():
    guide = Path("docs/QUALITY.md").read_text(encoding="utf-8")
    row = next(line for line in guide.splitlines() if line.startswith("| unit |"))
    workflow = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    job = re.split(
        r"^  [\w-]+:", workflow.split("\n  unit:\n", 1)[1], maxsplit=1, flags=re.MULTILINE
    )[0]
    commands = re.findall(r"\bmake [a-z][a-z0-9-]+", job)
    assert commands and re.findall(r"`(make [^`]+)`", row) == commands
