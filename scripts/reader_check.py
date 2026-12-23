"""Exercise the local reader with two original manuals, a real worker and Ollama."""

import json
import os
import subprocess
from base64 import b64encode
from io import BytesIO
from pathlib import Path

import pymupdf
from docx import Document

from scripts.demo import COMPARE, MANUALS
from scripts.local_models import local_models
from scripts.sandbox import credentials, isolated_database
from scripts.test_worker import worker
from scripts.web_check import workspace


def manuals():
    # Preserve the hand-checked source facts while exercising both binary readers.
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((64, 96), MANUALS["finch"].splitlines()[8])
        page = pdf.new_page()
        page.insert_text((64, 96), "Finch Recorder / Replay buffer")
        page.insert_text((64, 132), MANUALS["finch"].splitlines()[4])
        page.insert_text((64, 168), "Press Replay once to save the clip in the Videos folder.")
        finch = pdf.tobytes()
    doc = Document()
    doc.add_heading("Heron Recorder", 1)
    doc.add_heading("Replay buffer", 2)
    doc.add_paragraph(MANUALS["heron"].splitlines()[4])
    doc.add_heading("Local export", 2)
    doc.add_paragraph(MANUALS["heron"].splitlines()[8])
    output = BytesIO()
    doc.save(output)
    return {
        "Finch Recorder.pdf": b64encode(finch).decode(),
        "Heron Recorder.docx": b64encode(output.getvalue()).decode(),
    }


def demonstrate():
    folder = Path("output/playwright").resolve()
    folder.mkdir(exist_ok=True, parents=True)
    with (
        isolated_database() as settings,
        local_models(settings),
        workspace(settings) as (url, _),
        worker(settings) as process,
    ):
        subprocess.run(
            ["node", "checks/lifecycle.mjs"],
            cwd="web",
            env=dict(os.environ, ATLAS_WEB_URL=url, ATLAS_SHOTS=str(folder)),
            input=json.dumps(
                {
                    "credentials": credentials(settings),
                    "question": COMPARE,
                    "files": manuals(),
                    "waitMs": max(180, settings.model_timeout * 2) * 1000,
                }
            ),
            text=True,
            check=True,
            timeout=max(900, settings.model_timeout * 16),
        )
        assert process.poll() is None


if __name__ == "__main__":
    demonstrate()
