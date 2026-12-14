# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Schemat działania Ekranis (SVG) do README i na stronę projektu, po polsku i po angielsku.

Przeglądarka → serwer (panel, konwersje, baza) → ekran (agent, lokalna kopia, mpv) → telewizor. Kolory z panelu,
tło nieprzezroczyste (czytelne także w ciemnym motywie GitHuba), tekst zwykłą czcionką bezszeryfową systemu.

    server/.venv/Scripts/python tools/make_diagram.py

Wynik: docs/zrzuty/schemat.svg i docs/zrzuty/en/schemat.svg.
"""

from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
OUT = {"pl": ROOT / "docs" / "zrzuty" / "schemat.svg", "en": ROOT / "docs" / "zrzuty" / "en" / "schemat.svg"}

INK, TEXT, MUTED = "#14213D", "#1B2433", "#5B6576"
BG, CARD, LINE = "#F4F3EF", "#FFFFFF", "#DAD6CC"
ACCENT, ACCENT_SOFT = "#B5541A", "#FDF1E6"
FONT = "Inter, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"

TEXTS = {
    "pl": {
        "title": "Jak działa Ekranis",
        "browser": ("Przeglądarka", "panel WWW"),
        "server": ("Serwer", "Linux + Docker"),
        "server_parts": [("Panel i API", "Django, harmonogram, monitoring"),
                         ("Konwersje", "PowerPoint, PDF → film lub slajdy"),
                         ("Baza danych", "PostgreSQL")],
        "screen": ("Ekran", "Raspberry Pi z Armbianem"),
        "screen_parts": [("Agent Ekranis", "raport co minutę, polecenia"),
                         ("Lokalna kopia plików", "gra też bez sieci"),
                         ("Odtwarzacz mpv", "obraz na pełnym ekranie")],
        "tv": ("Telewizor", "albo monitor"),
        "link_top": ("HTTPS", "manifest, raporty, polecenia"),
        "link_bottom": ("NFS tylko do odczytu", "pliki (zapasowo HTTPS)"),
    },
    "en": {
        "title": "How Ekranis works",
        "browser": ("Browser", "web panel"),
        "server": ("Server", "Linux + Docker"),
        "server_parts": [("Panel and API", "Django, schedule, monitoring"),
                         ("Conversions", "PowerPoint, PDF → video or slides"),
                         ("Database", "PostgreSQL")],
        "screen": ("Screen", "Raspberry Pi with Armbian"),
        "screen_parts": [("Ekranis agent", "report every minute, commands"),
                         ("Local copy of files", "keeps playing offline"),
                         ("mpv player", "full screen picture")],
        "tv": ("TV", "or monitor"),
        "link_top": ("HTTPS", "manifest, reports, commands"),
        "link_bottom": ("read-only NFS", "files (HTTPS as fallback)"),
    },
}

W, H = 1400, 420


def text(x, y, value, size=15, weight=400, color=TEXT, anchor="middle"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{color}" '
            f'text-anchor="{anchor}">{escape(value)}</text>')


def arrow(x1, y, x2, dashed=False, both=False, color=INK):
    dash = ' stroke-dasharray="7 6"' if dashed else ""
    start = ' marker-start="url(#tail)"' if both else ""
    return (f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="2.5"{dash}{start} '
            f'marker-end="url(#head)"/>')


def small_box(x, title, subtitle, icon):
    y, w, h = 160, 170, 110
    return "\n".join([
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{CARD}" stroke="{LINE}" stroke-width="1.5"/>',
        icon(x + w / 2, y + 30),
        text(x + w / 2, y + 74, title, 17, 700, INK),
        text(x + w / 2, y + 96, subtitle, 13.5, 400, MUTED),
    ])


def browser_icon(cx, cy):
    return (f'<rect x="{cx - 18}" y="{cy - 13}" width="36" height="26" rx="4" fill="none" stroke="{ACCENT}" '
            f'stroke-width="2.2"/><line x1="{cx - 18}" y1="{cy - 5}" x2="{cx + 18}" y2="{cy - 5}" '
            f'stroke="{ACCENT}" stroke-width="2.2"/>')


def tv_icon(cx, cy):
    return (f'<rect x="{cx - 20}" y="{cy - 15}" width="40" height="25" rx="3" fill="none" stroke="{ACCENT}" '
            f'stroke-width="2.2"/><line x1="{cx - 9}" y1="{cy + 16}" x2="{cx + 9}" y2="{cy + 16}" '
            f'stroke="{ACCENT}" stroke-width="2.2" stroke-linecap="round"/>')


def big_box(x, title, subtitle, parts, dark, chain=False):
    y, w, h = 52, 330, 336
    fill, stroke = (INK, INK) if dark else (ACCENT_SOFT, ACCENT)
    title_color, sub_color = ("#FFFFFF", "#C9D3E6") if dark else (INK, MUTED)
    out = [f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="{fill}" stroke="{stroke}" '
           f'stroke-width="1.5"/>',
           text(x + 24, y + 38, title, 21, 700, title_color, "start"),
           text(x + w - 24, y + 38, subtitle, 14, 400, sub_color, "end")]
    for index, (name, detail) in enumerate(parts):
        py = y + 64 + index * 88
        out.append(f'<rect x="{x + 18}" y="{py}" width="{w - 36}" height="64" rx="11" fill="{CARD}" '
                   f'stroke="{LINE if dark else "#F0D2B8"}" stroke-width="1"/>')
        out.append(text(x + 36, py + 27, name, 16, 700, INK, "start"))
        out.append(text(x + 36, py + 48, detail, 13.5, 400, MUTED, "start"))
        if chain and index < len(parts) - 1:
            cx = x + w / 2
            out.append(f'<line x1="{cx}" y1="{py + 66}" x2="{cx}" y2="{py + 84}" stroke="{ACCENT}" '
                       f'stroke-width="2.2" marker-end="url(#head-accent)"/>')
    return "\n".join(out)


def link_label(cx, y, title, detail):
    return "\n".join([text(cx, y - 26, title, 14.5, 700, INK), text(cx, y - 9, detail, 13, 400, MUTED)])


def svg(lang):
    t = TEXTS[lang]
    browser_x, server_x, screen_x, tv_x = 24, 280, 810, 1206
    gap_mid = (server_x + 330 + screen_x) / 2
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
        f'font-family="{FONT}" role="img" aria-label="{escape(t["title"])}">',
        f'<title>{escape(t["title"])}</title>',
        "<defs>",
        f'<marker id="head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{INK}"/></marker>',
        f'<marker id="tail" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{INK}"/></marker>',
        f'<marker id="head-accent" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" '
        f'orient="auto"><path d="M0 0L10 5L0 10z" fill="{ACCENT}"/></marker>',
        "</defs>",
        f'<rect width="{W}" height="{H}" rx="20" fill="{BG}"/>',
        small_box(browser_x, *t["browser"], browser_icon),
        arrow(browser_x + 170 + 6, 215, server_x - 6),
        text((browser_x + 170 + server_x) / 2, 203, "HTTPS", 14.5, 700, INK),
        big_box(server_x, *t["server"], t["server_parts"], dark=True),
        big_box(screen_x, *t["screen"], t["screen_parts"], dark=False, chain=True),
        arrow(server_x + 330 + 6, 176, screen_x - 6, both=True),
        link_label(gap_mid, 176, *t["link_top"]),
        arrow(server_x + 330 + 6, 284, screen_x - 6, dashed=True),
        link_label(gap_mid, 284, *t["link_bottom"]),
        arrow(screen_x + 330 + 6, 215, tv_x - 6),
        text((screen_x + 330 + tv_x) / 2, 203, "HDMI", 14.5, 700, INK),
        small_box(tv_x, *t["tv"], tv_icon),
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def main():
    for lang, path in OUT.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg(lang), encoding="utf-8", newline="\n")
        print(f"{path.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
