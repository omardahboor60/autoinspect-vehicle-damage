"""Inspection photos: upload, list, metadata, private content delivery and deletion.

Photos are never served from a static directory. ``.../content`` streams the bytes only after
the session and ownership checks, with ``Cache-Control: private`` so shared caches never keep
them.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Request, Response, UploadFile, status

from app.api.deps import CsrfAuth, CurrentAuth, InspectionServiceDep, SettingsDep
from app.core.errors import FileTooLargeError
from app.models.enums import ViewAngle
from app.schemas.resources import DeletionReport, InspectionImageList, InspectionImageRead

router = APIRouter(prefix="/inspections/{inspection_id}/images", tags=["images"])

READ_CHUNK = 1024 * 1024


def _read_limited(upload: UploadFile, limit: int) -> bytes:
    """Read at most ``limit`` bytes; fail as soon as the file is larger."""
    chunks: list[bytes] = []
    total = 0
    while chunk := upload.file.read(READ_CHUNK):
        total += len(chunk)
        if total > limit:
            raise FileTooLargeError(f"The file exceeds the {limit // (1024 * 1024)} MB limit.")
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("", response_model=InspectionImageRead, status_code=status.HTTP_201_CREATED)
def upload_image(
    inspection_id: uuid.UUID,
    ctx: CsrfAuth,
    service: InspectionServiceDep,
    settings: SettingsDep,
    file: Annotated[UploadFile, File(description="JPEG, PNG or WebP photo")],
    declared_view: Annotated[ViewAngle | None, Form()] = None,
) -> InspectionImageRead:
    try:
        data = _read_limited(file, settings.max_upload_bytes)
    finally:
        file.file.close()
    return service.upload_image(
        ctx.user, inspection_id, data=data, filename=file.filename, declared_view=declared_view
    )


@router.get("", response_model=InspectionImageList)
def list_images(
    inspection_id: uuid.UUID, ctx: CurrentAuth, service: InspectionServiceDep, settings: SettingsDep
) -> InspectionImageList:
    items = service.list_images(ctx.user, inspection_id)
    return InspectionImageList(
        items=items, total=len(items), max_images=settings.max_images_per_inspection
    )


@router.get("/{image_id}", response_model=InspectionImageRead)
def get_image(
    inspection_id: uuid.UUID, image_id: uuid.UUID, ctx: CurrentAuth, service: InspectionServiceDep
) -> InspectionImageRead:
    return service.get_image(ctx.user, inspection_id, image_id)


@router.get(
    "/{image_id}/content",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}},
    summary="Image bytes (owner only)",
)
def image_content(
    inspection_id: uuid.UUID,
    image_id: uuid.UUID,
    request: Request,
    ctx: CurrentAuth,
    service: InspectionServiceDep,
    variant: Annotated[Literal["original", "thumbnail"], Query()] = "original",
) -> Response:
    content = service.image_content(
        ctx.user, inspection_id, image_id, thumbnail=variant == "thumbnail"
    )
    headers = {
        # Private to this browser; never stored by shared caches or proxies.
        "Cache-Control": "private, max-age=300",
        "ETag": content.etag,
        "Content-Disposition": "inline",
        "Vary": "Cookie",
    }
    if request.headers.get("if-none-match") == content.etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(content=content.data, media_type=content.content_type, headers=headers)


@router.delete("/{image_id}", response_model=DeletionReport)
def delete_image(
    inspection_id: uuid.UUID, image_id: uuid.UUID, ctx: CsrfAuth, service: InspectionServiceDep
) -> DeletionReport:
    return service.delete_image(ctx.user, inspection_id, image_id)
