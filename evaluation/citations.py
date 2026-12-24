"""Verify source identity and copied text independently of factual support."""

from hashlib import sha256

from evaluation.protocol import digest

IDS = ("document_id", "version_id", "chunk_id", "line_start", "line_end")
SOURCE = (*IDS, "filename", "section", "page", "block")


def same_source(row, reference):
    return all(
        k in row
        and k in reference
        and type(row[k]) is type(reference[k])
        and row[k] == reference[k]
        for k in SOURCE
    )


def valid_hit(data, catalog, hit):
    if not isinstance(hit, dict) or not all(type(hit.get(k)) is int and hit[k] > 0 for k in IDS):
        return False
    name = hit.get("filename")
    line = hit["line_start"]
    key = f"{name}:{line}"
    ref = catalog.get(key)
    if not isinstance(name, str) or not isinstance(ref, dict) or not same_source(hit, ref):
        return False
    manual = data.manuals.get(name, "")
    lines = manual.splitlines()
    return (
        hit.get("locator") == key
        and line == hit["line_end"] <= len(lines)
        and hit["page"] is None
        and hit["block"] is None
        and isinstance(hit["section"], str)
        and bool(lines[line - 1].strip())
        and ref.get("file_hash") == sha256(manual.encode()).hexdigest()
        and hit.get("text_hash") == digest(lines[line - 1])
    )


def valid_citation(data, catalog, ranks, citation):
    if not isinstance(citation, dict):
        return False
    source = citation.get("source_id")
    if type(source) is not int or not 1 <= source <= len(ranks):
        return False
    hit = ranks[source - 1]
    if not valid_hit(data, catalog, hit) or not same_source(citation, hit):
        return False
    excerpt = data.passage(hit["locator"])
    quotes = citation.get("quotes")
    return (
        citation.get("excerpt") == excerpt
        and isinstance(quotes, list)
        and bool(quotes)
        and all(isinstance(q, str) and q.strip() and q in excerpt for q in quotes)
    )
