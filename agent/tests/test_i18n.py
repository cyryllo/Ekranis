# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Tłumaczenia agenta: kompletność słownika (przegląd kodu AST-em) i wybór języka."""

import ast
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ekranis_agent import i18n
from ekranis_agent.config import DEFAULTS

PACKAGE = Path(i18n.__file__).resolve().parent
LOG_METHODS = {"debug", "info", "warning", "error", "exception", "critical"}
PLACEHOLDER_RE = re.compile(r"%[-#0 +]*\d*(?:\.\d+)?[sdrf%]")


def _translated(node):
    """Wyrażenie jest tekstem przetłumaczonym: `_("…")` albo `_("…") if … else _("…")`."""
    if isinstance(node, ast.IfExp):
        return _translated(node.body) and _translated(node.orelse)
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_"


def scan_sources():
    """(teksty w _("…"), problemy: _() bez stałego tekstu, nieprzetłumaczone logi i wydruki)."""
    used, problems = {}, []
    for path in sorted(PACKAGE.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            # `status, manifest, _ = …` w module z tłumaczeniami podmienia funkcję _ (TypeError przy logu).
            if isinstance(node, ast.Name) and node.id == "_" and isinstance(node.ctx, ast.Store):
                if "from .i18n import _" in path.read_text(encoding="utf-8"):
                    problems.append(f"{path.name}:{node.lineno}: przypisanie do _ zasłania tłumaczenie")
            if not isinstance(node, ast.Call):
                continue
            where = f"{path.name}:{node.lineno}"
            func = node.func
            if isinstance(func, ast.Name) and func.id == "_":
                if len(node.args) == 1 and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                    used.setdefault(node.args[0].value, where)
                else:
                    problems.append(f"{where}: _() musi dostać jeden stały tekst (bez f-stringów)")
            elif (isinstance(func, ast.Attribute) and func.attr in LOG_METHODS
                  and isinstance(func.value, ast.Name) and func.value.id == "log"):
                if node.args and not _translated(node.args[0]):
                    problems.append(f"{where}: komunikat logu bez _()")
            elif isinstance(func, ast.Name) and func.id == "print" and node.args:
                first = node.args[0]
                if isinstance(first, ast.BinOp):
                    first = first.left
                if isinstance(first, (ast.Constant, ast.JoinedStr)):
                    problems.append(f"{where}: wydruk bez _()")
    return used, problems


class DictionaryTests(unittest.TestCase):
    def test_every_text_translated_and_no_unused_entries(self):
        used, problems = scan_sources()
        self.assertEqual(problems, [])
        self.assertGreater(len(used), 30)
        missing = sorted(f"{where}: {text}" for text, where in used.items() if text not in i18n.EN)
        self.assertEqual(missing, [], "brak tłumaczenia w ekranis_agent/i18n.py (EN)")
        self.assertEqual(sorted(set(i18n.EN) - set(used)), [], "nieużywane wpisy w słowniku EN")

    def test_translations_keep_placeholders(self):
        for source, english in i18n.EN.items():
            self.assertTrue(english.strip(), source)
            self.assertEqual(PLACEHOLDER_RE.findall(source), PLACEHOLDER_RE.findall(english), source)

    def test_default_config_has_empty_language(self):
        self.assertEqual(DEFAULTS["language"], "")


class LanguageSelectionTests(unittest.TestCase):
    def setUp(self):
        saved = (i18n._language, i18n._from_config)

        def restore():
            i18n._language, i18n._from_config = saved
        self.addCleanup(restore)

    def test_system_language(self):
        self.assertEqual(i18n.system_language({"LANG": "pl_PL.UTF-8"}), "pl")
        self.assertEqual(i18n.system_language({"LANG": "en_GB.UTF-8"}), "en")
        self.assertEqual(i18n.system_language({"LANG": "C.UTF-8"}), "en")
        self.assertEqual(i18n.system_language({}), "en")
        self.assertEqual(i18n.system_language({"LANG": "pl_PL.UTF-8", "LC_ALL": "de_DE.UTF-8"}), "en")
        self.assertEqual(i18n.system_language({"LANG": "en_US.UTF-8", "LC_ALL": ""}), "en")
        self.assertEqual(i18n.system_language({"LANG": "en_US.UTF-8", "EKRANIS_LANG": "pl"}), "pl")

    def test_config_language_wins_over_system_and_server(self):
        self.assertEqual(i18n.configure({"language": "en"}, environ={"LANG": "pl_PL.UTF-8"}), "en")
        self.assertEqual(i18n.server_language("pl"), "en")
        self.assertEqual(i18n._("restart za chwilę"), "restarting shortly")

    def test_empty_config_uses_system_then_server(self):
        self.assertEqual(i18n.configure({"language": ""}, environ={"LANG": "pl_PL.UTF-8"}), "pl")
        self.assertEqual(i18n._("restart za chwilę"), "restart za chwilę")
        self.assertEqual(i18n.server_language("en"), "en")
        self.assertEqual(i18n._("restart za chwilę"), "restarting shortly")
        self.assertEqual(i18n._("nieobsługiwane polecenie %r") % ("x",), "unsupported command 'x'")
        # Starszy serwer bez pola „language” i nieznany kod: bez zmian.
        self.assertEqual(i18n.server_language(None), "en")
        self.assertEqual(i18n.server_language("de"), "en")
        self.assertEqual(i18n.configure({}, environ={"LANG": "en_US.UTF-8"}), "en")

    def test_unknown_text_stays_unchanged(self):
        i18n.set_language("en")
        self.assertEqual(i18n._("tekst spoza słownika"), "tekst spoza słownika")

    def test_heartbeat_response_sets_language(self):
        from ekranis_agent.main import Agent

        i18n.configure({"language": ""}, environ={"LANG": "pl_PL.UTF-8"})
        with tempfile.TemporaryDirectory() as tmp:
            cfg = dict(DEFAULTS)
            cfg.update({"data_dir": f"{tmp}/data", "cache_dir": f"{tmp}/cache", "player_enabled": False,
                        "display_control": False})
            agent = Agent(cfg, {"server": "https://ekranis.test", "device_secret": "x", "name": "TV"})
            agent.client = mock.Mock()
            agent.client.post_json.return_value = {"status": "pending", "heartbeat_interval": 60}
            agent.heartbeat()
            self.assertEqual(i18n.get_language(), "pl")            # starszy serwer: bez zmian
            agent.client.post_json.return_value = {"status": "pending", "heartbeat_interval": 60, "language": "en"}
            agent.heartbeat()
            self.assertEqual(i18n.get_language(), "en")
            agent.client.post_json.return_value = {
                "status": "pending", "language": "en",
                "commands": [{"id": 7, "kind": "nieznane"}]}
            agent.heartbeat()
            agent.client.post_command_result.assert_called_once_with(
                7, False, {"error": "unsupported command 'nieznane'"})

    def test_enroll_response_sets_language(self):
        import json

        from ekranis_agent import identity

        i18n.configure({"language": ""}, environ={"LANG": "en_US.UTF-8"})
        with tempfile.TemporaryDirectory() as tmp:
            enroll = Path(tmp) / "ekranis-enroll.json"
            enroll.write_text(json.dumps({"server": "https://ekranis.test", "enroll_token": "t"}), encoding="utf-8")
            cfg = dict(DEFAULTS)
            cfg.update({"enroll_files": [str(enroll)], "identity_file": f"{tmp}/device.json",
                        "ca_file": f"{tmp}/ca.pem"})
            with mock.patch.object(identity, "ApiClient") as client_cls:
                client_cls.return_value.post_json.return_value = {
                    "device_id": "1", "device_secret": "s", "name": "TV", "status": "pending", "language": "pl"}
                self.assertEqual(identity.ensure_identity(cfg)["name"], "TV")
        self.assertEqual(i18n.get_language(), "pl")


if __name__ == "__main__":
    unittest.main()
