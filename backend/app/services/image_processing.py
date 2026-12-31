"""Image validation and sanitisation (pure functions, no I/O besides the given bytes).

Pipeline for every upload:

1. Size limits on the raw bytes (empty / too large).
2. Format detection from the **decoded content** (Pillow), never from the filename or the
   client's Content-Type. Only JPEG, PNG and WebP are accepted; animations are rejected.
3. Pixel-count limit checked from the header **before** decoding (decompression bombs);
   Pillow's own bomb guard is turned into a hard error as a second line of defence.
4. Full decode (``verify`` + ``load``) so truncated or corrupted files are rejected.
5. EXIF orientation applied, then the pixels are copied into a brand-new RGB image, which
   drops EXIF (including GPS), XMP, ICC, text chunks and any other metadata.
6. Dimension limits on the oriented image.
7. Re-encode to a canonical file (same format family), SHA-256 of the canonical bytes,
   and a JPEG thumbnail.
"""

from __future__ import annotations

import hashlib
import io
import warnings
from dataclasses import dataclass
from typing import Final

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings
from app.core.errors import (
    EmptyFileError,
    FileTooLargeError,
    ImageDimensionsError,
    ImageTooManyPixelsError,
    ImageUndecodableError,
    UnsupportedImageFormatError,
)

SUPPORTED_FORMATS: Final[dict[str, tuple[str, str]]] = {
    # Pillow format -> (content type, canonical file extension)
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}
THUMBNAIL_CONTENT_TYPE: Final = "image/jpeg"


@dataclass(frozen=True, slots=True)
class ImageLimits:
    max_bytes: int
    max_pixels: int
    min_side_px: int
    max_side_px: int
    thumbnail_max_side_px: int
    jpeg_quality: int
    thumbnail_quality: int

    @classmethod
    def from_settings(cls, settings: Settings) -> ImageLimits:
        return cls(
            max_bytes=settings.max_upload_bytes,
            max_pixels=settings.max_image_pixels,
            min_side_px=settings.min_image_side_px,
            max_side_px=settings.max_image_side_px,
            thumbnail_max_side_px=settings.thumbnail_max_side_px,
            jpeg_quality=settings.jpeg_quality,
            thumbnail_quality=settings.thumbnail_quality,
        )


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    """A sanitised canonical image plus its derived thumbnail and metadata."""

    data: bytes
    content_type: str
    extension: str
    source_format: str
    width: int
    height: int
    sha256: str
    thumbnail: bytes
    thumbnail_width: int
    thumbnail_height: int
    orientation_corrected: bool
    metadata_removed: bool

    @property
    def size_bytes(self) -> int:
        return len(self.data)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _open(data: bytes) -> Image.Image:
    try:
        return Image.open(io.BytesIO(data))
    except UnidentifiedImageError as exc:
        raise UnsupportedImageFormatError(
            "The file is not a recognised image. Use JPEG, PNG or WebP."
        ) from exc
    except (OSError, ValueError, SyntaxError) as exc:
        raise ImageUndecodableError() from exc


def _has_metadata(img: Image.Image) -> bool:
    keys = {"exif", "icc_profile", "xmp", "XML:com.adobe.xmp", "comment", "Description"}
    if keys & set(img.info):
        return True
    try:
        return len(img.getexif()) > 0
    except Exception:  # malformed EXIF counts as metadata to remove
        return True


def process_image(data: bytes, limits: ImageLimits) -> ProcessedImage:
    """Validate ``data`` and return a sanitised canonical image. Raises ``ImageError``s."""
    if not data:
        raise EmptyFileError()
    if len(data) > limits.max_bytes:
        raise FileTooLargeError(
            f"The file exceeds the {limits.max_bytes // (1024 * 1024)} MB limit."
        )

    with warnings.catch_warnings():
        # Pillow warns (then errors) on very large images; make the warning fatal too.
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            return _process(data, limits)
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
            raise ImageTooManyPixelsError() from exc


def _process(data: bytes, limits: ImageLimits) -> ProcessedImage:
    # --- header inspection (no pixel decoding yet)
    with _open(data) as header:
        fmt = (header.format or "").upper()
        if fmt not in SUPPORTED_FORMATS:
            raise UnsupportedImageFormatError("Unsupported image format. Use JPEG, PNG or WebP.")
        if getattr(header, "is_animated", False) or getattr(header, "n_frames", 1) > 1:
            raise UnsupportedImageFormatError("Animated images are not supported.")
        width, height = header.size
        if width <= 0 or height <= 0:
            raise ImageUndecodableError()
        if width * height > limits.max_pixels:
            raise ImageTooManyPixelsError(
                f"The image has {width * height:,} pixels; the limit is {limits.max_pixels:,}."
            )

    # --- structural verification (detects many corrupt files cheaply)
    with _open(data) as probe:
        try:
            probe.verify()
        except Exception as exc:
            raise ImageUndecodableError("The image file is corrupted.") from exc

    # --- full decode (detects truncated data); verify() invalidates the object, so reopen
    with _open(data) as source:
        try:
            source.load()
        except (OSError, ValueError, SyntaxError) as exc:
            raise ImageUndecodableError("The image file is truncated or corrupted.") from exc

        metadata_present = _has_metadata(source)
        try:
            orientation = int(source.getexif().get(0x0112, 1))
        except Exception:
            orientation = 1
        oriented = ImageOps.exif_transpose(source)
        assert oriented is not None  # noqa: S101 - exif_transpose without in_place returns image

        rgb = oriented.convert("RGB") if oriented.mode != "RGB" else oriented

    out_w, out_h = rgb.size
    if min(out_w, out_h) < limits.min_side_px:
        raise ImageDimensionsError(
            f"The image is {out_w}x{out_h}px; the shorter side must be at least "
            f"{limits.min_side_px}px."
        )
    if max(out_w, out_h) > limits.max_side_px:
        raise ImageDimensionsError(
            f"The image is {out_w}x{out_h}px; the longer side must be at most "
            f"{limits.max_side_px}px."
        )

    # Copy pixels into a fresh image: no info dict, no EXIF, no ICC, no text chunks.
    clean = Image.new("RGB", rgb.size)
    clean.paste(rgb)

    content_type, ext = SUPPORTED_FORMATS[fmt]
    canonical = _encode(clean, fmt, limits.jpeg_quality)

    thumb = clean.copy()
    thumb.thumbnail(
        (limits.thumbnail_max_side_px, limits.thumbnail_max_side_px), Image.Resampling.LANCZOS
    )
    thumbnail = _encode(thumb, "JPEG", limits.thumbnail_quality)

    return ProcessedImage(
        data=canonical,
        content_type=content_type,
        extension=ext,
        source_format=fmt,
        width=out_w,
        height=out_h,
        sha256=sha256_hex(canonical),
        thumbnail=thumbnail,
        thumbnail_width=thumb.width,
        thumbnail_height=thumb.height,
        orientation_corrected=orientation != 1,
        metadata_removed=metadata_present,
    )


def _encode(img: Image.Image, fmt: str, quality: int) -> bytes:
    buffer = io.BytesIO()
    if fmt == "JPEG":
        img.save(buffer, "JPEG", quality=quality, optimize=True)
    elif fmt == "PNG":
        img.save(buffer, "PNG", optimize=True)
    elif fmt == "WEBP":
        img.save(buffer, "WEBP", quality=quality, method=4)
    else:  # pragma: no cover - guarded by SUPPORTED_FORMATS
        raise UnsupportedImageFormatError()
    return buffer.getvalue()
