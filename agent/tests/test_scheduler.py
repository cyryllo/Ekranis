# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import unittest
from datetime import datetime

from ekranis_agent.scheduler import entry_active, select

ITEM = {"sha256": "a" * 64, "file": "aa/aa/" + "a" * 64 + ".png"}


def entry(**kw):
    base = {"id": 1, "priority": 10, "days": "0123456", "from": None, "to": None,
            "date_from": None, "date_to": None, "items": [dict(ITEM)]}
    base.update(kw)
    return base


class SchedulerTests(unittest.TestCase):
    # 2026-11-20 to piątek (weekday 4)
    FRI_NOON = datetime(2026, 11, 20, 12, 30)

    def test_all_day_entry(self):
        self.assertTrue(entry_active(entry(), self.FRI_NOON))

    def test_day_filter(self):
        self.assertFalse(entry_active(entry(days="0123"), self.FRI_NOON))
        self.assertTrue(entry_active(entry(days="4"), self.FRI_NOON))

    def test_time_window_end_exclusive(self):
        e = entry(**{"from": "12:00", "to": "14:00"})
        self.assertTrue(entry_active(e, self.FRI_NOON))
        self.assertFalse(entry_active(e, datetime(2026, 11, 20, 14, 0)))

    def test_overnight_counts_for_start_day(self):
        e = entry(days="4", **{"from": "22:00", "to": "06:00"})
        self.assertTrue(entry_active(e, datetime(2026, 11, 20, 23, 0)))   # piątek wieczór
        self.assertTrue(entry_active(e, datetime(2026, 11, 21, 5, 0)))    # sobota rano = noc z piątku
        self.assertFalse(entry_active(e, datetime(2026, 11, 20, 5, 0)))   # piątek rano = noc z czwartku

    def test_date_range(self):
        e = entry(date_from="2026-11-21")
        self.assertFalse(entry_active(e, self.FRI_NOON))

    def test_priority_wins(self):
        low = entry(id=1, priority=10)
        high = entry(id=2, priority=50, days="4", **{"from": "12:00", "to": "14:00"})
        chosen, _ = select({"schedule": [low, high]}, self.FRI_NOON)
        self.assertEqual(chosen["id"], 2)
        chosen, _ = select({"schedule": [low, high]}, datetime(2026, 11, 20, 15, 0))
        self.assertEqual(chosen["id"], 1)

    def test_expired_items_skipped_and_entry_falls_through(self):
        expired = entry(id=2, priority=50, items=[dict(ITEM, valid_to="2026-11-01")])
        fallback = entry(id=1, priority=10)
        chosen, items = select({"schedule": [expired, fallback]}, self.FRI_NOON)
        self.assertEqual(chosen["id"], 1)
        self.assertEqual(len(items), 1)

    def test_nothing_scheduled(self):
        self.assertEqual(select({"schedule": [entry(days="0")]}, self.FRI_NOON), (None, []))
        self.assertEqual(select(None, self.FRI_NOON), (None, []))


if __name__ == "__main__":
    unittest.main()
