# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Opis wydania z CHANGELOG.md: sekcja „## [X.Y.Z] – data” bez nagłówka (do GitHub Releases).

    python tools/release_notes.py 0.9.6 > notes.md

Kod wyjścia 1, gdy w CHANGELOG nie ma sekcji tej wersji (wydanie bez opisu to zwykle zapomniany wpis).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def notes(version, text):
    match = re.search(rf"^## \[{re.escape(version)}\][^\n]*\n(.*?)(?=^## \[|\Z)", text, re.S | re.M)
    return match.group(1).strip() if match else None


def main(argv):
    if len(argv) != 2:
        print("Użycie: release_notes.py <wersja>", file=sys.stderr)
        return 2
    version = argv[1].removeprefix("v")
    body = notes(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    if body is None:
        print(f"W CHANGELOG.md nie ma sekcji [{version}].", file=sys.stderr)
        return 1
    sys.stdout.reconfigure(encoding="utf-8")
    print(body)
    print("\n---\n")
    print("Instalacja / installation: https://cyryllo.github.io/Ekranis/ · "
          f"obraz serwera / server image: `ghcr.io/cyryllo/ekranis-server:{version}`")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
