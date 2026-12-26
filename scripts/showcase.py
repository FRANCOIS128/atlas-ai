"""Use only the two original manuals and accounts in a dedicated demo project."""

import argparse
import os
import re
import sys
import time
from contextlib import contextmanager
from getpass import getpass
from pathlib import Path

import httpx2 as http

from atlas.auth import provision

LIMITS = {"finch-r1.md": ("R1", 20), "finch-r2.md": ("R2", 47)}
EDITIONS = {name: (Path("examples") / name).read_text(encoding="utf-8") for name in LIMITS}
QUESTION = "请分别说明 Finch Recorder R1 和 R2 按 Replay 时各保存多少秒视频。"
GAP = "Finch Recorder 的退款期限是多少天？"
TEAM = "Recorder lab"
TITLE = "Replay across editions"
ENGLISH_TITLE = "Finch replay comparison (English)"
ENGLISH_QUESTION = "How many seconds of replay buffer do Finch Recorder R1 and R2 each save?"
ENGLISH_GAP = "What is the refund policy for Finch Recorder?"


def verify(answer, *, english=False):
    unit = r"seconds?\b" if english else "秒"
    if answer["status"] != "answered":
        raise ValueError("Expected an answer about both editions.")
    for name, (edition, seconds) in LIMITS.items():
        matches = [
            c
            for c in answer["citations"]
            if c["filename"] == name
            and c["line_start"] == c["line_end"] == 5
            and c["excerpt"] == EDITIONS[name].splitlines()[4]
        ]
        if len(matches) != 1 or not any(
            edition in line
            and re.search(rf"(?<![\d.]){seconds}[\s-]*{unit}", line, re.IGNORECASE)
            and line.endswith(f"[{matches[0]['source_id']}]")
            for line in answer["answer"].splitlines()
        ):
            raise ValueError(f"Check {name}, the answer and its source.")


@contextmanager
def login(stack, username, password):
    try:
        provision(stack.settings, username, password)
    except ValueError as exc:
        if str(exc) != "Account already provisioned.":
            raise
    with http.Client(
        base_url=stack.url + "/api/",
        headers={"X-Atlas-CSRF": "1", "Origin": stack.url},
        timeout=180,
        trust_env=False,
    ) as client:
        response = client.post("auth/login", json={"username": username, "password": password})
        if response.status_code == 401:
            raise RuntimeError("Use the original demo passwords for this project.")
        response.raise_for_status()
        try:
            yield client
        finally:
            failing = sys.exc_info()[0] is not None
            try:
                client.post("auth/logout").raise_for_status()
            except http.HTTPError:
                if not failing:
                    raise
                print("Demo logout unavailable during recovery.", file=sys.stderr)


def library(owner, viewer):
    teams = owner.get("workspaces").raise_for_status().json()
    if not teams:
        teams = [owner.post("workspaces", json={"name": TEAM}).raise_for_status().json()]
    if len(teams) != 1 or teams[0]["name"] != TEAM or teams[0]["role"] != "owner":
        raise RuntimeError("Unexpected workspace. Choose a fresh demo name.")
    ident = teams[0]["id"]
    owner.post(
        f"workspaces/{ident}/members", json={"username": "demo-reader", "role": "viewer"}
    ).raise_for_status()
    for client in (owner, viewer):
        client.headers["X-Atlas-Workspace"] = str(ident)
    return next(
        c["id"]
        for c in owner.get("collections").raise_for_status().json()
        if c["name"] == "Library"
    )


def seed(owner, cid):
    ids = []
    for name, body in EDITIONS.items():
        job = (
            owner.post(
                "imports", params={"collection_id": cid}, files={"file": (name, body.encode())}
            )
            .raise_for_status()
            .json()
        )
        url = f"imports/{job['id']}"
        if job["status"] == "failed" and job["retryable"]:
            owner.post(url + "/retry").raise_for_status()
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            job = owner.get(url).raise_for_status().json()
            if job["status"] == "ready":
                ids.append(job["document_id"])
                break
            if job["status"] == "failed":
                raise RuntimeError(
                    f"Import failed for {name}. Check worker and model availability."
                )
            time.sleep(0.5)
        else:
            raise TimeoutError(f"Timed out waiting for {name}")
    return ids


