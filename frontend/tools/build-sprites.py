"""Rebuild the CSS mascot sprite sheets from the numbered PNG frames.

Usage:
    python tools/build-sprites.py

Requires Pillow (the project itself does not depend on Python).
Frames must keep their current names and live in assets/mascot/.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MASCOT = ROOT / "assets" / "mascot"


def build(name: str, frame_count: int) -> None:
    frames = [
        Image.open(MASCOT / f"{name}{index}.png").convert("RGBA")
        for index in range(1, frame_count + 1)
    ]
    cell_width = max(frame.width for frame in frames)
    cell_height = max(frame.height for frame in frames)
    sheet = Image.new("RGBA", (cell_width * len(frames), cell_height), (0, 0, 0, 0))

    for index, frame in enumerate(frames):
        x = index * cell_width + (cell_width - frame.width) // 2
        y = cell_height - frame.height
        sheet.alpha_composite(frame, (x, y))

    path = MASCOT / f"{name}-sprite.png"
    sheet.save(path, optimize=True)
    print(f"{path.name}", sheet.size)


if __name__ == "__main__":
    build("hello", 3)
    build("waiting", 2)
    build("listening", 2)
    build("sad", 2)
    build("ura", 2)
    build("warning", 2)
