"""Controlled examples use only invented text and inspect locator-only audit output."""

import json

from evaluation import overlap


def case(key, query, *aliases):
    return {
        "id": key,
        "question": query,
        "answerable": bool(aliases),
        "facts": [list(aliases)] if aliases else [],
        "evidence": [["new.txt:1"]] if aliases else [],
    }


def test_flags_copied_sources_questions_and_distinctive_answers(monkeypatch):
    source = "The shutter locks on a double press of the triangle key."
    reference = {"part.txt": source + "\n\nA grey control lever reports AB-191."}
    questions = [
        {
            "id": "D1",
            "query": "How long does the amber housing remain locked?",
            "evidence": ["part:1"],
        },
        {"id": "D2", "query": "打开取景器时应该先按哪一个按钮？", "evidence": ["part:3"]},
    ]
    monkeypatch.setattr(overlap, "development", lambda: (reference, questions))
    cases = [
        case("H1", "How long does the blue housing remain locked?", "AB-191"),
        case("H2", "打开取景器时应该先按哪个按钮？", "grey control lever"),
    ]
    manuals = {
        "new.txt": source.upper(),
        "supplement.txt": "A tap of the dial bypasses a double press of the triangle key.",
    }
    result = overlap.audit(manuals, cases)
    found = {(f["id"], f["reason"]) for f in result["flags"]}
    assert ("new.txt:1", "same_paragraph") in found
    assert ("supplement.txt:1", "shared_span") in found
    assert ("H1", "near_question") in found and ("H2", "near_question") in found
    assert ("H1", "answer_overlap") in found and ("H2", "answer_overlap") in found
    assert all(term not in json.dumps(result) for term in ("triangle", "AB-191", "housing", "grey"))


def test_number_alone_cannot_create_a_leak_flag(monkeypatch):
    monkeypatch.setattr(
        overlap,
        "development",
        lambda: (
            {"part.txt": "The blue lever permits 321 steps."},
            [{"id": "D1", "query": "When is the lever engaged?", "evidence": ["part:1"]}],
        ),
    )
    new = {"new.txt": "A spool absorbs 321 turns."}
    assert not overlap.audit(new, [case("H1", "How much yarn fits?", "321")])["flags"]


def test_frozen_development_questions_include_unanswerable_cases():
    manuals, questions = overlap.development()
    missing = next(item for item in questions if not item["evidence"])
    result = overlap.audit(manuals, [case("H1", missing["query"])])
    assert result["development_questions"] == 48
    assert any(
        f["reason"] == "near_question" and f["reference"] == missing["id"] for f in result["flags"]
    )
    assert any(f["reason"] == "manual_stem" for f in result["flags"])


def test_identifier_and_han_phrases_need_no_english_words(monkeypatch):
    monkeypatch.setattr(
        overlap,
        "development",
        lambda: (
            {"cedar1.txt": "E-417 表示基站坐标缺失。"},
            [{"id": "D1", "query": "第一版有哪些报错？", "evidence": ["cedar1:1"]}],
        ),
    )
    cases = [
        case("H1", "Find the code.", "Ｅ－４１７"),
        case("H2", "Which warning?", "基站坐标缺失"),
    ]
    result = overlap.audit({"new.txt": "An original instruction."}, cases)
    assert {f["id"] for f in result["flags"] if f["reason"] == "answer_overlap"} == {"H1", "H2"}
