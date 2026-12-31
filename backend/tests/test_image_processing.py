"""Image validation and sanitisation. All images are generated in memory."""

from __future__ import annotations

import dataclasses
import hashlib
import io

import pytest
from PIL import ExifTags, Image

from app.core.errors import (
    EmptyFileError,
    FileTooLargeError,
    ImageDimensionsError,
    ImageTooManyPixelsError,
    ImageUndecodableError,
    UnsupportedImageFormatError,
)
from app.services.image_processing import ImageLimits, process_image
from tests.conftest import image_bytes


def _jpeg_with_exif(orientation: int = 1, size: tuple[int, int] = (400, 200)) -> bytes:
    """JPEG with camera make, GPS coordinates and an orientation tag."""
    img = Image.new("RGB", size, (200, 200, 200))
    # Red marker in the top-left corner to verify the rotation direction.
    img.paste((255, 0, 0), (0, 0, 40, 40))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "TestCamera"
    exif[ExifTags.Base.Orientation] = orientation
    gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
    gps[ExifTags.GPS.GPSLatitudeRef] = "N"
    gps[ExifTags.GPS.GPSLatitude] = (52.0, 31.0, 12.0)
    buffer = io.BytesIO()
    img.save(buffer, "JPEG", exif=exif, quality=95)
    return buffer.getvalue()


@pytest.mark.parametrize(
    ("fmt", "content_type", "ext"),
    [("JPEG", "image/jpeg", "jpg"), ("PNG", "image/png", "png"), ("WEBP", "image/webp", "webp")],
)
def test_supported_formats(fmt: str, content_type: str, ext: str, limits: ImageLimits) -> None:
    result = process_image(image_bytes(fmt), limits)
    assert result.content_type == content_type
    assert result.extension == ext
    assert (result.width, result.height) == (320, 240)
    assert result.sha256 == hashlib.sha256(result.data).hexdigest()
    with Image.open(io.BytesIO(result.data)) as reopened:
        assert reopened.format == fmt
        assert reopened.mode == "RGB"


def test_format_detected_from_content_not_name(limits: ImageLimits) -> None:
    # The service never sees a filename; PNG bytes stay PNG whatever the client claims.
    assert process_image(image_bytes("PNG"), limits).content_type == "image/png"


@pytest.mark.parametrize(
    "payload",
    [
        b"plain text, definitely not an image",
        b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n",
        b"<svg xmlns='http://www.w3.org/2000/svg'></svg>",
    ],
)
def test_non_images_rejected(payload: bytes, limits: ImageLimits) -> None:
    with pytest.raises(UnsupportedImageFormatError):
        process_image(payload, limits)


@pytest.mark.parametrize("fmt", ["GIF", "BMP", "TIFF"])
def test_other_image_formats_rejected(fmt: str, limits: ImageLimits) -> None:
    with pytest.raises(UnsupportedImageFormatError):
        process_image(image_bytes(fmt), limits)


def test_animated_images_rejected(limits: ImageLimits) -> None:
    frames = [Image.new("RGB", (100, 100), c) for c in ((255, 0, 0), (0, 255, 0))]
    buffer = io.BytesIO()
    frames[0].save(buffer, "PNG", save_all=True, append_images=frames[1:])
    with pytest.raises(UnsupportedImageFormatError):
        process_image(buffer.getvalue(), limits)


def test_empty_file_rejected(limits: ImageLimits) -> None:
    with pytest.raises(EmptyFileError):
        process_image(b"", limits)


