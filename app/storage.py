from __future__ import annotations

import hashlib
import io
import os
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException, UploadFile
from minio import Minio
from PIL import Image, UnidentifiedImageError

from app.antivirus import AntivirusUnavailable, MalwareDetected, scan_bytes
from app.config import get_settings


settings = get_settings()
ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


async def validate_image_upload(file: UploadFile) -> tuple[bytes, str, int, int, str]:
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="Image exceeds the configured size limit")
    if not content:
        raise HTTPException(status_code=400, detail="Empty upload")
    try:
        with Image.open(io.BytesIO(content)) as image:
            image.verify()
        with Image.open(io.BytesIO(content)) as image:
            image.load()
            image_format = image.format
            width, height = image.size
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid or corrupted image") from exc
    if image_format not in ALLOWED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG and WEBP images are accepted",
        )
    content_type = ALLOWED_FORMATS[image_format]
    if file.content_type and file.content_type not in {
        *ALLOWED_FORMATS.values(),
        "application/octet-stream",
    }:
        raise HTTPException(status_code=400, detail="Declared MIME type is not allowed")
    try:
        scan_bytes(content)
    except MalwareDetected as exc:
        raise HTTPException(status_code=400, detail="Malware was detected in the upload") from exc
    except AntivirusUnavailable as exc:
        raise HTTPException(status_code=503, detail="Upload scanner is unavailable") from exc
    return content, content_type, width, height, hashlib.sha256(content).hexdigest()


class Storage:
    def __init__(self) -> None:
        self.backend = settings.storage_backend.lower()
        self.local_dir = settings.local_storage_dir
        self.client: Minio | None = None
        if self.backend == "minio":
            self.client = Minio(
                settings.minio_endpoint,
                access_key=settings.minio_access_key,
                secret_key=settings.minio_secret_key,
                secure=settings.minio_secure,
            )

    def ensure_ready(self) -> None:
        if self.backend == "minio":
            assert self.client
            if not self.client.bucket_exists(settings.minio_bucket):
                self.client.make_bucket(settings.minio_bucket)
        else:
            self.local_dir.mkdir(parents=True, exist_ok=True)

    def put(self, clinic_id: int, content: bytes, content_type: str) -> str:
        extension = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/webp": "webp",
        }[content_type]
        key = f"clinics/{clinic_id}/{uuid.uuid4()}.{extension}"
        if self.backend == "minio":
            assert self.client
            self.client.put_object(
                settings.minio_bucket,
                key,
                io.BytesIO(content),
                length=len(content),
                content_type=content_type,
            )
        else:
            path = self.local_dir / Path(key)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return key

    def read(self, key: str) -> bytes:
        if self.backend == "minio":
            assert self.client
            response = self.client.get_object(settings.minio_bucket, key)
            try:
                return response.read()
            finally:
                response.close()
                response.release_conn()
        return (self.local_dir / Path(key)).read_bytes()

    @contextmanager
    def materialize(self, key: str):
        if self.backend == "local":
            yield str(self.local_dir / Path(key))
            return
        handle = tempfile.NamedTemporaryFile(delete=False, suffix=Path(key).suffix)
        try:
            handle.write(self.read(key))
            handle.close()
            yield handle.name
        finally:
            try:
                os.unlink(handle.name)
            except FileNotFoundError:
                pass

    def presigned_get(self, key: str, expires_seconds: int = 300) -> str | None:
        if self.backend != "minio":
            return None
        from datetime import timedelta

        assert self.client
        return self.client.presigned_get_object(
            settings.minio_bucket,
            key,
            expires=timedelta(seconds=expires_seconds),
        )


storage = Storage()
