import json
from uuid import uuid4

import pytest

from atlas.answers import Question


@pytest.mark.parametrize(
    "text,locale,chinese",
    [
        ("Finch R2 的 replay buffer 是多少秒？", "en", True),
        ("Which version has a longer replay buffer?", "zh-CN", False),
        ("What does “回放” mean?", "zh-CN", False),
        ("如何打开 'Replay'？", "en", True),
        ("Refund policy?", "zh-CN", False),
        ("Refund Policy?", "zh-CN", False),
        ("“能保存多久？”", "en", True),
        ("WHY?", "zh-CN", False),
        ("Finch Recorder R2?", "zh-CN", True),
        ("R1 / R2?", "zh-CN", True),
        ("R1 vs R2?", "zh-CN", True),
        ("PDF?", "zh-CN", True),
        ("123?", "zh-CN", True),
        ("123?", "en", False),
        ("R1 / R2?", None, False),
        ("What does “回放” mean?", None, True),
    ],
)
def test_answer_language(text, locale, chinese):
    question = Question(question=text, ui_language=locale)
    assert question.use_chinese() is chinese
    assert question.query == text
    assert "ui_language" not in question.options()


def test_language_hint_reaches_all_answer_paths_without_changing_history(client, monkeypatch):
    body = {"question": "R2?", "ui_language": "zh-CN"}
    assert client.post("/ask", json=body).json()["answer"] == "暂无已索引的资料。"
    assert client.post("/ask", json=dict(body, ui_language="bad")).status_code == 422

    fact = "R2 records 27 seconds."
    client.post("/documents", files={"file": ("test.txt", fact)}).raise_for_status()
    root = "/collections/1/conversations"
    thread = client.post(root, json={"title": "R2"}).raise_for_status().json()
    path = f"{root}/{thread['id']}"
    prompts = []

    def capture(messages, schema):
        prompts.append(messages)
        return '{"claims":[]}'

    monkeypatch.setattr(client.app.state.models, "generate", capture, raising=False)
    question = "How much is delivery?"
    assert "sources" in client.post("/ask", json=dict(body, question=question)).json()["answer"]
    first = client.post(path + "/messages", json=body).raise_for_status().json()
    stream = dict(body, request_id=str(uuid4()))
    client.post(path + "/stream", json=stream).raise_for_status()
    # Changing the UI later cannot regenerate a committed turn.
    client.post(path + "/stream", json=dict(stream, ui_language="en")).raise_for_status()
    history = client.get(path + "/messages").raise_for_status().json()
    assert history[0] == first
    assert len(history) == 2
    for entry in history:
        assert entry["question"] == body["question"]
        assert entry["answer"] == "现有资料未说明这一点。"
        assert "ui_language" not in entry["retrieval"]["options"]
    assert len(prompts) == 3
    for messages, expected, lang in zip(
        prompts, [question, "R2?", "R2?"], ["English", "Chinese", "Chinese"], strict=True
    ):
        assert messages[0]["content"].endswith(f"Write claim in {lang}.")
        payload = json.loads(messages[1]["content"])
        assert payload["question"] == expected
        assert payload["evidence"][0]["text"] == fact