def demonstrate(owner, cid, *, english=False):
    title, comparison, gap = (
        (ENGLISH_TITLE, ENGLISH_QUESTION, ENGLISH_GAP) if english else (TITLE, QUESTION, GAP)
    )
    threads = f"collections/{cid}/conversations"
    history = owner.get(threads).raise_for_status().json()
    matches = [t for t in history if t["title"] == title]
    if len(matches) > 1:
        raise RuntimeError(f"Multiple conversations named {title}. Choose a fresh demo name.")
    thread = (
        matches[0]
        if matches
        else owner.post(threads, json={"title": title}).raise_for_status().json()
    )
    url = threads + f"/{thread['id']}/messages"
    previous = owner.get(url).raise_for_status().json()
    if previous and previous[0]["question"] != comparison:
        raise RuntimeError(f"Unrelated history in {title}. Choose a fresh demo name.")
    for question in (comparison, gap):
        result = next((r for r in previous if r["question"] == question), None)
        if not result:
            result = owner.post(url, json={"question": question}).raise_for_status().json()
        if question == comparison:
            verify(result, english=english)
            answer = result
        elif result["status"] != "insufficient_evidence" or result["citations"]:
            raise ValueError("Expected an explicit evidence gap without citations.")
        print(question, result["status"], result["answer"], flush=True)
    return url, answer


def confirm(owner, viewer, url, answer):
    history = owner.get(url).raise_for_status().json()
    gap = ENGLISH_GAP if answer["question"] == ENGLISH_QUESTION else GAP
    if answer not in history or not any(
        r["question"] == gap and r["status"] == "insufficient_evidence" and not r["citations"]
        for r in history
    ):
        raise ValueError("History changed")
    for c in answer["citations"]:
        src = "documents/{document_id}/versions/{version_id}/chunks/{chunk_id}".format(**c)
        passage = viewer.get(src).raise_for_status().json()
        if passage["text"] != c["excerpt"] or passage["line_start"] != 5:
            raise ValueError("Source changed")
        print(c["filename"], "line 5", passage["text"])
    if viewer.post("collections", json={"name": "Forbidden"}).status_code != 403:
        raise ValueError("Expected read-only access.")
    print("Viewer read the originals. Collection creation returned 403.", flush=True)


def run(stack, owner_password, reader_password, restart):
    if owner_password == reader_password or not all(
        12 <= len(value) <= 256 for value in (owner_password, reader_password)
    ):
        raise ValueError("Choose two different local passwords of 12 to 256 characters.")
    stack.start()
    with (
        login(stack, "demo-owner", owner_password) as owner,
        login(stack, "demo-reader", reader_password) as viewer,
    ):
        cid = library(owner, viewer)
        ids = seed(owner, cid)
        chats = [demonstrate(owner, cid), demonstrate(owner, cid, english=True)]
        for url, answer in chats:
            confirm(owner, viewer, url, answer)
        if restart:
            stack.restart()
            if ids != seed(owner, cid):
                raise ValueError("Repeated import changed document identity.")
            for url, answer in chats:
                confirm(owner, viewer, url, answer)
            print("Restart preserved both documents, both conversations and viewer access.")
    print("Open", stack.url, "and sign in as demo-owner or demo-reader.")


if __name__ == "__main__":
    from scripts.demo_stack import DemoStack

    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("start", "check", "stop"))
    args = parser.parse_args()
    stack = DemoStack(os.getenv("ATLAS_DEMO_NAME", "reader"))
    if args.action == "stop":
        stack.stop()
    else:
        run(
            stack,
            getpass("Demo owner password: "),
            getpass("Demo reader password: "),
            args.action == "check",
        )
