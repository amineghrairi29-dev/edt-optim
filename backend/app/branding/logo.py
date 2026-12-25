"""The logo of an establishment: PNG only, checked then re-encoded by Pillow.

SVG is refused for now (docs/decisions.md): a hand-written SVG cleaner is the riskiest part of
a charter shown on public pages. Re-encoding keeps the pixels and drops everything else
(text chunks, EXIF, colour profiles, trailing bytes).
"""

import hashlib
import io
import struct
from dataclasses import dataclass

from PIL import Image

MAX_BYTES = 256 * 1024
MAX_SIDE = 1024
MEDIA_TYPE = "image/png"
SIGNATURE = b"\x89PNG\r\n\x1a\n"


class LogoError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Logo:
    content: bytes  # the re-encoded PNG
    sha256: str
    width: int
    height: int


def check_logo(data: bytes) -> Logo:
    """The logo to store; LogoError (with an error code) when it is refused."""
    if len(data) > MAX_BYTES:
        raise LogoError("logo_too_large", f"the logo exceeds {MAX_BYTES // 1024} KB")
    if not data.startswith(SIGNATURE):
        raise LogoError("logo_not_png", "the logo must be a PNG image")
    # The size, from the IHDR chunk that must come first: checked before Pillow opens anything.
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise LogoError("logo_unreadable", "the logo cannot be read as a PNG image")
    width, height = struct.unpack(">II", data[16:24])
    if width > MAX_SIDE or height > MAX_SIDE:
        raise LogoError("logo_too_many_pixels", f"the logo exceeds {MAX_SIDE}x{MAX_SIDE} pixels")
    try:
        with Image.open(io.BytesIO(data), formats=["PNG"]) as image:
            if image.size != (width, height):
                raise LogoError("logo_unreadable", "the logo cannot be read as a PNG image")
            image.load()
            alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
            clean = image.convert("RGBA" if alpha else "RGB")
    except LogoError:
        raise
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError) as exc:
        raise LogoError("logo_unreadable", "the logo cannot be read as a PNG image") from exc
    out = io.BytesIO()
    clean.save(out, format="PNG", optimize=True)
    content = out.getvalue()
    return Logo(content, hashlib.sha256(content).hexdigest(), width, height)
