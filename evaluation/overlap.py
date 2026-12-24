"""Lexical review cues against the pinned development split. No inference or gold transfer."""

import re
import unicodedata
from pathlib import Path

from experiments import devset

NEAR = 0.70
SPAN = 6
LETTERS = 8
HAN = 4
CODE_LENGTH = 4


def development():
    _, questions = devset.read_set()
    manuals = {
        p.name: p.read_text(encoding="utf-8")
        for p in sorted((devset.ROOT / "manuals").glob("*.txt"))
    }
    return manuals, questions


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.findall(r"[a-z]+|[0-9]+|[\u3400-\u9fff]", text)


def paragraphs(manuals):
    return {
        f"{Path(name).stem}:{line}": tokens(text)
        for name, content in manuals.items()
        for line, text in enumerate(content.splitlines(), 1)
        if text.strip()
    }


def shingles(text, n):
    return {tuple(text[i : i + n]) for i in range(len(text) - n + 1)}


def trigrams(text):
    return shingles("".join(tokens(text)), 3)


def distinctive(alias):
    # Short values like 60 and common units like mm are not sufficient evidence.
    words = tokens(alias)
    letters = sum(len(s) for s in words if s.isalpha())
    han = sum("\u3400" <= s <= "\u9fff" for s in words)
    code = bool(words and words[0].isalpha() and any(s.isdigit() for s in words))
    if letters >= LETTERS or han >= HAN or (code and len("".join(words)) >= CODE_LENGTH):
        return " " + " ".join(words) + " "
    return None


def audit(manuals, cases):
    """Return deterministic, locator-only flags for humans to resolve before locking."""
    files, questions = development()
    dev = paragraphs(files)
    passages = paragraphs(manuals)
    dev_questions = {row["id"]: trigrams(row["query"]) for row in questions}
    evidence = {key for row in questions for key in row["evidence"]}
    answers = {key: " " + " ".join(dev[key]) + " " for key in sorted(evidence)}
    spans = {key: shingles(words, SPAN) for key, words in dev.items()}
    flags = []

    def flag(key, reason, reference):
        flags.append({"id": key, "reason": reason, "reference": reference})

    for name in sorted(manuals):
        stem = Path(name).stem
        if name in files:
            flag(name, "manual_stem", stem)
    for key, words in passages.items():
        source, line = key.rsplit(":", 1)
        shared = shingles(words, SPAN)
        for ref, original in dev.items():
            if words and words == original:
                flag(f"{source}.txt:{line}", "same_paragraph", ref)
            elif shared & spans[ref]:
                flag(f"{source}.txt:{line}", "shared_span", ref)

    for row in cases:
        grams = trigrams(row["question"])
        for ref, other in dev_questions.items():
            if grams and 2 * len(grams & other) / (len(grams) + len(other)) >= NEAR:
                flag(row["id"], "near_question", ref)
        phrases = {distinctive(s) for group in row["facts"] for s in group} - {None}
        for ref, passage in answers.items():
            if any(phrase in passage for phrase in phrases):
                flag(row["id"], "answer_overlap", ref)

    return {
        "development_questions": len(questions),
        "development_paragraphs": len(dev),
        "development_evidence": len(evidence),
        "questions": len(cases),
        "paragraphs": len(passages),
        "thresholds": {
            "trigram_dice": NEAR,
            "shared_tokens": SPAN,
            "alias_letters": LETTERS,
            "alias_han": HAN,
            "alias_code_length": CODE_LENGTH,
        },
        "flags": flags,
    }
