# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Tłumaczenia bez programów gettext: odczyt i zapis plików .po, kompilacja .mo, wyszukiwanie tekstów.

Teksty źródłowe są po polsku (w kodzie i szablonach), tłumaczenia leżą w server/locale/<język>/LC_MESSAGES/django.po.
Katalog polski zawiera tylko formy mnogie (polski ma trzy, a w kodzie są dwie: pojedyncza i mnoga).

  python -m ekranis.i18n compile <katalog locale> [<katalog wyjściowy>]   # .po → .mo (budowa obrazu)
  python manage.py update_translations [--check]                         # nowe teksty z kodu → .po

Moduł nie importuje Django na poziomie modułu, żeby kompilacja działała bez ustawień (budowa obrazu).
"""

import ast
import re
import struct
import sys
import tokenize
from dataclasses import dataclass, field
from io import StringIO
from pathlib import Path

DOMAIN = "django"

PLURAL_FORMS = {
    "en": "nplurals=2; plural=(n != 1);",
    "pl": "nplurals=3; plural=(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2);",
}
NPLURALS = {"en": 2, "pl": 3}

# Funkcja → pozycje argumentów: (kontekst, tekst, tekst w liczbie mnogiej).
KEYWORDS = {
    "gettext": (None, 0, None), "gettext_lazy": (None, 0, None), "_": (None, 0, None),
    "gettext_noop": (None, 0, None), "ngettext": (None, 0, 1), "ngettext_lazy": (None, 0, 1),
    "pgettext": (0, 1, None), "pgettext_lazy": (0, 1, None),
    "npgettext": (0, 1, 2), "npgettext_lazy": (0, 1, 2),
}
FORMAT_RE = re.compile(r"%(\([A-Za-z_]\w*\))?[-#0 +]*\d*(\.\d+)?[sdif]")


@dataclass
class Entry:
    msgid: str
    msgid_plural: str | None = None
    msgctxt: str | None = None
    msgstr: str = ""
    msgstr_plural: list = field(default_factory=list)
    references: list = field(default_factory=list)
    flags: set = field(default_factory=set)
    comments: list = field(default_factory=list)

    @property
    def key(self):
        return (self.msgctxt, self.msgid, self.msgid_plural)

    @property
    def translated(self):
        if "fuzzy" in self.flags:
            return False
        if self.msgid_plural is not None:
            return bool(self.msgstr_plural) and all(self.msgstr_plural)
        return bool(self.msgstr)


# ---------------------------------------------------------------- .po

def _unescape(text):
    out, i = [], 0
    mapping = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "r": "\r"}
    while i < len(text):
        ch = text[i]
        if ch == "\\" and i + 1 < len(text):
            out.append(mapping.get(text[i + 1], text[i + 1]))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _escape(text):
    return text.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\r", "\\r").replace(
        "\n", "\\n")


def read_po(path):
    """Plik .po → (nagłówek: dict, lista Entry). Wpisy zakomentowane (#~) są pomijane."""
    entries, current, last = [], None, None

    def finish():
        nonlocal current
        if current is not None and current.get("msgid") is not None:
            entries.append(current)
        current = None

    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            finish()
            continue
        if line.startswith("#~"):
            continue
        if current is None:
            current = {"references": [], "flags": set(), "comments": [], "msgstr_plural": {}}
        if line.startswith("#:"):
            current["references"].extend(line[2:].split())
        elif line.startswith("#,"):
            current["flags"].update(f.strip() for f in line[2:].split(",") if f.strip())
        elif line.startswith("#"):
            current["comments"].append(line[1:].strip())
        elif line.startswith('"'):
            value = _unescape(line[1:-1])
            if isinstance(last, tuple):
                current["msgstr_plural"][last[1]] += value
            else:
                current[last] += value
        else:
            keyword, _, rest = line.partition(" ")
            if keyword.startswith("msgstr["):
                index = int(keyword[7:-1])
                current["msgstr_plural"][index] = _unescape(rest.strip()[1:-1])
                last = ("plural", index)
            else:
                if keyword == "msgid" and current.get("msgid") is not None:
                    finish()
                    current = {"references": [], "flags": set(), "comments": [], "msgstr_plural": {}}
                current[keyword] = _unescape(rest.strip()[1:-1])
                last = keyword
    finish()

    header, result = {}, []
    for item in entries:
        plural = item["msgstr_plural"]
        entry = Entry(msgid=item["msgid"], msgid_plural=item.get("msgid_plural"), msgctxt=item.get("msgctxt"),
                      msgstr=item.get("msgstr", ""),
                      msgstr_plural=[plural[i] for i in sorted(plural)] if plural else [],
                      references=item["references"], flags=item["flags"], comments=item["comments"])
        if entry.msgid == "" and entry.msgctxt is None:
            for header_line in entry.msgstr.splitlines():
                name, _, value = header_line.partition(":")
                if name:
                    header[name.strip()] = value.strip()
            continue
        result.append(entry)
    return header, result


def _po_string(keyword, text):
    if "\n" in text[:-1]:
        lines = text.splitlines(keepends=True)
        return f'{keyword} ""\n' + "".join(f'"{_escape(line)}"\n' for line in lines)
    return f'{keyword} "{_escape(text)}"\n'


def write_po(path, language, entries, title="Tłumaczenia"):
    header = (f"Project-Id-Version: Ekranis\nLanguage: {language}\nMIME-Version: 1.0\n"
              f"Content-Type: text/plain; charset=UTF-8\nContent-Transfer-Encoding: 8bit\n"
              f"Plural-Forms: {PLURAL_FORMS[language]}\n")
    out = [f"# {title}\n# SPDX-FileCopyrightText: 2026 Cyryl Sochacki\n# SPDX-License-Identifier: AGPL-3.0-only\n",
           'msgid ""\n', _po_string("msgstr", header), "\n"]
    for entry in entries:
        for comment in entry.comments:
            out.append(f"# {comment}\n")
        if entry.references:
            out.append("#: " + " ".join(entry.references) + "\n")
        if entry.flags:
            out.append("#, " + ", ".join(sorted(entry.flags)) + "\n")
        if entry.msgctxt is not None:
            out.append(_po_string("msgctxt", entry.msgctxt))
        out.append(_po_string("msgid", entry.msgid))
        if entry.msgid_plural is not None:
            out.append(_po_string("msgid_plural", entry.msgid_plural))
            forms = list(entry.msgstr_plural) + [""] * (NPLURALS[language] - len(entry.msgstr_plural))
            for i, form in enumerate(forms[:NPLURALS[language]]):
                out.append(_po_string(f"msgstr[{i}]", form))
        else:
            out.append(_po_string("msgstr", entry.msgstr))
        out.append("\n")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(out).rstrip("\n") + "\n")


