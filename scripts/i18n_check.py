"""Exercise both languages on a disposable local stack with real Finch documents."""

import json
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.local_models import local_models
from scripts.sandbox import credentials, isolated_database
from scripts.showcase import EDITIONS, ENGLISH_QUESTION, QUESTION
from scripts.test_worker import worker
from scripts.web_check import workspace


def main():
    shots = Path("output/playwright/i18n").resolve()
    shots.mkdir(parents=True, exist_ok=True)
    with (
        isolated_database() as settings,
        local_models(settings),
        workspace(settings) as (url, _),
        worker(settings) as process,
        TemporaryDirectory(prefix="atlas-locale-") as profile,
    ):
        subprocess.run(
            ["node", "checks/i18n.mjs"],
            cwd="web",
            env=dict(os.environ, ATLAS_WEB_URL=url, ATLAS_SHOTS=str(shots), ATLAS_PROFILE=profile),
            input=json.dumps(
                {
                    "credentials": credentials(settings),
                    "files": EDITIONS,
                    "questions": {"en": ENGLISH_QUESTION, "zh-CN": QUESTION},
                    "waitMs": max(180, settings.model_timeout * 3) * 1000,
                }
            ),
            text=True,
            check=True,
            timeout=max(600, settings.model_timeout * 10),
        )
        assert process.poll() is None


if __name__ == "__main__":
    main()
