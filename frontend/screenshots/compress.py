"""Compress the documentation screenshots in place: 256-colour palette, no dithering.

The interface is made of flat colours: a palette keeps it sharp at a fraction of the size.
Usage: python compress.py <folder>
"""

import sys
from pathlib import Path

from PIL import Image


def compress(path: Path) -> tuple[int, int]:
    before = path.stat().st_size
    with Image.open(path) as image:
        flat = image.convert("RGB").quantize(
            colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE
        )
    flat.save(path, optimize=True)
    return before, path.stat().st_size


def main(folder: str) -> None:
    for path in sorted(Path(folder).glob("*.png")):
        before, after = compress(path)
        print(f"{path.name}: {before // 1024} KiB -> {after // 1024} KiB")


if __name__ == "__main__":
    main(sys.argv[1])
