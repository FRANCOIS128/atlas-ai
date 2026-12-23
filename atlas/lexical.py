"""PostgreSQL exact-token and Han substring scoring."""

import re

from sqlalchemy import Text, bindparam, column, distinct, func, select
from sqlalchemy.dialects.postgresql import ARRAY

from atlas.database import Chunk
from atlas.database import DocumentVersion as Version

TOKEN = r"[a-z0-9]+(?:[_.-][a-z0-9]+)*"
HAN = r"[\u3400-\u9fff]+"
STOP = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "do",
    "does",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "the",
    "to",
    "what",
    "when",
    "where",
    "which",
    "with",
}


def terms(text):
    words = sorted(set(re.findall(TOKEN, text.lower())) - STOP)
    grams = set()
    for run in re.findall(HAN, text):
        grams.update(run[i : i + 2] for i in range(max(1, len(run) - 1)))
    return words, sorted(grams)


def lexical_score(text):
    words, grams = terms(text)
    source = func.lower(func.concat_ws(" ", Version.filename, Chunk.section, Chunk.text))
    parts = []
    if words:
        # Tokenize the passage with a fixed expression. User input is only data.
        tokens = (
            func.regexp_matches(source, TOKEN, "g")
            .table_valued(column("pieces", ARRAY(Text)))
            .render_derived()
        )
        token = tokens.c.pieces[1]
        count = func.count(distinct(token))
        identifiers = count.filter(token.op("~")("[0-9_.-]"))
        parts.append(
            select(count + 2 * identifiers)
            .select_from(tokens)
            .where(token.in_(words))
            .correlate(Chunk, Version)
            .scalar_subquery()
        )
    if grams:
        han = (
            func.unnest(bindparam("grams", grams, type_=ARRAY(Text)))
            .table_valued(column("gram", Text))
            .render_derived()
        )
        parts.append(
            select(func.count())
            .select_from(han)
            .where(func.strpos(source, han.c.gram) > 0)
            .correlate(Chunk, Version)
            .scalar_subquery()
        )
    return sum(parts) if parts else None
