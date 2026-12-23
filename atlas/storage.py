"""Local object storage. Names supplied by a client never become object paths."""

import os
from contextlib import contextmanager
from functools import cached_property
from hashlib import sha256
from io import BytesIO

import urllib3
from dotenv import dotenv_values
from minio import Minio
from minio.error import MinioException, S3Error

from atlas.config import Settings

MAX_BYTES = 1_048_576


class StorageError(Exception):
    pass


class MissingOriginal(StorageError):
    pass


@contextmanager
def storage_errors():
    try:
        yield
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchBucket"}:
            raise MissingOriginal from None
        raise StorageError from None
    except (OSError, MinioException, urllib3.exceptions.HTTPError, ValueError):
        raise StorageError from None


class ObjectStore:
    bucket = "atlas-originals"

    def __init__(self, settings: Settings):
        self.settings = settings

    @cached_property
    def client(self):
        config = (
            os.environ
            if self.settings.compose_worker
            else dotenv_values(".cache/local-minio.env", interpolate=False)
        )
        if not config.get("MINIO_ROOT_PASSWORD"):
            raise StorageError
        return Minio(
            self.settings.minio_endpoint,
            access_key="atlas-local",
            secret_key=config["MINIO_ROOT_PASSWORD"],
            secure=False,
            region="us-east-1",
            http_client=urllib3.PoolManager(
                timeout=urllib3.Timeout(connect=2, read=8), retries=False
            ),
        )

    def key(self, version):
        return f"{self.settings.db_name}/{version.document_id}/{version.id}/{version.fingerprint}"

    def put(self, version, raw: bytes):
        if sha256(raw).hexdigest() != version.fingerprint or len(raw) > MAX_BYTES:
            raise StorageError
        with storage_errors():
            if not self.client.bucket_exists(self.bucket):
                try:
                    self.client.make_bucket(self.bucket)
                except S3Error as exc:
                    if exc.code != "BucketAlreadyOwnedByYou":
                        raise
            self.client.put_object(self.bucket, self.key(version), BytesIO(raw), len(raw))

    def get(self, version):
        with storage_errors():
            response = self.client.get_object(self.bucket, self.key(version))
            try:
                data = response.read(MAX_BYTES + 1)
            finally:
                response.close()
                response.release_conn()
        if len(data) > MAX_BYTES or sha256(data).hexdigest() != version.fingerprint:
            raise StorageError
        return data

    def remove(self, version):
        try:
            with storage_errors():
                self.client.remove_object(self.bucket, self.key(version))
        except MissingOriginal:
            pass

    def remove_remainders(self, document_id: int):
        # Older uploads could leave objects without a version row. Only sweep a
        # tombstoned document, using the trailing slash to isolate sibling IDs.
        prefix = f"{self.settings.db_name}/{document_id}/"
        try:
            with storage_errors():
                for item in self.client.list_objects(self.bucket, prefix=prefix, recursive=True):
                    self.client.remove_object(self.bucket, item.object_name)
        except MissingOriginal:
            pass

    def clear_test_objects(self):
        prefix = self.settings.db_name
        if not prefix.startswith("atlas_test_") or len(prefix) != len("atlas_test_") + 32:
            raise ValueError("Expected an isolated test database.")
        with storage_errors():
            if self.client.bucket_exists(self.bucket):
                for item in self.client.list_objects(
                    self.bucket, prefix=prefix + "/", recursive=True
                ):
                    self.client.remove_object(self.bucket, item.object_name)
