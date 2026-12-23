import subprocess

import pytest
from fastapi import HTTPException


def test_extractor_timeout_is_bounded_and_safe(monkeypatch):
    from atlas.extraction import extract_binary

    def timeout(*args, **kwargs):
        assert kwargs["timeout"] <= 15
        raise subprocess.TimeoutExpired("parser", 15, output=b"private input")

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(HTTPException) as exc:
        extract_binary("pdf", b"%PDF-1.7\n%%EOF")
    assert exc.value.status_code == 408 and "private" not in exc.value.detail