# ---------------------------------------------------------------- .mo

def compile_mo(header, entries):
    """Katalog → zawartość pliku .mo (format GNU, bez tablicy skrótów). Pomija nieprzetłumaczone i „fuzzy”."""
    pairs = {}
    header_text = "".join(f"{k}: {v}\n" for k, v in header.items())
    pairs[b""] = header_text.encode("utf-8")
    for entry in entries:
        if not entry.translated:
            continue
        key = entry.msgid if entry.msgctxt is None else f"{entry.msgctxt}\x04{entry.msgid}"
        if entry.msgid_plural is not None:
            key += "\x00" + entry.msgid_plural
            value = "\x00".join(entry.msgstr_plural)
        else:
            value = entry.msgstr
        pairs[key.encode("utf-8")] = value.encode("utf-8")
    keys = sorted(pairs)
    count = len(keys)
    originals_offset = 7 * 4
    translations_offset = originals_offset + count * 8
    data_offset = translations_offset + count * 8
    originals, translations, blob = [], [], b""
    for key in keys:
        originals.append((len(key), data_offset + len(blob)))
        blob += key + b"\x00"
    for key in keys:
        value = pairs[key]
        translations.append((len(value), data_offset + len(blob)))
        blob += value + b"\x00"
    out = struct.pack("<7I", 0x950412DE, 0, count, originals_offset, translations_offset, 0, data_offset)
    out += b"".join(struct.pack("<2I", *item) for item in originals)
    out += b"".join(struct.pack("<2I", *item) for item in translations)
    return out + blob


def compile_dir(locale_dir, out_dir=None):
    """Kompiluje wszystkie <język>/LC_MESSAGES/*.po z locale_dir do out_dir (domyślnie obok plików .po)."""
    locale_dir = Path(locale_dir)
    out_dir = Path(out_dir) if out_dir else locale_dir
    compiled = []
    for po in sorted(locale_dir.glob("*/LC_MESSAGES/*.po")):
        header, entries = read_po(po)
        target = out_dir / po.relative_to(locale_dir).with_suffix(".mo")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(compile_mo(header, entries))
        compiled.append(target)
    return compiled


