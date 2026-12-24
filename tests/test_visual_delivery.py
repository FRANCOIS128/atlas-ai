import pytest

from visual.delivery import replay
from visual.protocol import ROOT, decision


def test_replay_decision_and_inconsistent_totals(tmp_path):
    report = replay()
    assert decision(**report["gate"]) == "on-demand"
    assert report["gate"]["extra_ms"] == pytest.approx(737.341)
    for name in ("text", "ocr"):
        filename = name + ".json"
        (tmp_path / filename).write_bytes((ROOT / filename).read_bytes())
    (tmp_path / "comparison.json").write_text("{}")
    with pytest.raises(ValueError, match="summary"):
        replay(tmp_path)


def test_failure_record_excludes_payloads(monkeypatch, tmp_path):
    import json

    from visual import delivery, run

    def fail(_output):
        raise RuntimeError("private details")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run, "execute", fail)
    with pytest.raises(RuntimeError):
        delivery.repeat()
    (path,) = tmp_path.glob(".cache/nacre/*/failure.json")
    assert json.loads(path.read_text()) == {
        "completed": False,
        "arm": "text",
        "http": None,
        "error": "RuntimeError",
    }


def test_default_replay_keeps_both_decisions(monkeypatch, capsys):
    import sys

    from visual.delivery import main

    monkeypatch.setattr(sys, "argv", ["visual.delivery"])
    main()
    printed = capsys.readouterr().out
    assert printed.count("Decision for this pair:") == 2
    assert "Decision for this pair: on-demand" in printed
    assert "Decision for this pair: off" in printed
    assert "warm-up" in printed and "504" in printed
    assert replay(ROOT / "recheck")["gate"]["extra_ms"] == pytest.approx(7123.629)


@pytest.mark.parametrize("payload", [{"detail": "private details"}, "private details"])
def test_measured_outage_retains_http_status_without_payload(tmp_path, monkeypatch, payload):
    import json

    import httpx2 as http

    from visual import delivery, run

    def respond(request):
        path = request.url.path
        if path == "/documents":
            return http.Response(200, json={"id": 1, "number": 1, "status": "indexed"})
        if path in {"/documents/1/chunks", "/search"}:
            return http.Response(200, json=[])
        assert path == "/ask"
        if "sample cover" in json.loads(request.content)["question"]:
            return http.Response(200, json={"status": "answered"})
        if isinstance(payload, str):
            return http.Response(503, text=payload)
        return http.Response(503, json=payload)

    def measure(_output):
        labels = {"cases": {"A1": {"file": "leaf-a.pdf"}}}
        with http.Client(
            base_url="http://testserver", transport=http.MockTransport(respond)
        ) as api:
            run.measure(api, "text", "/documents", {"leaf-a.pdf": b"fixture"}, labels)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(run, "execute", measure)
    with pytest.raises(http.HTTPStatusError):
        delivery.repeat()
    (path,) = tmp_path.glob(".cache/nacre/*/failure.json")
    assert json.loads(path.read_text()) == {
        "completed": False,
        "arm": "text",
        "error": "HTTPStatusError",
        "http": 503,
    }
