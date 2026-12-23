"""Run native document readers in a short-lived process with bounded output."""

import json
import subprocess
import sys
from pathlib import Path

from fastapi import HTTPException


def extract_binary(kind: str, raw: bytes):
    try:
        result = subprocess.run(
            [sys.executable, "-I", str(Path(__file__).with_name("reader.py")), kind],
            input=raw,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={"PYTHONIOENCODING": "utf-8"},
            timeout=15,
            check=True,
        )
        data = json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(408, "Extraction timed out. Try a smaller document.") from None
    except (subprocess.CalledProcessError, ValueError, OSError):
        raise HTTPException(422, "Unreadable document. Re-export without encryption.") from None
    if "error" in data:
        raise HTTPException(data["status"], data["error"])
    return data["parts"], data["ocr_pages"]
