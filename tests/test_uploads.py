from __future__ import annotations

import io

import pytest
from fastapi import HTTPException, UploadFile

from app.storage import validate_image_upload


@pytest.mark.asyncio
async def test_corrupt_image_is_rejected():
    upload = UploadFile(
        filename="fake.jpg",
        file=io.BytesIO(b"not an image"),
        headers={"content-type": "image/jpeg"},
    )
    with pytest.raises(HTTPException) as error:
        await validate_image_upload(upload)
    assert error.value.status_code == 400
