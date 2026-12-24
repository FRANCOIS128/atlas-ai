"""Private page previews for the optional visual experiment."""

import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from atlas.auth import library_access
from atlas.documents import download, original
from atlas.retrieval import DB
from visual import regions

router = APIRouter(prefix="/visual", dependencies=[Depends(library_access)])


@router.get("/{document_id}/{version_id}/{chunk_id}", response_class=Response)
def page(document_id: int, version_id: int, chunk_id: int, request: Request, db: DB):
    passage = original(document_id, version_id, chunk_id, db)
    if passage["page"] is None or not passage["filename"].lower().endswith(".pdf"):
        raise HTTPException(404, "No PDF page for this passage.")
    raw = download(document_id, version_id, request, db).body
    try:
        png, meta = regions.preview(raw, passage["page"], passage["section"], passage["text"])
    except TimeoutError:
        raise HTTPException(503, "Preview temporarily unavailable. Retry later.") from None
    except ValueError:
        raise HTTPException(422, "Cannot locate a unique region on this page.") from None
    # No prepared bytes or metadata may leave after revocation during rendering.
    original(document_id, version_id, chunk_id, db)
    meta.update(document_id=document_id, version_id=version_id, chunk_id=chunk_id)
    return Response(
        png,
        media_type="image/png",
        headers={
            "Cache-Control": "no-store",
            "X-Atlas-Region": json.dumps(meta, separators=(",", ":")),
        },
    )
