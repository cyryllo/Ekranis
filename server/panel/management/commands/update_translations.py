# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ekranis import i18n

APPS = ["ekranis", "devices", "library", "playlists", "api", "notifications", "panel"]


def source_files(base):
    """Pliki z tekstami do tłumaczenia: kod aplikacji (bez migracji i testów) i szablony."""
    for app in APPS:
        root = base / app
        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(base).as_posix()
            name = path.name
            if "/migrations/" in rel or name == "tests.py" or name.startswith("test_"):
                continue
            yield "py", path, rel
        for path in sorted((root / "templates").rglob("*")) if (root / "templates").is_dir() else []:
            if path.suffix in (".html", ".txt"):
                yield "template", path, path.relative_to(base).as_posix()


def collect(base):
    found = []
    for kind, path, rel in source_files(base):
        found.extend(i18n.extract_python(path, rel) if kind == "py" else i18n.extract_template(path, rel))
    return i18n.merge_found(found)


def plan(base, locale_dir):
    """Stan katalogów: {język: (nowe wpisy, usunięte klucze, nieprzetłumaczone, czy plik się zmieni)}."""
    found = collect(base)
    result = {}
    for language, _name in settings.LANGUAGES:
        po = locale_dir / language / "LC_MESSAGES" / f"{i18n.DOMAIN}.po"
        existing = i18n.read_po(po)[1] if po.exists() else []
        entries, removed = i18n.update_catalog(language, found, existing)
        untranslated = [e for e in entries if not e.translated]
        # Odwołania do wierszy (#:) nie liczą się jako zmiana: przesunięcie kodu nie psuje sprawdzenia.
        changed = ({e.key: (e.msgstr, tuple(e.msgstr_plural)) for e in entries}
                   != {e.key: (e.msgstr, tuple(e.msgstr_plural)) for e in existing})
        result[language] = (po, entries, removed, untranslated, changed)
    return found, result


class Command(BaseCommand):
    help = "Zbiera teksty do tłumaczenia z kodu i szablonów, uzupełnia pliki .po i kompiluje .mo."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true",
                            help="Niczego nie zapisuje; błąd, jeśli są nowe, usunięte albo nieprzetłumaczone teksty.")
        parser.add_argument("--import", dest="imports", action="append", default=[], metavar="PLIK.json",
                            help="Dopisuje tłumaczenia z pliku JSON: lista obiektów {msgid, [msgctxt], [msgid_plural], "
                                 "msgstr albo msgstr_plural (angielski), [pl: trzy polskie formy mnogie]}.")

    def handle(self, *args, check=False, imports=(), **options):
        base = settings.BASE_DIR
        locale_dir = base / "locale"
        found, result = plan(base, locale_dir)
        for path in imports:
            self.apply_import(path, result)
        self.stdout.write(f"Tekstów w kodzie: {len(found)}")
        problems = 0
        for language, (po, entries, removed, untranslated, changed) in result.items():
            self.stdout.write(f"{language}: wpisów {len(entries)}, bez tłumaczenia {len(untranslated)}, "
                              f"usuniętych {len(removed)}")
            if check:
                problems += len(untranslated) + len(removed) + (1 if changed else 0)
                continue
            i18n.write_po(po, language, entries)
        if check:
            if problems:
                raise CommandError("Pliki tłumaczeń nie są aktualne: uruchom manage.py update_translations "
                                   "i uzupełnij puste tłumaczenia.")
            return
        for path in i18n.compile_dir(locale_dir):
            self.stdout.write(f"Skompilowano {path.relative_to(base)}")

    def apply_import(self, path, result):
        with open(path, encoding="utf-8") as handle:
            items = json.load(handle)
        catalogs = {language: {e.key: e for e in data[1]} for language, data in result.items()}
        applied, unknown = 0, []
        for item in items:
            key = (item.get("msgctxt"), item["msgid"], item.get("msgid_plural"))
            entry = catalogs.get("en", {}).get(key)
            if entry is None:
                unknown.append(item["msgid"])
                continue
            if key[2] is None:
                entry.msgstr = item.get("msgstr", "")
            else:
                entry.msgstr_plural = list(item.get("msgstr_plural", []))
                polish = catalogs.get("pl", {}).get(key)
                if polish is not None and item.get("pl"):
                    polish.msgstr_plural = list(item["pl"])
                    polish.flags.discard("fuzzy")
            entry.flags.discard("fuzzy")
            applied += 1
        for language, (po, entries, removed, _untranslated, changed) in list(result.items()):
            result[language] = (po, entries, removed, [e for e in entries if not e.translated], changed)
        self.stdout.write(f"{path}: przyjęto {applied}, nieznanych {len(unknown)}")
        for msgid in unknown:
            self.stdout.write(f"  nieznany tekst: {msgid!r}")
