"""Track uncommitted original files across PostgreSQL and MinIO."""

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session

from atlas.database import DocumentVersion, PendingOriginal, engine_for
from atlas.storage import StorageError

UPLOAD_LOCK = 18643


class OriginalUploads:
    def __init__(self, settings, store):
        # The independent commit must work even when all request connections are busy.
        self.engine = engine_for(settings)
        self.store = store

    def close(self):
        self.engine.dispose()

    def recover(self):
        with Session(self.engine) as db:
            candidates = db.scalars(select(PendingOriginal.id)).all()
            db.commit()
            for version_id in candidates:
                with db.begin():
                    if not db.scalar(
                        select(func.pg_try_advisory_xact_lock(UPLOAD_LOCK, version_id))
                    ):
                        continue
                    # Re-read under the lock. The uploader may have committed since the scan.
                    pending = db.get(PendingOriginal, version_id)
                    if pending is None:
                        continue
                    if db.get(DocumentVersion, version_id) is None:
                        try:
                            self.store.remove(pending)
                        except StorageError:
                            # Keep the record and retry when the object store is available.
                            return
                    db.execute(delete(PendingOriginal).where(PendingOriginal.id == version_id))

    def save(self, db, version, fresh, raw):
        if not fresh:
            # A repeated PUT can only restore the bytes of an already committed version.
            self.store.put(version, raw)
            return

        db.execute(select(func.pg_advisory_xact_lock(UPLOAD_LOCK, version.id)))
        # Commit the key independently so a lost response or crash cannot roll it back.
        with self.engine.begin() as conn:
            conn.execute(
                insert(PendingOriginal).values(
                    id=version.id, document_id=version.document_id, fingerprint=version.fingerprint
                )
            )
        try:
            self.store.put(version, raw)
        except StorageError:
            db.rollback()
            self.recover()
            raise
        # Only a successful commit of the version can retire this recovery record.
        db.execute(delete(PendingOriginal).where(PendingOriginal.id == version.id))
