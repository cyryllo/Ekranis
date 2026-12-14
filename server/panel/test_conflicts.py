# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import date, time

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from devices.models import Device, Group
from playlists.conflicts import same_priority_conflicts, times_overlap
from playlists.models import Playlist, Schedule


def entry(**kw):
    return Schedule(**{"days": "0123456", "priority": 10, "enabled": True, **kw})


class TimesOverlapTests(TestCase):
    def test_hours_days_overnight_and_dates(self):
        day = entry(days="01234", start_time=time(7), end_time=time(18))
        self.assertTrue(times_overlap(day, entry(days="4", start_time=time(12), end_time=time(14))))
        self.assertFalse(times_overlap(day, entry(days="56")))                                      # weekend
        self.assertFalse(times_overlap(day, entry(days="01234", start_time=time(18), end_time=time(20))))  # styk
        night = entry(days="6", start_time=time(22), end_time=time(6))                               # nd → pn rano
        self.assertTrue(times_overlap(night, entry(days="0", start_time=time(5), end_time=time(8))))
        self.assertFalse(times_overlap(entry(date_to=date(2026, 11, 30)), entry(date_from=date(2026, 12, 1))))


class ConflictTests(TestCase):
    def setUp(self):
        self.firma = Group.objects.create(name="Cała firma")
        self.bud = Group.objects.create(name="Budynek A", parent=self.firma)
        self.magazyn = Group.objects.create(name="Magazyn", parent=self.firma)
        self.tv = Device.objects.create(name="Hol", serial="s1", status=Device.Status.ACTIVE, last_seen=timezone.now())
        self.tv.groups.add(self.bud)
        self.p1 = Playlist.objects.create(name="Dzienna")
        self.p2 = Playlist.objects.create(name="Komunikat")
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)

    def add(self, playlist, priority=10, **target):
        return Schedule.objects.create(playlist=playlist, days="01234", start_time=time(7), end_time=time(18),
                                       priority=priority, **target)

    def test_same_priority_on_parent_group_and_device(self):
        old = self.add(self.p1, group=self.firma)
        new = self.add(self.p2, device=self.tv)
        self.assertEqual(same_priority_conflicts(new), [old])
        self.assertEqual(same_priority_conflicts(old), [new])
        self.assertEqual(same_priority_conflicts(self.add(self.p2, priority=20, device=self.tv)), [])
        self.assertEqual(same_priority_conflicts(self.add(self.p2, group=self.magazyn)), [old])   # przez grupę nadrzędną

    def test_sibling_groups_and_disabled_entries_do_not_conflict(self):
        self.add(self.p1, group=self.bud)
        self.assertEqual(same_priority_conflicts(self.add(self.p2, group=self.magazyn)), [])
        Schedule.objects.update(enabled=False)
        self.assertEqual(same_priority_conflicts(self.add(self.p2, group=self.bud)), [])

    def test_warning_on_save_and_in_calendar(self):
        old = self.add(self.p1, group=self.bud)
        response = self.client.post(reverse("panel:schedule-new"), {
            "playlist": self.p2.pk, "target_type": "device", "device": self.tv.pk, "days_list": ["4"],
            "start_time": "12:00", "end_time": "14:00", "priority": 10, "enabled": "on"}, follow=True)
        self.assertContains(response, "Ten wpis może nie grać")
        self.assertContains(response, "„Dzienna” (Cała firma / Budynek A, pn–pt 07:00–18:00)")
        new = Schedule.objects.get(playlist=self.p2)
        page = self.client.get(reverse("panel:schedule") + f"?cel=g{self.bud.pk}&wpis={old.pk}")
        self.assertContains(page, "Przykrywa")
        page = self.client.get(reverse("panel:schedule") + f"?cel=d{self.tv.pk}&wpis={new.pk}")
        self.assertContains(page, "Może nie grać.")
        response = self.client.post(reverse("panel:schedule-edit", args=[new.pk]), {
            "playlist": self.p2.pk, "target_type": "device", "device": self.tv.pk, "days_list": ["4"],
            "start_time": "12:00", "end_time": "14:00", "priority": 50, "enabled": "on"}, follow=True)
        self.assertNotContains(response, "może nie grać")
