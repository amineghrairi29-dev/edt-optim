"""Assemble the README's generation GIF from the frames of docs.shots.ts.

The frames are full-page screenshots (1440 x 900) taken every ~75 ms, with their times in
times.json. The GIF keeps the main area (no sidebar, no header), at 720 px, one frame at
most every 150 ms, identical frames merged, 128 colours, the last frame held 2.5 s.
Usage: python gif.py <frames folder> <out.gif>
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageChops

BOX = (225, 60, 1440, 900)
WIDTH = 720
STEP_MS = 150
COLOURS = 128
HOLD_MS = 2500


def assemble(frames: Path, out: Path) -> None:
    times: list[int] = json.loads((frames / "times.json").read_text("utf-8"))
    files = sorted(frames.glob("f*.png"))
    kept: list[Image.Image] = []
    durations: list[int] = []
    for i, path in enumerate(files):
        with Image.open(path) as shot:
            area = shot.convert("RGB").crop(BOX)
        image = area.resize((WIDTH, round(area.height * WIDTH / area.width)), Image.LANCZOS)
        until = times[i + 1] if i + 1 < len(times) else times[i]
        if kept and (
            durations[-1] < STEP_MS or not ImageChops.difference(image, kept[-1]).getbbox()
        ):
            durations[-1] += until - times[i]
            continue
        kept.append(image)
        durations.append(until - times[i])
    durations[-1] = max(durations[-1], HOLD_MS)
    flat = [
        image.quantize(colors=COLOURS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
        for image in kept
    ]
    flat[0].save(
        out,
        save_all=True,
        append_images=flat[1:],
        duration=[max(20, d) for d in durations],
        loop=0,
        optimize=True,
        disposal=1,
    )
    print(
        f"{out.name}: {len(kept)} frames, {sum(durations) / 1000:.1f} s, "
        f"{out.stat().st_size // 1024} KiB"
    )


if __name__ == "__main__":
    assemble(Path(sys.argv[1]), Path(sys.argv[2]))
