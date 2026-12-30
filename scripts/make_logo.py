# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Render assets/logo.png from the same eye and cursor motif as logo.svg.
# Connections: README header image. Run once, output committed.

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 512
NAVY = (24, 38, 56)
TEAL = (127, 209, 192)
WHITE = (242, 245, 248)
AMBER = (255, 180, 84)


def main() -> None:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([16, 16, SIZE - 16, SIZE - 16], radius=104, fill=NAVY)
    # Eye outline, two arcs meeting at the corners
    draw.arc([56, 106, SIZE - 56, SIZE - 106], start=180, end=360, fill=TEAL, width=26)
    draw.arc([56, 106, SIZE - 56, SIZE - 106], start=0, end=180, fill=TEAL, width=26)
    draw.ellipse([188, 188, SIZE - 188, SIZE - 188], outline=WHITE, width=22)
    draw.ellipse([230, 230, SIZE - 230, SIZE - 230], fill=WHITE)
    # Cursor arrow, bottom right
    cursor = [(310, 292), (380, 410), (338, 418), (360, 466), (326, 480),
              (304, 432), (270, 462)]
    draw.polygon(cursor, fill=AMBER, outline=NAVY, width=10)
    out = Path(__file__).resolve().parent.parent / "assets" / "logo.png"
    image.save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
