#!/usr/bin/env python3
"""Render portrait and landscape launcher previews for the README.

Used when an emulator cannot boot. The drawings follow the same layout rules
as the launcher: clock, date, status chips, pinned tiles, dock.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PINNED = [
    ("Kimi Claw", (232, 161, 90)),
    ("Kimi", (120, 168, 214)),
    ("Chrome", (90, 168, 120)),
    ("Camera", (196, 120, 120)),
    ("Files", (168, 148, 96)),
    ("Settings", (140, 140, 156)),
]
DOCK = [
    ("Tailscale", (96, 140, 196)),
    ("Shizuku", (168, 112, 196)),
]


def font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def render(path: Path, width: int, height: int, landscape: bool, chips: bool = True) -> None:
    image = Image.new("RGB", (width, height), (16, 17, 20))
    draw = ImageDraw.Draw(image)
    title = font(28)
    clock_font = font(96 if landscape else 84)
    date_font = font(28)
    label_font = font(22)
    chip_font = font(18)

    clock_top = 120
    date_top = 230
    grid_top = 300
    if chips:
        chip_rows = [("Tailscale down", (107, 42, 42)), ("Shizuku off", (107, 42, 42)), ("Claw off", (107, 42, 42))]
        chip_w = 200
        total = len(chip_rows) * chip_w + (len(chip_rows) - 1) * 16
        x = (width - total) // 2
        y = 48
        for text, color in chip_rows:
            draw.rounded_rectangle((x, y, x + chip_w, y + 44), 20, fill=color)
            draw.text((x + 18, y + 10), text, fill=(255, 255, 255), font=chip_font)
            x += chip_w + 16
    else:
        clock_top = 56
        date_top = 166
        grid_top = 236

    clock = "9:41"
    date = "Thursday, January 1"
    cw = draw.textlength(clock, font=clock_font)
    dw = draw.textlength(date, font=date_font)
    draw.text(((width - cw) / 2, clock_top), clock, fill=(244, 241, 234), font=clock_font)
    draw.text(((width - dw) / 2, date_top), date, fill=(183, 177, 166), font=date_font)

    cols = 6 if landscape else 4
    tile = 168 if landscape else 156
    gap = 24
    grid_w = cols * tile + (cols - 1) * gap
    left = (width - grid_w) // 2
    top = grid_top
    for index, (name, color) in enumerate(PINNED):
        col = index % cols
        row = index // cols
        x0 = left + col * (tile + gap)
        y0 = top + row * (tile + gap)
        draw.rounded_rectangle((x0, y0, x0 + tile, y0 + tile), 28, fill=(28, 30, 36))
        draw.rounded_rectangle((x0 + 46, y0 + 28, x0 + tile - 46, y0 + tile - 70), 18, fill=color)
        tw = draw.textlength(name, font=label_font)
        draw.text((x0 + (tile - tw) / 2, y0 + tile - 48), name, fill=(244, 241, 234), font=label_font)

    dock_tile = 140
    dock_w = len(DOCK) * dock_tile + (len(DOCK) + 1) * 20
    dock_h = dock_tile + 36
    dock_x = (width - dock_w) // 2
    dock_y = height - dock_h - 110
    draw.rounded_rectangle((dock_x, dock_y, dock_x + dock_w, dock_y + dock_h), 32, fill=(24, 26, 32))
    for index, (name, color) in enumerate(DOCK):
        x0 = dock_x + 20 + index * (dock_tile + 20)
        y0 = dock_y + 18
        draw.rounded_rectangle((x0, y0, x0 + dock_tile, y0 + dock_tile), 28, fill=(28, 30, 36))
        draw.rounded_rectangle((x0 + 38, y0 + 22, x0 + dock_tile - 38, y0 + dock_tile - 52), 16, fill=color)
        tw = draw.textlength(name, font=label_font)
        draw.text((x0 + (dock_tile - tw) / 2, y0 + dock_tile - 36), name, fill=(244, 241, 234), font=label_font)

    apps = "Apps"
    aw = draw.textlength(apps, font=title)
    draw.rounded_rectangle((width / 2 - 70, height - 84, width / 2 + 70, height - 36), 22, fill=(28, 30, 36))
    draw.text(((width - aw) / 2, height - 74), apps, fill=(244, 241, 234), font=title)

    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, "PNG")
    print(f"Wrote {path}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="docs")
    args = parser.parse_args()
    out = Path(args.out_dir)
    render(out / "launcher-home-portrait.png", 1200, 1920, landscape=False)
    render(out / "launcher-home-landscape.png", 1920, 1200, landscape=True)
    render(out / "launcher-status-all.png", 1200, 1920, landscape=False, chips=True)
    render(out / "launcher-status-none.png", 1200, 1920, landscape=False, chips=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
