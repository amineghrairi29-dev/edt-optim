"""The logo check: PNG only, size and pixel limits, re-encoded without metadata."""

import io
import struct
import zlib

import pytest
from PIL import Image, PngImagePlugin

from app.branding.logo import MAX_BYTES, LogoError, check_logo


def _png(size: tuple[int, int] = (64, 32), mode: str = "RGBA", **save: object) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, (0, 105, 180, 255) if mode == "RGBA" else (0, 105, 180)).save(
        out, format="PNG", **save
    )
    return out.getvalue()


def _code(data: bytes) -> str:
    with pytest.raises(LogoError) as error:
        check_logo(data)
    return error.value.code


def test_a_png_is_kept_with_its_size_and_fingerprint() -> None:
    logo = check_logo(_png())
    assert (logo.width, logo.height) == (64, 32)
    with Image.open(io.BytesIO(logo.content)) as image:
        assert image.format == "PNG" and image.mode == "RGBA"
    assert len(logo.sha256) == 64
    assert check_logo(_png()).sha256 == logo.sha256  # the same image, the same fingerprint


def test_an_opaque_png_stays_opaque() -> None:
    with Image.open(io.BytesIO(check_logo(_png(mode="RGB")).content)) as image:
        assert image.mode == "RGB"


def test_metadata_and_trailing_bytes_are_dropped() -> None:
    info = PngImagePlugin.PngInfo()
    info.add_text("Comment", "<script>alert(1)</script>")
    data = _png(pnginfo=info) + b"<script>trailing</script>"
    content = check_logo(data).content
    assert b"script" not in content and b"Comment" not in content


def test_too_large() -> None:
    assert _code(b"\x89PNG\r\n\x1a\n" + b"\0" * MAX_BYTES) == "logo_too_large"


@pytest.mark.parametrize(
    "data",
    [
        b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
        b"GIF89a" + b"\0" * 20,
        b"\xff\xd8\xff\xe0" + b"\0" * 20,  # JPEG
    ],
)
def test_only_png(data: bytes) -> None:
    assert _code(data) == "logo_not_png"


def test_too_many_pixels() -> None:
    assert _code(_png((1025, 10))) == "logo_too_many_pixels"


def test_a_bomb_is_refused_from_its_header() -> None:
    """A tiny file declaring a huge image: refused before decoding anything."""

    def chunk(kind: bytes, body: bytes) -> bytes:
        crc = zlib.crc32(kind + body)
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)

    header = struct.pack(">IIBBBBB", 60000, 60000, 8, 2, 0, 0, 0)
    bomb = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IEND", b"")
    assert _code(bomb) == "logo_too_many_pixels"


def test_a_broken_png_is_unreadable() -> None:
    assert _code(_png()[:60]) == "logo_unreadable"
