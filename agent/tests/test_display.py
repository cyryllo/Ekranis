# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ekranis_agent.display import Display, scheduled_on

WORKDAYS = {"display": {"windows": [{"days": "01234", "from": "07:00", "to": "19:00"}]}}
NIGHT_SHIFT = {"display": {"windows": [{"days": "4", "from": "22:00", "to": "06:00"}]}}
MON_8, MON_20, SAT_10 = datetime(2026, 11, 23, 8), datetime(2026, 11, 23, 20), datetime(2026, 11, 28, 10)


class ScheduledOnTests(unittest.TestCase):
    def test_without_hours_always_on(self):
        self.assertTrue(scheduled_on({}, MON_20))
        self.assertTrue(scheduled_on(None, MON_20))

    def test_workdays(self):
        self.assertTrue(scheduled_on(WORKDAYS, MON_8))
        self.assertFalse(scheduled_on(WORKDAYS, MON_20))
        self.assertFalse(scheduled_on(WORKDAYS, SAT_10))

    def test_overnight_window_counts_to_start_day(self):
        self.assertTrue(scheduled_on(NIGHT_SHIFT, datetime(2026, 11, 27, 23)))   # pt 23:00
        self.assertTrue(scheduled_on(NIGHT_SHIFT, datetime(2026, 11, 28, 5)))    # sb 5:00 (z piątku)
        self.assertFalse(scheduled_on(NIGHT_SHIFT, datetime(2026, 11, 28, 23)))  # sb 23:00


class DisplayTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.calls = self.tmp / "calls.txt"
        self.fail_flag = self.tmp / "fail"
        helper = self.tmp / "helper.py"
        lines = [
            "import sys",
            "from pathlib import Path",
            f"if Path({str(self.fail_flag)!r}).exists(): sys.exit('brak uprawnień')",
            f"Path({str(self.calls)!r}).open('a').write(sys.argv[1] + chr(10))",
        ]
        helper.write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
        self.store_file = self.tmp / "display.json"
        self.cfg = {"display_helper": [sys.executable, str(helper)], "display_sudo": False}

    def make(self):
        def load():
            return json.loads(self.store_file.read_text()) if self.store_file.exists() else None

        def save(data):
            self.store_file.write_text(json.dumps(data))

        return Display(self.cfg, (load, save))

    def calls_made(self):
        return self.calls.read_text().split() if self.calls.exists() else []

    def test_off_after_hours_and_on_in_the_morning(self):
        d = self.make()
        self.assertTrue(d.update(WORKDAYS, MON_8))
        self.assertEqual(self.calls_made(), [])               # włączony obraz to stan normalny
        self.assertFalse(d.update(WORKDAYS, MON_20))
        self.assertEqual(d.report()["state"], "off")
        self.assertFalse(d.update(WORKDAYS, MON_20))           # bez ponownego wywołania
        self.assertTrue(d.update(WORKDAYS, datetime(2026, 11, 24, 7, 1)))
        self.assertEqual(self.calls_made(), ["off", "on"])

    def test_state_survives_restart(self):
        self.make().update(WORKDAYS, MON_20)
        again = self.make()                                    # agent uruchomiony ponownie w nocy
        self.assertFalse(again.update(WORKDAYS, MON_20))
        self.assertTrue(again.update(WORKDAYS, datetime(2026, 11, 24, 8)))
        self.assertEqual(self.calls_made(), ["off", "on"])

    def test_manual_override_until_next_change(self):
        d = self.make()
        d.update(WORKDAYS, MON_20)                             # noc: wygaszony
        d.set_override("on", WORKDAYS, MON_20)                 # „Włącz teraz”
        self.assertTrue(d.update(WORKDAYS, MON_20))
        self.assertEqual(d.report()["reason"], "manual")
        self.assertTrue(d.update(WORKDAYS, datetime(2026, 11, 24, 8)))   # rano: harmonogram i tak włącza
        self.assertEqual(d.report()["reason"], "schedule")
        self.assertFalse(d.update(WORKDAYS, datetime(2026, 11, 24, 20)))  # wieczorem znów według godzin
        self.assertEqual(self.calls_made(), ["off", "on", "off"])

    def test_helper_failure_is_reported_and_retried_later(self):
        d = self.make()
        self.fail_flag.write_text("x")
        self.assertTrue(d.update(WORKDAYS, MON_20))            # nie udało się: obraz nadal włączony
        self.assertIn("brak uprawnień", d.report()["error"])
        self.fail_flag.unlink()
        self.assertTrue(d.update(WORKDAYS, MON_20))            # przed upływem RETRY_SECONDS bez prób
        d._next_try = 0
        self.assertFalse(d.update(WORKDAYS, MON_20))
        self.assertIsNone(d.report()["error"])

    def test_disabled_control_keeps_screen_on(self):
        self.cfg["display_control"] = False
        d = self.make()
        self.assertTrue(d.update(WORKDAYS, MON_20))
        self.assertEqual(self.calls_made(), [])


if __name__ == "__main__":
    unittest.main()