# ---------------------------------------------------------------- wyszukiwanie tekstów

def _flags_for(*texts):
    return {"python-format"} if any(t and FORMAT_RE.search(t) for t in texts) else set()


def _make(spec, values, reference):
    ctx_i, msg_i, plural_i = spec
    try:
        msgid = values[msg_i]
        msgctxt = values[ctx_i] if ctx_i is not None else None
        plural = values[plural_i] if plural_i is not None else None
    except IndexError:
        return None
    if not isinstance(msgid, str) or not msgid or (plural_i is not None and not isinstance(plural, str)) or (
            ctx_i is not None and not isinstance(msgctxt, str)):
        return None
    return Entry(msgid=msgid, msgid_plural=plural, msgctxt=msgctxt, references=[reference],
                 flags=_flags_for(msgid, plural))


def extract_python(path, rel):
    tree = ast.parse(Path(path).read_text(encoding="utf-8"), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.id if isinstance(node.func, ast.Name) else (
            node.func.attr if isinstance(node.func, ast.Attribute) else None)
        if name not in KEYWORDS:
            continue
        values = [a.value if isinstance(a, ast.Constant) else None for a in node.args]
        entry = _make(KEYWORDS[name], values, f"{rel}:{node.lineno}")
        if entry:
            found.append(entry)
    return found


def extract_template(path, rel):
    """Szablon Django → teksty z {% translate %} i {% blocktranslate %} (przez templatize z Django)."""
    from django.utils.translation.template import templatize

    code = templatize(Path(path).read_text(encoding="utf-8"), origin=str(path))
    tokens = [t for t in tokenize.generate_tokens(StringIO(code).readline)
              if t.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT)]
    found = []
    for i, token in enumerate(tokens):
        if token.type != tokenize.NAME or token.string not in KEYWORDS:
            continue
        if i + 1 >= len(tokens) or tokens[i + 1].string != "(":
            continue
        values, j = [], i + 2
        while j < len(tokens) and tokens[j].string != ")":
            if tokens[j].type == tokenize.STRING:
                values.append(ast.literal_eval(tokens[j].string))
            elif tokens[j].string != ",":
                values.append(None)
            j += 1
        entry = _make(KEYWORDS[token.string], values, f"{rel}:{token.start[0]}")
        if entry:
            found.append(entry)
    return found


def merge_found(found):
    """Łączy powtórzenia tego samego tekstu (zbiera odwołania) i zachowuje kolejność pierwszego wystąpienia."""
    merged = {}
    for entry in found:
        if entry.key in merged:
            target = merged[entry.key]
            target.references.extend(r for r in entry.references if r not in target.references)
            target.flags |= entry.flags
        else:
            merged[entry.key] = entry
    return list(merged.values())


def update_catalog(language, found, existing):
    """Nowa lista wpisów dla języka: teksty z kodu + istniejące tłumaczenia. Zwraca (wpisy, usunięte klucze)."""
    old = {e.key: e for e in existing}
    result = []
    for entry in found:
        if language == "pl" and entry.msgid_plural is None:
            continue  # po polsku tekst źródłowy jest od razu tłumaczeniem; potrzebne tylko formy mnogie
        new = Entry(msgid=entry.msgid, msgid_plural=entry.msgid_plural, msgctxt=entry.msgctxt,
                    references=list(entry.references), flags=set(entry.flags))
        previous = old.get(entry.key)
        if previous:
            new.msgstr, new.msgstr_plural = previous.msgstr, list(previous.msgstr_plural)
            new.comments = list(previous.comments)
            if "fuzzy" in previous.flags:
                new.flags.add("fuzzy")
        elif language == "pl" and entry.msgid_plural is not None:
            new.msgstr_plural = [entry.msgid, entry.msgid_plural, ""]
        result.append(new)
    removed = [key for key in old if key not in {e.key for e in result}]
    return result, removed


def main(argv):
    if len(argv) >= 2 and argv[0] == "compile":
        for path in compile_dir(argv[1], argv[2] if len(argv) > 2 else None):
            print(path)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
