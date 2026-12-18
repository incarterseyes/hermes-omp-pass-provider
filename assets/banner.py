# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow==13.0.0"]
# ///
"""Draw the README banner and GitHub social preview entirely from geometry, seeded noise and type.

From the project root:
    npm pack geist@1.10.0 --ignore-scripts --pack-destination /tmp
    uv run assets/banner.py /tmp/geist-1.10.0.tgz

The Geist fonts are read from the archive in memory. No artwork is imported.
"""

import io
import math
import random
import sys
import tarfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 2400
BLACK = "#09090b"
INK = "#f6f4f1"
AMBER = (255, 180, 110)
PINK = (255, 123, 239)


def mix(a, b, t):
    t = max(0, min(1, t))
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def eclipse(image, offset):
    """A stippled horizon lit by a narrow hot rim, with dust on the dark side."""
    rng = random.Random(486)
    draw = ImageDraw.Draw(image)
    cell = 4
    # Increase the radius for the taller GitHub card to keep the left edge clear.
    radius = 2630 + 5 * offset
    for x in range(0, image.width, cell):
        for y in range(0, image.height, cell):
            d = math.hypot(x - 610 + 2.5 * offset, y + 1760 + 3 * offset) - radius
            if d < 0:
                density = 0.42 * math.exp(d / 54) + 0.042 * math.exp(d / 183) + 0.002
                # Keep the headline and the center of the winged mark quiet.
                fade = min(1, max(0, (x - 1290 + max(0, y - 650 - offset) * 2) / 260))
                density *= 1 - 0.95 * math.exp(
                    -(((x - 1736) / 407) ** 4) - ((y - 290 - offset) / 164) ** 4
                )
                if rng.random() > density * fade:
                    continue
                color = mix((85, 78, 100), (255, 254, 248), rng.random())
            else:
                # Separate probabilities keep bright flecks visible deep into the shadow.
                noise = rng.random()
                if d < 11 or noise < 0.98 * math.exp(-d / 31):
                    color = mix(PINK, (255, 178, 249), 0.6 * rng.random())
                elif noise < math.exp(-d / 144):
                    color = mix((233, 113, 68), AMBER, rng.random())
                elif noise < math.exp(-d / 276):
                    color = mix((53, 19, 16), (134, 51, 18), rng.random())
                else:
                    color = mix((66, 23, 6), (9, 9, 11), d / 410)
            draw.rectangle((x, y, x + cell - 1, y + cell - 1), fill=color)


def winged_pi(image, offset):
    """Draw mirrored stepped feathers, and a pi on a square lattice."""
    draw = ImageDraw.Draw(image)
    step = 14
    cx, top = 1736, 174 + offset
    wing = [
        "####",
        "#########",
        "  ###########",
        "    ##########",
        "  ###   #######",
        "   ############",
        "     ##########",
        "       ##   ###",
        "      #########",
        "        #######",
        "          #####",
        "            ###",
    ]
    for y, row in enumerate(wing):
        for x, mark in enumerate(row):
            if mark == "#":
                upper = top + y * step
                tone = mix((255, 250, 241), (255, 174, 117), y / 11)
                if (x + y) % 2 and x > 9 and y > 4:
                    tone = mix(AMBER, PINK, (y - 4) / 8)
                for column in (x - 26, 25 - x):
                    left = cx + column * step
                    draw.rectangle((left, upper, left + step - 1, upper + step - 1), fill=tone)
    for row in range(13):
        for col in range(-8, 8):
            if row < 3 or (-6 <= col < -3 and row < 10) or 2 <= col < 5:
                x = cx + col * step
                y = top + (3 + row) * step
                color = mix((255, 106, 210), (125, 156, 255), (col + row + 7) / 20)
                draw.rectangle((x, y, x + step - 1, y + step - 1), fill=color)


def text_mask(text, font, tracking):
    # Use a high-resolution mask to keep the type smooth against the pixel field.
    mask = Image.new("L", (WIDTH * 2, 600))
    draw = ImageDraw.Draw(mask)
    x = 10
    for i, letter in enumerate(text):
        draw.text((round(x), 425), letter, font=font, anchor="ls", fill=255)
        x += font.getlength(text[i : i + 2]) - font.getlength(text[i + 1 : i + 2]) + tracking
    cropped = mask.crop(mask.getbbox())
    return cropped.resize((cropped.width // 2, cropped.height // 2), Image.Resampling.LANCZOS)


def lettering(image, archive, offset):
    def font(path, size):
        data = archive.extractfile("package/dist/fonts/" + path).read()
        return ImageFont.truetype(io.BytesIO(data), size, layout_engine=ImageFont.Layout.BASIC)

    sans = font("geist-sans/Geist-Medium.ttf", 444)
    mono = font("geist-mono/GeistMono-Medium.ttf", 62)
    label = text_mask("MODEL PROVIDER", mono, 9)
    name = text_mask("omp pass", sans, -20)
    line = text_mask("for Hermes.", sans, -20)
    colors = Image.new("RGB", line.size)
    brush = ImageDraw.Draw(colors)
    for x in range(line.width):
        brush.line((x, 0, x, line.height), fill=mix(AMBER, PINK, x / (line.width - 1)))
    image.paste(AMBER, (144, 151 + offset), label)
    image.paste(INK, (138, 258 + offset), name)
    image.paste(colors, (138, 450 + offset), line)


def render(archive, height):
    canvas = Image.new("RGB", (WIDTH, height), BLACK)
    offset = (height - 800) // 2
    eclipse(canvas, offset)
    winged_pi(canvas, offset)
    lettering(canvas, archive, offset)
    return canvas


if __name__ == "__main__":
    folder = Path(__file__).parent
    with tarfile.open(sys.argv[1], "r:gz") as fonts:
        render(fonts, 800).save(folder / "banner.png", optimize=True)
        card = render(fonts, 1200).resize((1280, 640), Image.Resampling.LANCZOS)
        card.save(folder / "social-preview.png", optimize=True)
