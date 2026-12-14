# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Każdy niepusty plik Pythona i skrypt powłoki ma nagłówek licencji SPDX (wymóg publikacji na AGPL).

Sprawdza kod serwera, a gdy jest obok (repozytorium, nie obraz serwera), także agenta, wdrożenie i narzędzia.
"""

from pathlib import Path
from unittest import TestCase

SERVER = Path(__file__).resolve().parent.parent
ROOT = SERVER.parent
DIRS = [SERVER] + [ROOT / d for d in ("agent", "deploy", "tools") if (ROOT / d / ".").is_dir() and ROOT != SERVER]
SKIP_PARTS = {".venv", "__pycache__", "node_modules", "dist", "var"}
HEADER = "SPDX-License-Identifier: AGPL-3.0-only"


class SpdxTests(TestCase):
    def test_source_files_have_spdx_header(self):
        missing = []
        for base in DIRS:
            for path in list(base.rglob("*.py")) + list(base.rglob("*.sh")):
                if SKIP_PARTS & set(path.relative_to(base).parts):
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                if text.strip() and HEADER not in text[:600]:
                    missing.append(str(path.relative_to(ROOT)))
        self.assertEqual(missing, [], "Dodaj na początku pliku:\n# SPDX-FileCopyrightText: 2026 Cyryl Sochacki\n"
                                      f"# {HEADER}")
