# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from devices.models import Device, Group
from library.models import Media
from playlists.models import Playlist, PlaylistItem, Schedule

from .access import ADMIN_GROUP, OPERATOR_GROUP
from .models import AuditLog, UserScope
from .scope import scope_for, set_scope


class ScopeTests(TestCase):
    """„Ogranicz do grup”: operator z Budynku A nie widzi i nie zmienia ekranów Magazynu."""

    def setUp(self):
        self.firma = Group.objects.create(name="Cała firma")
        self.bud = Group.objects.create(name="Budynek A", parent=self.firma)
        self.recepcja = Group.objects.create(name="Recepcja", parent=self.bud)
        self.magazyn = Group.objects.create(name="Magazyn", parent=self.firma)
        self.hol = self.device("Hol-TV", self.recepcja)
        self.mag = self.device("Magazyn-TV", self.magazyn)

        self.op = get_user_model().objects.create_user("op", password="x")
        self.op.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
        set_scope(self.op, [self.bud])
        self.client.force_login(self.op)

        self.media = Media.objects.create(name="Plakat", kind="image", sha256="a" * 64, rel_path="aa/plakat.png",
                                          size=10, status=Media.Status.READY)
        self.own = Playlist.objects.create(name="Recepcja-info")
        self.shared = Playlist.objects.create(name="Komunikaty firmy")
        PlaylistItem.objects.create(playlist=self.shared, media=self.media, position=1)
        self.own_entry = self.entry(self.own, group=self.recepcja)
        self.firm_entry = self.entry(self.shared, group=self.firma)

    def device(self, name, group):
        device = Device.objects.create(name=name, serial=name, status=Device.Status.ACTIVE, last_seen=timezone.now())
        device.groups.add(group)
        return device

    def entry(self, playlist, **target):
        return Schedule.objects.create(playlist=playlist, days="0123456", priority=10, **target)

    def test_scope_includes_subgroups(self):
        scope = scope_for(self.op)
        self.assertEqual(scope.group_ids, {self.bud.pk, self.recepcja.pk})
        self.assertEqual(scope.device_ids, {self.hol.pk})
        self.assertFalse(scope_for(get_user_model().objects.create_superuser("adm", "a@example.com", "x")).restricted)

    def test_dashboard_and_screenshots_only_own_screens(self):
        page = self.client.get(reverse("panel:dashboard"))
        self.assertContains(page, "Hol-TV")
        self.assertNotContains(page, "Magazyn-TV")
        self.assertContains(page, "grupy: Cała firma / Budynek A")
        self.assertEqual(self.client.get(reverse("panel:device-screenshot", args=[self.mag.pk])).status_code, 404)

    def test_schedule_targets_and_inherited_entries(self):
        page = self.client.get(reverse("panel:schedule") + f"?cel=g{self.magazyn.pk}")
        self.assertNotContains(page, "Magazyn")           # poza zakresem: ani w wyborze, ani jako cel
        self.assertContains(page, "Recepcja")
        page = self.client.get(reverse("panel:schedule") + f"?cel=g{self.recepcja.pk}&wpis={self.firm_entry.pk}")
        self.assertContains(page, "Komunikaty firmy")       # wpis z „Cała firma” widać…
        self.assertContains(page, "możesz go tylko oglądać")  # …ale bez edycji
        self.client.post(reverse("panel:schedule-delete", args=[self.firm_entry.pk]))
        self.assertTrue(Schedule.objects.filter(pk=self.firm_entry.pk).exists())
        self.client.post(reverse("panel:schedule-delete", args=[self.own_entry.pk]))
        self.assertFalse(Schedule.objects.filter(pk=self.own_entry.pk).exists())

    def test_cannot_plan_on_foreign_group(self):
        data = {"playlist": self.own.pk, "target_type": "group", "days_list": list("0123456"), "priority": 10,
                "enabled": "on"}
        self.client.post(reverse("panel:schedule-new"), {**data, "group": self.magazyn.pk})
        self.assertFalse(Schedule.objects.filter(group=self.magazyn).exists())
        self.client.post(reverse("panel:schedule-new"), {**data, "group": self.bud.pk})
        self.assertTrue(Schedule.objects.filter(group=self.bud).exists())

    def test_playlists_shared_with_other_screens_are_read_only(self):
        page = self.client.get(reverse("panel:playlist-detail", args=[self.shared.pk]))
        self.assertContains(page, "tylko podgląd")
        self.assertNotContains(page, reverse("panel:playlist-delete", args=[self.shared.pk]))
        response = self.client.post(reverse("panel:playlist-add", args=[self.shared.pk, self.media.pk]))
        self.assertContains(response, "spoza Twoich grup", status_code=403)
        self.assertEqual(self.shared.items.count(), 1)
        self.client.post(reverse("panel:playlist-add", args=[self.own.pk, self.media.pk]))
        self.assertEqual(self.own.items.count(), 1)
        self.client.post(reverse("panel:playlist-create"), {"name": "Nowa"})
        self.assertTrue(Playlist.objects.filter(name="Nowa").exists())

    def test_media_in_foreign_playlist_is_read_only(self):
        url = reverse("panel:media-edit", args=[self.media.pk])
        self.assertContains(self.client.get(url), "możesz go tylko oglądać")
        self.assertEqual(self.client.post(url, {"name": "Zmienione"}).status_code, 403)
        self.firm_entry.delete()                            # playlista gra już tylko… nigdzie
        self.assertNotContains(self.client.get(url), "możesz go tylko oglądać")

    def test_scope_without_groups_sees_nothing(self):
        UserScope.objects.get(user=self.op).groups.clear()
        page = self.client.get(reverse("panel:dashboard"))
        self.assertNotContains(page, "Hol-TV")
        self.assertNotContains(page, "Magazyn-TV")

    def test_operator_without_scope_sees_everything(self):
        set_scope(self.op, None)
        page = self.client.get(reverse("panel:dashboard"))
        self.assertContains(page, "Magazyn-TV")
        self.assertEqual(self.client.post(reverse("panel:playlist-add", args=[self.shared.pk, self.media.pk])).status_code, 302)


class ScopeSettingsTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser("admin", "a@example.com", "x")
        self.client.force_login(self.admin)
        self.bud = Group.objects.create(name="Budynek A")
        self.url = reverse("panel:settings") + "?sekcja=uzytkownicy"

    def create(self, **extra):
        data = {"username": "jan", "password": "Dlugie-haslo-123", "role": OPERATOR_GROUP, **extra}
        return self.client.post(reverse("panel:settings-user-create"), data)

    def test_create_limited_operator(self):
        self.create(limit="on", scope_groups=[self.bud.pk])
        user = get_user_model().objects.get(username="jan")
        self.assertEqual(list(user.ekranis_scope.groups.all()), [self.bud])
        self.assertIn("grupy: Budynek A", AuditLog.objects.get(action="utworzenie konta").details)
        self.assertContains(self.client.get(self.url), "Budynek A")

    def test_limit_needs_groups_and_operator_role(self):
        self.create(limit="on")
        self.create(limit="on", scope_groups=[self.bud.pk], role=ADMIN_GROUP)
        self.assertFalse(get_user_model().objects.filter(username="jan").exists())

    def test_change_scope_and_promote_to_admin(self):
        self.create()
        user = get_user_model().objects.get(username="jan")
        update = reverse("panel:settings-user-update", args=[user.pk])
        self.client.post(update, {"action": "scope", f"u{user.pk}-limit": "on", f"u{user.pk}-scope_groups": [self.bud.pk]})
        self.assertTrue(UserScope.objects.filter(user=user).exists())
        self.assertIn("wszystkie ekrany → grupy: Budynek A", AuditLog.objects.get(action="zmiana zakresu ekranów").details)
        self.client.post(update, {"action": "admin"})
        self.assertFalse(UserScope.objects.filter(user=user).exists())
        self.client.post(update, {"action": "operator"})
        self.client.post(update, {"action": "scope"})       # bez zaznaczenia: dostęp do wszystkich
        self.assertFalse(UserScope.objects.filter(user=user).exists())
