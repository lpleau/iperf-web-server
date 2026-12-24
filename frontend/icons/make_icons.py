"""Generate the PWA icons: dark rounded square with throughput bars.

Run from the repo root:  python frontend/icons/make_icons.py
"""
import os

from PIL import Image, ImageDraw

BG = "#0f1115"
ACCENT = "#00d084"
SIZES = {"icon-192.png": 192, "icon-512.png": 512}
HERE = os.path.dirname(os.path.abspath(__file__))


def rounded_mask(size, radius):
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    return mask


def make_icon(size):
    image = Image.new("RGBA", (size, size), BG)
    mask = rounded_mask(size, round(size * 0.18))
    base = Image.new("RGBA", (size, size), BG)
    base.putalpha(mask)
    image = base

    draw = ImageDraw.Draw(image)
    bar_width = round(size * 0.16)
    gap = round(size * 0.09)
    total = 3 * bar_width + 2 * gap
    left = (size - total) // 2
    heights = [0.30, 0.48, 0.66]
    bottom = round(size * 0.78)
    for index, fraction in enumerate(heights):
        height = round(size * fraction)
        x = left + index * (bar_width + gap)
        draw.rounded_rectangle(
            (x, bottom - height, x + bar_width, bottom),
            radius=round(bar_width * 0.25),
            fill=ACCENT,
        )
    return image


def main():
    for name, size in SIZES.items():
        path = os.path.join(HERE, name)
        make_icon(size).save(path, format="PNG")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()