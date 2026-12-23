"""Explicit opt-in installation of the two pinned public reranker artifacts."""

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from atlas.rerank import DIRECTORY, FILES, MODEL, REVISION, verified


def install(host):
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=DIRECTORY) as tmp:
        for asset, checksum in FILES.items():
            target = DIRECTORY / Path(asset).name
            if target.is_file() and verified(target, checksum):
                continue
            path = Path(tmp) / target.name
            url = f"https://{host}/{MODEL}/resolve/{REVISION}/{asset}"
            subprocess.run(
                [
                    "curl",
                    "-qfsSL",
                    "--proto",
                    "=https",
                    "--connect-timeout",
                    "15",
                    "--max-time",
                    "900",
                    "--retry",
                    "2",
                    "-o",
                    str(path),
                    url,
                ],
                check=True,
            )
            if not verified(path, checksum):
                raise ValueError(f"Digest mismatch for {asset}")
            path.replace(target)
    print(f"Verified {MODEL}@{REVISION}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--host", choices=("huggingface.co", "hf-mirror.com"), default="huggingface.co"
    )
    install(parser.parse_args().host)