def test_oversized_file_rejected(limits: ImageLimits) -> None:
    tight = dataclasses.replace(limits, max_bytes=1024)
    with pytest.raises(FileTooLargeError):
        process_image(image_bytes("PNG", size=(400, 400)) + b"\0" * 2048, tight)


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_truncated_images_rejected(fmt: str, limits: ImageLimits) -> None:
    data = image_bytes(fmt, size=(512, 512), color=(10, 20, 30))
    # Add noise so the encoded body is large enough to truncate meaningfully.
    img = Image.effect_noise((512, 512), 64).convert("RGB")
    buffer = io.BytesIO()
    img.save(buffer, fmt)
    data = buffer.getvalue()
    with pytest.raises(ImageUndecodableError):
        process_image(data[: len(data) // 2], limits)


def test_corrupted_body_rejected(limits: ImageLimits) -> None:
    data = bytearray(image_bytes("PNG", size=(200, 200)))
    data[60:90] = b"\xff" * 30  # corrupt IDAT data (CRC mismatch)
    with pytest.raises(ImageUndecodableError):
        process_image(bytes(data), limits)


def test_too_small_rejected(limits: ImageLimits) -> None:
    with pytest.raises(ImageDimensionsError):
        process_image(image_bytes("PNG", size=(32, 400)), limits)


def test_too_large_dimension_rejected(limits: ImageLimits) -> None:
    tight = dataclasses.replace(limits, max_side_px=300)
    with pytest.raises(ImageDimensionsError):
        process_image(image_bytes("PNG", size=(400, 100)), tight)


def test_decompression_bomb_rejected_before_decoding(limits: ImageLimits) -> None:
    # 6000x6000 single-colour PNG: tiny file, 36 MP when decoded.
    bomb = image_bytes("PNG", size=(6000, 6000), color=(0, 0, 0))
    assert len(bomb) < 200_000
    tight = dataclasses.replace(limits, max_pixels=10_000_000, max_side_px=10_000)
    with pytest.raises(ImageTooManyPixelsError):
        process_image(bomb, tight)


def test_exif_and_gps_removed(limits: ImageLimits) -> None:
    source = _jpeg_with_exif()
    with Image.open(io.BytesIO(source)) as original:  # sanity: the fixture really has GPS
        assert original.getexif().get_ifd(ExifTags.IFD.GPSInfo)
    result = process_image(source, limits)
    assert result.metadata_removed is True
    with Image.open(io.BytesIO(result.data)) as cleaned:
        assert len(cleaned.getexif()) == 0
        assert "exif" not in cleaned.info
        assert "icc_profile" not in cleaned.info
    assert b"Exif" not in result.data
    assert b"TestCamera" not in result.data
    assert b"Exif" not in result.thumbnail


def test_png_text_metadata_removed(limits: ImageLimits) -> None:
    from PIL import PngImagePlugin

    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "home address 1 Example Street")
    data = image_bytes("PNG", pnginfo=info)
    result = process_image(data, limits)
    assert b"Example Street" not in result.data


@pytest.mark.parametrize(("orientation", "expected_size"), [(1, (400, 200)), (6, (200, 400))])
def test_orientation_corrected(
    orientation: int, expected_size: tuple[int, int], limits: ImageLimits
) -> None:
    result = process_image(_jpeg_with_exif(orientation), limits)
    assert (result.width, result.height) == expected_size
    assert result.orientation_corrected is (orientation != 1)
    with Image.open(io.BytesIO(result.data)) as img:
        assert img.size == expected_size
        rgb = img.convert("RGB")
        if orientation == 6:
            # Orientation 6 = rotate 90° clockwise: the top-left marker moves to the top-right.
            r, g, b = rgb.getpixel((expected_size[0] - 5, 5))  # type: ignore[misc]
        else:
            r, g, b = rgb.getpixel((5, 5))  # type: ignore[misc]
        assert r > 200 and g < 60 and b < 60


def test_alpha_and_palette_images_become_rgb(limits: ImageLimits) -> None:
    rgba = image_bytes("PNG", mode="RGBA")
    assert process_image(rgba, limits).content_type == "image/png"
    palette = Image.new("P", (200, 200))
    buffer = io.BytesIO()
    palette.save(buffer, "PNG")
    result = process_image(buffer.getvalue(), limits)
    with Image.open(io.BytesIO(result.data)) as img:
        assert img.mode == "RGB"


def test_thumbnail_generated(limits: ImageLimits) -> None:
    result = process_image(image_bytes("JPEG", size=(1000, 500)), limits)
    assert max(result.thumbnail_width, result.thumbnail_height) == limits.thumbnail_max_side_px
    with Image.open(io.BytesIO(result.thumbnail)) as thumb:
        assert thumb.format == "JPEG"
        assert thumb.size == (result.thumbnail_width, result.thumbnail_height)


def test_processing_is_deterministic(limits: ImageLimits) -> None:
    data = image_bytes("PNG")
    assert process_image(data, limits).sha256 == process_image(data, limits).sha256
