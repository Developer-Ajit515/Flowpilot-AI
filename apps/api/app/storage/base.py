"""File storage abstraction: local disk for development, S3-compatible
object storage (AWS S3 / MinIO) for production. Binary files never live
in PostgreSQL — only storage keys and metadata do."""
from __future__ import annotations

from abc import ABC, abstractmethod


class FileStorage(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str) -> None:
        ...

    @abstractmethod
    def load(self, key: str) -> bytes:
        ...

    @abstractmethod
    def delete(self, key: str) -> None:
        ...


def get_storage() -> FileStorage:
    from app.core.config import get_settings

    settings = get_settings()
    if settings.storage_backend == "s3":
        from app.storage.s3 import S3Storage

        return S3Storage(
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            bucket=settings.s3_bucket,
        )
    from app.storage.local import LocalStorage

    return LocalStorage(settings.storage_local_path)
