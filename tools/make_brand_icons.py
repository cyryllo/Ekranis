# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Ikony PNG znaku Ekranis (ten sam rysunek co server/panel/static/panel/brand/ekranis-mark.svg).

Rysowane Pillow w 8-krotnym powiększeniu i zmniejszane, więc nie potrzeba programu do SVG.
Uruchomienie (z katalogu repozytorium, w środowisku serwera):
    server/.venv/Scripts/python tools/make_brand_icons.py      (Windows)
    server/.venv/bin/python tools/make_brand_icons.py          (Linux)
"""

from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "server" / "panel" / "static" / "panel" / "brand"
INK, ACCENT, BG = "#14213D", "#E07A2E", "#F4F3EF"
SUPERSAMPLE = 8


def draw_mark(size, *, background=None, inset=0.0):
    """Znak w kwadracie size×size; inset = margines (ułamek boku) dla ikon z tłem."""
    big = size * SUPERSAMPLE
    img = Image.new("RGBA", (big, big), background or (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    offset = big * inset
    u = (big - 2 * offset) / 64  # jednostka siatki 64×64 z pliku SVG

    def box(x1, y1, x2, y2):
        return [offset + x1 * u, offset + y1 * u, offset + x2 * u, offset + y2 * u]

    # ramka ekranu: środek obrysu jak w SVG (x 5..59, y 9..47, rx 7, grubość 5)
    d.rounded_rectangle(box(2.5, 6.5, 61.5, 49.5), radius=9.5 * u, outline=INK, width=round(5 * u))
    # trzy paski tworzące literę E, środkowy w kolorze akcentu
    d.rounded_rectangle(box(6, 16, 36, 21), radius=2.5 * u, fill=INK)
    # środkowy pasek zaczyna się od wewnętrznej krawędzi ramki (inaczej pomarańcz „wcina się” w granat)
    d.rectangle(box(7.5, 25.5, 23.5, 30.5), fill=ACCENT)
    d.ellipse(box(21, 25.5, 26, 30.5), fill=ACCENT)
    d.rounded_rectangle(box(6, 35, 36, 40), radius=2.5 * u, fill=INK)
    # podstawka: linia z zaokrąglonymi końcami
    d.rounded_rectangle(box(21.5, 53.5, 42.5, 58.5), radius=2.5 * u, fill=INK)
    return img.resize((size, size), Image.LANCZOS)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    targets = {
        "favicon-32.png": draw_mark(32),
        "icon-192.png": draw_mark(192),
        "icon-512.png": draw_mark(512),
        # iOS nie lubi przezroczystości: jasne tło i margines
        "apple-touch-icon.png": draw_mark(180, background=BG, inset=0.14),
    }
    for name, img in targets.items():
        img.save(OUT / name, optimize=True)
        print(f"{name}: {img.size[0]}×{img.size[1]}")


if __name__ == "__main__":
    main()
