# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Logo Ekranis z napisem: znak + „Ekranis” zamienione na krzywe (SVG niezależne od czcionek) i PNG.

Napis: Space Grotesk 600 (ta sama czcionka co nagłówki panelu, plik woff2 z server/panel/static/panel/fonts),
odstęp między literami −0,02 em jak w panelu. Znak: ten sam rysunek co ekranis-mark.svg.

    server/.venv/Scripts/python -m pip install -r tools/requirements-docs.txt     (raz: fonttools, playwright)
    server/.venv/Scripts/python tools/make_brand_logo.py

Wynik w server/panel/static/panel/brand/: ekranis-logo.svg, ekranis-logo-dark.svg (na ciemne tło)
oraz ekranis-logo.png, ekranis-logo-dark.png (przezroczyste tło, szerokość ok. 1200 px).
"""

from pathlib import Path

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
FONT = ROOT / "server" / "panel" / "static" / "panel" / "fonts" / "space-grotesk-latin-wght-normal.woff2"
OUT = ROOT / "server" / "panel" / "static" / "panel" / "brand"
TEXT, WEIGHT, TRACKING = "Ekranis", 600, -0.02
INK, LIGHT, ACCENT = "#14213D", "#FBFAF7", "#E07A2E"

# Znak w siatce 64×64 (jak ekranis-mark.svg); kolory podstawiane niżej.
MARK = ('<rect x="5" y="9" width="54" height="38" rx="7" fill="none" stroke="{ink}" stroke-width="5"/>'
        '<rect x="6" y="16" width="30" height="5" rx="2.5" fill="{ink}"/>'
        '<path d="M7.5 25.5H23.5a2.5 2.5 0 0 1 0 5H7.5Z" fill="{accent}"/>'
        '<rect x="6" y="35" width="30" height="5" rx="2.5" fill="{ink}"/>'
        '<path d="M24 56h16" fill="none" stroke="{ink}" stroke-width="5" stroke-linecap="round"/>')
SCREEN_TOP, SCREEN_BOTTOM = 6.5, 49.5   # zewnętrzna krawędź ramki ekranu w znaku
GAP = 15                                # odstęp znak–napis (jednostki siatki)


def wordmark_path():
    """Ścieżka SVG napisu w jednostkach siatki znaku; zwraca (d, szerokość)."""
    font = instantiateVariableFont(TTFont(FONT), {"wght": WEIGHT})
    upm = font["head"].unitsPerEm
    cap = getattr(font["OS/2"], "sCapHeight", 0) or 0.7 * upm
    # Wielkie litery wysokości ~70% ramki ekranu, napis wyśrodkowany na ekranie znaku.
    cap_units = (SCREEN_BOTTOM - SCREEN_TOP) * 0.70
    scale = cap_units / cap
    size = upm * scale
    baseline = (SCREEN_TOP + SCREEN_BOTTOM) / 2 + cap_units / 2
    glyphs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    x = 64 + GAP
    pen = SVGPathPen(glyphs)
    for ch in TEXT:
        name = cmap[ord(ch)]
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x, baseline)))
        x += hmtx[name][0] * scale + TRACKING * size
    return pen.getCommands(), x - TRACKING * size


def svg(text_d, width, ink, text_color, accent):
    w = round(width + 2, 2)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 64" role="img" aria-label="Ekranis">'
            f'{MARK.format(ink=ink, accent=accent)}<path d="{text_d}" fill="{text_color}"/></svg>\n')


def png_from_svg(svg_path, png_path, width_px=1200):
    from playwright.sync_api import sync_playwright

    content = svg_path.read_text(encoding="utf-8")
    view_w = float(content.split('viewBox="0 0 ')[1].split()[0])
    height_px = round(width_px * 64 / view_w)
    html = (f'<html><body style="margin:0;background:transparent">'
            f'<img src="data:image/svg+xml;utf8,{content.replace(chr(34), "%22").replace("#", "%23")}" '
            f'style="display:block;width:{width_px}px;height:{height_px}px"></body></html>')
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": width_px, "height": height_px})
        page.set_content(html)
        page.screenshot(path=str(png_path), omit_background=True)
        browser.close()


def main():
    d, width = wordmark_path()
    OUT.mkdir(parents=True, exist_ok=True)
    variants = {"ekranis-logo": (INK, INK, ACCENT), "ekranis-logo-dark": (LIGHT, LIGHT, ACCENT)}
    for name, (ink, text_color, accent) in variants.items():
        path = OUT / f"{name}.svg"
        path.write_text(svg(d, width, ink, text_color, accent), encoding="utf-8", newline="\n")
        png_from_svg(path, OUT / f"{name}.png")
        print(f"{name}.svg ({path.stat().st_size // 1024} KB), {name}.png")


if __name__ == "__main__":
    main()
