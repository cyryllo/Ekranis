# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import time

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from devices.display import effective_for_device, manifest_section
from devices.health import device_health
from devices.models import Command, Device, DisplayHours, Group
from notifications import engine
from notifications.models import DeviceAlert
from panel.access import OPERATOR_GROUP
from playlists.manifest import build_manifest


class DisplayHoursTests(TestCase):
    def setUp(self):
        self.firma = Group.objects.create(name="Cała firma")
        self.bud = Group.objects.create(name="Budynek A", parent=self.firma)
        self.recepcja = Group.objects.create(name="Recepcja", parent=self.bud)
        self.magazyn = Group.objects.create(name="Magazyn", parent=self.firma)
        self.device = Device.objects.create(name="Recepcja-TV1", serial="s1", status=Device.Status.ACTIVE,
                                            last_seen=timezone.now())
        self.device.groups.add(self.recepcja)

    def hours(self, days="01234", start=7, end=19, **target):
        return DisplayHours.objects.create(days=days, start_time=time(start), end_time=time(end), **target)

    def test_no_hours_means_always_on_and_unchanged_manifest(self):
        self.assertTrue(effective_for_device(self.device).always_on)
        self.assertNotIn("display", build_manifest(self.device))

    def test_nearest_group_wins_and_device_overrides(self):
        self.hours(group=self.firma, start=6, end=22)
        self.hours(group=self.bud, start=7, end=19)
        eff = effective_for_device(self.device)
        self.assertEqual((eff.source, [(w.start_time.hour, w.end_time.hour) for w in eff.windows]),
                         ("Cała firma / Budynek A", [(7, 19)]))
        self.hours(device=self.device, days="0123456", start=0, end=23)
        self.assertEqual(effective_for_device(self.device).source, "urządzenie")

    def test_several_groups_sum_windows(self):
        self.hours(group=self.bud, start=7, end=19)
        self.hours(group=self.magazyn, days="5", start=8, end=12)
        self.device.groups.add(self.magazyn)
        section = manifest_section(self.device)
        self.assertEqual(section["windows"], [{"days": "01234", "from": "07:00", "to": "19:00"},
                                              {"days": "5", "from": "08:00", "to": "12:00"}])

    def test_manifest_version_changes_with_hours(self):
        before = build_manifest(self.device)["version"]
        self.hours(group=self.firma)
        after = build_manifest(self.device)
        self.assertNotEqual(before, after["version"])
        self.assertEqual(after["display"]["source"], "Cała firma")

    def test_frozen_only_for_video_not_for_repeated_image(self):
        # Ten sam obraz w dwóch raportach (kolejne obiegi playlisty, pozycja 0.0) to nie zamrożenie.
        self.device.last_status = {"playback": {"state": "playing", "file": "f44c78c9.png", "position": 0.0,
                                                "position_advancing": False}, "system": {}}
        self.device.save()
        self.assertNotEqual(device_health(self.device).kind, "frozen")
        # Film, którego czas stoi: zamrożony.
        self.device.last_status = {"playback": {"state": "playing", "file": "e5e7dcb9.mp4", "position": 12.5,
                                                "position_advancing": False}, "system": {}}
        self.device.save()
        self.assertEqual(device_health(self.device).kind, "frozen")

    def test_display_off_is_not_an_alert(self):
        self.device.last_status = {"display": {"state": "off", "reason": "schedule"},
                                   "playback": {"state": "display_off"}, "system": {}}
        self.device.save()
        health = device_health(self.device)
        self.assertEqual((health.label, health.kind, health.is_problem), ("Wygaszony", "display_off", False))
        engine.update_alerts(timezone.now())
        self.assertFalse(DeviceAlert.objects.exists())


class DisplayHoursPanelTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)
        self.group = Group.objects.create(name="Budynek A")
        self.device = Device.objects.create(name="Hol", serial="s2", status=Device.Status.ACTIVE,
                                            last_seen=timezone.now())
        self.device.groups.add(self.group)

    def test_group_hours_add_delete_and_validation(self):
        url = reverse("panel:group-display-add", args=[self.group.pk])
        self.client.post(url, {"days_list": ["0", "1", "2", "3", "4"], "start_time": "07:00", "end_time": "19:00"})
        window = DisplayHours.objects.get(group=self.group)
        self.assertEqual((window.days, window.start_time, window.end_time), ("01234", time(7), time(19)))
        self.client.post(url, {"days_list": ["5"], "start_time": "09:00", "end_time": "09:00"})
        self.assertEqual(DisplayHours.objects.count(), 1)  # te same godziny: odrzucone
        page = self.client.get(reverse("panel:group-detail", args=[self.group.pk]))
        self.assertContains(page, "Godziny pracy ekranów")
        device_page = self.client.get(reverse("panel:device-detail", args=[self.device.pk]) + "?tab=harmonogram")
        self.assertContains(device_page, "z grupy: Budynek A")
        self.client.post(reverse("panel:group-display-delete", args=[self.group.pk, window.pk]))
        self.assertFalse(DisplayHours.objects.exists())

    def test_group_hours_edit(self):
        window = DisplayHours.objects.create(group=self.group, days="01234", start_time=time(7),
                                             end_time=time(19))
        detail = reverse("panel:group-detail", args=[self.group.pk])
        page = self.client.get(detail)
        self.assertContains(page, f'href="?godziny={window.pk}#godziny-h"')
        page = self.client.get(f"{detail}?godziny={window.pk}")
        self.assertContains(page, "Zapisz zmiany")
        self.assertContains(page, 'value="07:00"')
        self.assertContains(page, reverse("panel:group-display-edit", args=[self.group.pk, window.pk]))
        url = reverse("panel:group-display-edit", args=[self.group.pk, window.pk])
        response = self.client.post(url, {"days_list": ["0", "1", "2", "3", "4", "5"],
                                          "start_time": "06:30", "end_time": "15:50"})
        self.assertRedirects(response, detail + "#godziny-h", fetch_redirect_response=False)
        window.refresh_from_db()
        self.assertEqual((window.days, window.start_time, window.end_time), ("012345", time(6, 30), time(15, 50)))
        # Błędne dane: okno bez zmian, powrót do edycji tego okna.
        response = self.client.post(url, {"days_list": ["0"], "start_time": "08:00", "end_time": "08:00"})
        self.assertRedirects(response, f"{detail}?godziny={window.pk}#godziny-h", fetch_redirect_response=False)
        window.refresh_from_db()
        self.assertEqual(window.start_time, time(6, 30))

    def test_time_text_is_understood(self):
        from panel.forms import normalize_time_text
        cases = {"7": "07:00", "730": "07:30", "0730": "07:30", "7.30": "07:30", "7:30": "07:30", " 15,45 ": "15:45",
                 "22h00": "22:00", "07:30": "07:30", "7:5": "07:05", "": "", "24": "24", "1260": "1260", "ab": "ab"}
        for raw, expected in cases.items():
            self.assertEqual(normalize_time_text(raw), expected, raw)
        # Pole w panelu to tekst z listą, nie <input type=time>.
        page = self.client.get(reverse("panel:group-detail", args=[self.group.pk]))
        self.assertContains(page, "data-timepick")
        self.assertNotContains(page, 'type="time"')
        self.client.post(reverse("panel:group-display-add", args=[self.group.pk]),
                         {"days_list": ["0"], "start_time": "730", "end_time": "22"})
        window = DisplayHours.objects.get(group=self.group)
        self.assertEqual((window.start_time, window.end_time), (time(7, 30), time(22)))
        self.client.post(reverse("panel:group-display-add", args=[self.group.pk]),
                         {"days_list": ["1"], "start_time": "25:00", "end_time": "22"})
        self.assertEqual(DisplayHours.objects.count(), 1)  # nieczytelna godzina: odrzucone

    def test_device_hours_edit_only_own_window(self):
        own = DisplayHours.objects.create(device=self.device, days="0", start_time=time(7), end_time=time(19))
        group_window = DisplayHours.objects.create(group=self.group, days="0", start_time=time(7), end_time=time(19))
        detail = reverse("panel:device-detail", args=[self.device.pk]) + "?tab=harmonogram"
        page = self.client.get(f"{detail}&godziny={own.pk}")
        self.assertContains(page, reverse("panel:device-display-edit", args=[self.device.pk, own.pk]))
        page = self.client.get(f"{detail}&godziny={group_window.pk}")  # okno grupy: zwykłe dodawanie
        self.assertContains(page, "Dodaj okno")
        response = self.client.post(reverse("panel:device-display-edit", args=[self.device.pk, own.pk]),
                                    {"days_list": ["5", "6"], "start_time": "09:00", "end_time": "14:00"})
        self.assertRedirects(response, detail + "#godz-h", fetch_redirect_response=False)
        own.refresh_from_db()
        self.assertEqual((own.days, own.start_time, own.end_time), ("56", time(9), time(14)))
        response = self.client.post(reverse("panel:device-display-edit", args=[self.device.pk, group_window.pk]),
                                    {"days_list": ["5"], "start_time": "09:00", "end_time": "14:00"})
        self.assertEqual(response.status_code, 404)

    def test_device_hours_and_manual_buttons(self):
        self.client.post(reverse("panel:device-display-add", args=[self.device.pk]),
                         {"days_list": ["4"], "start_time": "22:00", "end_time": "06:00"})
        self.assertEqual(DisplayHours.objects.get(device=self.device).days, "4")
        page = self.client.get(reverse("panel:device-detail", args=[self.device.pk]))
        self.assertContains(page, 'value="display_off"')
        self.client.post(reverse("panel:device-command", args=[self.device.pk]), {"kind": "display_off"})
        self.assertEqual(Command.objects.get().kind, "display_off")
        self.device.last_status = {"display": {"state": "off", "reason": "manual"}}
        self.device.save()
        page = self.client.get(reverse("panel:device-detail", args=[self.device.pk]))
        self.assertContains(page, 'value="display_on"')
        self.assertContains(page, "Wygaszony")

    def test_outdated_agent_and_update_command(self):
        import shutil
        from django.conf import settings
        from devices.apt_repo import build_test_deb, publish

        source = settings.EKRANIS_AGENT_DEB_DIR
        source.mkdir(parents=True, exist_ok=True)
        self.addCleanup(shutil.rmtree, settings.EKRANIS_APT_DIR, ignore_errors=True)
        self.addCleanup(shutil.rmtree, source, ignore_errors=True)
        build_test_deb(source, version="0.9.3")
        publish(sign=False)
        self.device.agent_version = "0.9.2"
        self.device.save()
        devices = self.client.get(reverse("panel:devices"))
        self.assertContains(devices, "0.9.2 → 0.9.3")
        self.assertContains(devices, "Starszy agent 1")
        self.assertContains(devices, 'value="update_agent"')
        detail = self.client.get(reverse("panel:device-detail", args=[self.device.pk]))
        self.assertContains(detail, "Aktualizuj agenta do 0.9.3")
        self.client.post(reverse("panel:devices-bulk"), {"ids": [str(self.device.pk)], "action": "update_agent"})
        self.assertEqual(Command.objects.filter(device=self.device, kind="update_agent").count(), 1)
        # Aktualny agent: bez przycisku i bez filtra.
        self.device.agent_version = "0.9.3"
        self.device.save()
        self.assertNotContains(self.client.get(reverse("panel:device-detail", args=[self.device.pk])),
                               "Aktualizuj agenta do")
        self.assertNotContains(self.client.get(reverse("panel:devices")), "Starszy agent")

    def test_retire_and_remove_from_panel(self):
        detail = reverse("panel:device-detail", args=[self.device.pk]) + "?tab=ustawienia"
        self.assertContains(self.client.get(detail), "Wycofaj ekran")
        self.client.post(reverse("panel:device-retire", args=[self.device.pk]))
        self.client.post(reverse("panel:device-retire", args=[self.device.pk]))  # drugi raz: bez duplikatu
        self.assertEqual(Command.objects.filter(device=self.device, kind="retire").count(), 1)
        self.assertContains(self.client.get(detail), "Wycofanie czeka na ekran")
        # Zwykłe polecenia nie przepuszczają wycofania (ma własny widok i potwierdzenie).
        self.client.post(reverse("panel:device-command", args=[self.device.pk]), {"kind": "retire"})
        self.assertEqual(Command.objects.filter(kind="retire").count(), 1)
        DisplayHours.objects.create(device=self.device, days="0", start_time=time(7), end_time=time(19))
        self.client.post(reverse("panel:device-remove", args=[self.device.pk]))
        self.assertFalse(Device.objects.filter(pk=self.device.pk).exists())
        self.assertFalse(DisplayHours.objects.exists())

    def test_events_tab_with_display_command_result(self):
        # Wynik polecenia display_on/off to stan ekranu bez pola „note” (wcześniej błąd 500).
        Command.objects.create(device=self.device, kind="display_on", state="done",
                               result={"error": None, "state": "on", "reason": "manual", "control": True})
        page = self.client.get(reverse("panel:device-detail", args=[self.device.pk]) + "?tab=zdarzenia")
        self.assertEqual(page.status_code, 200)

    def test_operator_cannot_change_hours(self):
        operator = get_user_model().objects.create_user("op", "o@example.com", "x")
        operator.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        self.client.force_login(operator)
        self.client.post(reverse("panel:group-display-add", args=[self.group.pk]),
                         {"days_list": ["0"], "start_time": "07:00", "end_time": "19:00"})
        self.assertFalse(DisplayHours.objects.exists())
        window = DisplayHours.objects.create(group=self.group, days="0", start_time=time(7), end_time=time(19))
        self.client.post(reverse("panel:group-display-edit", args=[self.group.pk, window.pk]),
                         {"days_list": ["0"], "start_time": "05:00", "end_time": "19:00"})
        window.refresh_from_db()
        self.assertEqual(window.start_time, time(7))
