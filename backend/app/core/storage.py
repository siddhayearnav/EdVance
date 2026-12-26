"""Private document storage abstraction.

Files are never stored in a web-served directory and are only ever streamed through an
authorised API endpoint. `LocalStorage` is used in development; `S3Storage` is an adapter for
any S3-compatible object store (AWS S3, MinIO, ...); `VercelBlobStorage` uses a private Vercel Blob store. If STORAGE_ENCRYPTION_KEY is set, file
bytes are encrypted at rest with Fernet (AES-128-CBC + HMAC-SHA256).
"""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings


FERNET_PREFIX = b"gAAAAA"  # how every encrypted file starts; no PDF, JPEG or PNG does


class StorageError(Exception):
    pass


class _Cipher:
    def __init__(self, key: str | None):
        self._fernet = None
        if key:
            from cryptography.fernet import Fernet

            self._fernet = Fernet(key.encode())

    @property
    def enabled(self) -> bool:
        return self._fernet is not None

    def encrypt(self, data: bytes) -> bytes:
        return self._fernet.encrypt(data) if self._fernet else data

    def decrypt(self, data: bytes) -> bytes:
        if not data.startswith(FERNET_PREFIX):
            return data  # stored before encryption was turned on
        from cryptography.fernet import InvalidToken

        try:
            if self._fernet:
                return self._fernet.decrypt(data)
        except InvalidToken:
            pass
        raise StorageError("The file is encrypted with a different STORAGE_ENCRYPTION_KEY")


class DocumentStorage(ABC):
    def __init__(self, cipher: _Cipher):
        self.cipher = cipher

    @property
    def encrypts(self) -> bool:
        return self.cipher.enabled

    def save(self, key: str, data: bytes) -> None:
        self._put(key, self.cipher.encrypt(data))

    def load(self, key: str) -> bytes:
        return self.cipher.decrypt(self._get(key))

    @abstractmethod
    def _put(self, key: str, data: bytes) -> None: ...

    @abstractmethod
    def _get(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...

    @abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalStorage(DocumentStorage):
    def __init__(self, root: Path, cipher: _Cipher):
        super().__init__(cipher)
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root not in p.parents:
            raise StorageError("Invalid storage key")
        return p

    def _put(self, key: str, data: bytes) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)

    def _get(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise StorageError("File not found in storage")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        if path.exists():
            path.unlink()

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


class S3Storage(DocumentStorage):  # pragma: no cover - requires external service
    """S3-compatible adapter. Requires `boto3` and S3_* settings (see .env.example)."""

    def __init__(self, cipher: _Cipher):
        super().__init__(cipher)
        s = get_settings()
        if not s.s3_bucket:
            raise StorageError("S3_BUCKET is required when STORAGE_BACKEND=s3")
        try:
            import boto3
        except ImportError as exc:
            raise StorageError("boto3 is not installed; pip install boto3 to use S3 storage") from exc
        self.bucket = s.s3_bucket
        self.client = boto3.client(
            "s3", endpoint_url=s.s3_endpoint_url, aws_access_key_id=s.s3_access_key, aws_secret_access_key=s.s3_secret_key
        )

    def _put(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=key, Body=data, ServerSideEncryption="AES256")

    def _get(self, key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:
            return False


class VercelBlobStorage(DocumentStorage):
    """Private Vercel Blob store. Credentials come from the store's connection to the Vercel project:
    BLOB_STORE_ID plus the token Vercel adds to each request (see main.py), or BLOB_READ_WRITE_TOKEN."""

    def _call(self, name: str, *args, **kwargs):
        from vercel import blob
        from vercel.blob import sync

        try:
            return getattr(sync, name)(*args, **kwargs)
        except blob.BlobNotFoundError as exc:
            raise StorageError("File not found in storage") from exc
        except blob.BlobError as exc:
            raise StorageError(str(exc)) from exc

    def _put(self, key: str, data: bytes) -> None:
        self._call("put_blob", key, data, access="private", content_type="application/octet-stream")

    def _get(self, key: str) -> bytes:
        return self._call("get_blob", key, access="private").body

    def delete(self, key: str) -> None:
        self._call("delete_blob", key)

    def exists(self, key: str) -> bool:
        from vercel import blob

        try:
            self._call("head_blob", key)
            return True
        except StorageError as exc:
            if isinstance(exc.__cause__, blob.BlobNotFoundError):
                return False
            raise


@lru_cache
def get_storage() -> DocumentStorage:
    s = get_settings()
    cipher = _Cipher(s.storage_encryption_key)
    if s.storage_backend == "s3":
        return S3Storage(cipher)
    if s.storage_backend == "vercel_blob":
        return VercelBlobStorage(cipher)
    return LocalStorage(s.storage_root_path, cipher)
