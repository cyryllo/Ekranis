# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Mały konwerter Markdown → HTML dla pomocy w panelu (bez dodatkowych bibliotek).

Obsługuje: nagłówki #–####, akapity, listy punktowane i numerowane (z podpunktami), tabele, bloki kodu ```,
cytaty >, **pogrubienie**, *kursywę*, `kod`, [linki](adres) oraz:
  - obrazy w osobnej linii: ![Podpis](../static/panel/help/plik.png) → <figure> z podpisem,
  - kroki: „### Krok 3. Zapisz” (po angielsku „### Step 3. Save”) → nagłówek z numerem w kółku,
  - ramki: cytat zaczynający się od **Wskazówka:** albo **Uwaga:** (**Tip:**, **Note:**) → wyróżniony blok,
  - linki do innych tematów: [Harmonogram](harmonogram.md#priorytety) → adres z funkcji link_url.
Cały tekst jest escapowany; HTML z pliku nie przechodzi. Wszystkie klasy CSS mają przedrostek help-
(panel ma już np. .shot i .step o innym wyglądzie).
"""

import html
import re
import unicodedata

HEADING = re.compile(r"^(#{1,4})\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^(\s*)([-*]|\d+\.)\s+(.*)$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?\s*$")
IMAGE_LINE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)$")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
BOLD = re.compile(r"\*\*(.+?)\*\*")
ITALIC = re.compile(r"(?<![*\w])\*(?![\s*])(.+?)(?<![\s*])\*(?![*\w])")
STEP = re.compile(r"^(?:Krok|Step) (\d+)\.\s*(.*)$")
CALLOUT = re.compile(r"^\*\*(Wskazówka|Uwaga|Ważne|Tip|Note|Important):\*\*\s*(.*)$")
CALLOUT_CLASS = {"Wskazówka": "help-tip", "Uwaga": "help-warn", "Ważne": "help-warn",
                 "Tip": "help-tip", "Note": "help-warn", "Important": "help-warn"}


def slugify(text):
    text = text.replace("ł", "l").replace("Ł", "L")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "sekcja"


def _safe_url(url):
    url = html.unescape(url)
    if url.startswith(("http://", "https://", "/", "#", "mailto:")) or "://" not in url and ":" not in url:
        return html.escape(url)
    return "#"


def plain(text):
    """Tekst bez znaczników Markdown (do wyszukiwarki i fragmentów wyników)."""
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
    text = LINK.sub(r"\1", text)
    return re.sub(r"[*`#>|]", "", text)


class Renderer:
    def __init__(self, link_url=None, image_url=None):
        self.link_url = link_url or (lambda url: url)
        self.image_url = image_url or (lambda url: url)

    def _link(self, m):
        label, url = m.group(1), html.unescape(m.group(2))
        external = url.startswith(("http://", "https://"))
        href = _safe_url(url if external or url.startswith(("/", "#", "mailto:")) else self.link_url(url))
        attrs = ' target="_blank" rel="noopener"' if external else ""
        return f'<a href="{href}"{attrs}>{label}</a>'

    def inline(self, text):
        out = []
        for part in re.split(r"(`[^`]+`)", text):
            if len(part) > 1 and part.startswith("`") and part.endswith("`"):
                out.append(f"<code>{html.escape(part[1:-1])}</code>")
                continue
            s = html.escape(part, quote=False)
            s = LINK.sub(self._link, s)
            s = BOLD.sub(r"<strong>\1</strong>", s)
            s = ITALIC.sub(r"<em>\1</em>", s)
            out.append(s)
        return "".join(out)

    @staticmethod
    def _cells(row):
        return [c.strip() for c in row.strip().strip("|").split("|")]

    def _list(self, lines, i):
        first = LIST_ITEM.match(lines[i])
        base, ordered = len(first.group(1)), first.group(2)[0].isdigit()
        items = []  # (linie tekstu, podlisty)
        while i < len(lines):
            m = LIST_ITEM.match(lines[i])
            if not m:
                # wiersz kontynuacji: wcięty tekst należący do ostatniego punktu
                if items and lines[i].strip() and lines[i].startswith(" " * (base + 2)):
                    items[-1][0].append(lines[i].strip())
                    i += 1
                    continue
                break
            indent = len(m.group(1))
            if indent < base:
                break
            if indent > base and items:
                sub, i = self._list(lines, i)
                items[-1][1].append(sub)
                continue
            if m.group(2)[0].isdigit() != ordered:
                break
            items.append(([m.group(3)], []))
            i += 1
        tag = "ol" if ordered else "ul"
        body = "".join(f"<li>{self.inline(' '.join(text))}{''.join(subs)}</li>" for text, subs in items)
        return f"<{tag}>{body}</{tag}>", i

    def render(self, markdown):
        """Zwraca (tytuł z nagłówka #, HTML treści, spis treści [(id, tytuł)])."""
        lines = markdown.replace("\r\n", "\n").split("\n")
        out, toc, paragraph = [], [], []
        title = ""
        used_ids = set()

        def flush():
            if paragraph:
                out.append(f"<p>{self.inline(' '.join(paragraph))}</p>")
                paragraph.clear()

        i = 0
        while i < len(lines):
            line, stripped = lines[i], lines[i].strip()
            if not stripped:
                flush()
                i += 1
                continue
            heading = HEADING.match(line)
            if heading:
                flush()
                level, text = len(heading.group(1)), heading.group(2)
                if level == 1 and not title:
                    title = text
                    i += 1
                    continue
                anchor = slugify(text)
                while anchor in used_ids:
                    anchor += "-2"
                used_ids.add(anchor)
                step = STEP.match(text) if level == 3 else None
                if level == 2:
                    toc.append((anchor, text))
                if step:
                    out.append(f'<h3 id="{anchor}" class="help-step"><span class="help-step-n">{step.group(1)}</span>'
                               f'{self.inline(step.group(2))}</h3>')
                else:
                    out.append(f'<h{level} id="{anchor}">{self.inline(text)}</h{level}>')
                i += 1
                continue
            image = IMAGE_LINE.match(stripped)
            if image:
                flush()
                alt, src = html.escape(image.group(1)), _safe_url(self.image_url(image.group(2)))
                caption = f"<figcaption>{alt}</figcaption>" if alt else ""
                out.append(f'<figure class="help-shot"><img src="{src}" alt="{alt}" loading="lazy">{caption}</figure>')
                i += 1
                continue
            if stripped.startswith("```"):
                flush()
                code, i = [], i + 1
                while i < len(lines) and not lines[i].strip().startswith("```"):
                    code.append(lines[i])
                    i += 1
                out.append(f"<pre><code>{html.escape(chr(10).join(code))}</code></pre>")
                i += 1
                continue
            if stripped.startswith("|") and i + 1 < len(lines) and TABLE_RULE.match(lines[i + 1]):
                flush()
                head, rows, i = self._cells(line), [], i + 2
                while i < len(lines) and lines[i].strip().startswith("|"):
                    rows.append(self._cells(lines[i]))
                    i += 1
                thead = "".join(f"<th>{self.inline(c)}</th>" for c in head)
                tbody = "".join("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>" for r in rows)
                out.append(f'<div class="help-table"><table><thead><tr>{thead}</tr></thead>'
                           f'<tbody>{tbody}</tbody></table></div>')
                continue
            if LIST_ITEM.match(line):
                flush()
                block, i = self._list(lines, i)
                out.append(block)
                continue
            if stripped.startswith(">"):
                flush()
                quote = []
                while i < len(lines) and lines[i].strip().startswith(">"):
                    quote.append(lines[i].strip()[1:].strip())
                    i += 1
                text = " ".join(quote)
                callout = CALLOUT.match(text)
                if callout:
                    kind = callout.group(1)
                    out.append(f'<div class="help-callout {CALLOUT_CLASS[kind]}"><b>{kind}</b>'
                               f'<p>{self.inline(callout.group(2))}</p></div>')
                else:
                    out.append(f"<blockquote><p>{self.inline(text)}</p></blockquote>")
                continue
            paragraph.append(stripped)
            i += 1
        flush()
        return title, "\n".join(out), toc


def headings(markdown):
    """Nagłówki pod tytułem jako [(kotwica, tekst)], w kolejności i z tymi samymi kotwicami, które nadaje render."""
    found, used, title, fenced = [], set(), False, False
    for line in markdown.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            fenced = not fenced
            continue
        heading = None if fenced else HEADING.match(line)
        if not heading:
            continue
        if len(heading.group(1)) == 1 and not title:
            title = True
            continue
        anchor = slugify(heading.group(2))
        while anchor in used:
            anchor += "-2"
        used.add(anchor)
        found.append((anchor, plain(heading.group(2))))
    return found


def render(markdown, link_url=None, image_url=None):
    return Renderer(link_url, image_url).render(markdown)


def inline(text):
    return Renderer().inline(text)
