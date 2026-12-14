# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""„Ogranicz do grup”: które ekrany widzi i zmienia użytkownik panelu.

Zasady (operator treści z ograniczeniem):
- ekrany: tylko z wybranych grup i ich podgrup;
- harmonogram: widzi wpisy obejmujące jego ekrany, zmienia tylko wpisy dla swoich grup i ekranów;
- playlisty: używa dowolnych, zmienia tylko te, które grają wyłącznie na jego ekranach (albo nigdzie);
- biblioteka: widzi całą, zmienia tylko materiały z playlist, które sam może zmieniać.

Administrator i operator bez ograniczenia mają dostęp do wszystkiego. Ograniczenie bez żadnej grupy
(np. po usunięciu grupy) oznacza brak ekranów, a nie dostęp do wszystkich.
"""

from functools import cached_property

from django.utils.translation import gettext as _

from devices.models import Device, Group

from .access import is_admin
from .models import UserScope


def with_subgroups(group_ids):
    """Wybrane grupy razem ze wszystkimi podgrupami (drzewo jest małe, więc wystarczy jedno zapytanie)."""
    children = {}
    for pk, parent in Group.objects.values_list("pk", "parent_id"):
        children.setdefault(parent, []).append(pk)
    found, todo = set(), list(group_ids)
    while todo:
        pk = todo.pop()
        if pk not in found:
            found.add(pk)
            todo.extend(children.get(pk, []))
    return found


class Scope:
    def __init__(self, group_ids=None, roots=()):
        self.restricted = group_ids is not None
        self.group_ids = set(group_ids or ())
        self.roots = list(roots)

    @cached_property
    def device_ids(self):
        return set(Device.objects.filter(groups__in=self.group_ids).values_list("pk", flat=True))

    def devices(self, qs=None):
        qs = Device.objects.all() if qs is None else qs
        return qs.filter(pk__in=self.device_ids) if self.restricted else qs

    def groups(self, qs=None):
        qs = Group.objects.all() if qs is None else qs
        return qs.filter(pk__in=self.group_ids) if self.restricted else qs

    def has_device(self, device):
        return not self.restricted or device.pk in self.device_ids

    def has_group(self, group):
        return not self.restricted or group.pk in self.group_ids

    def schedule_ok(self, schedule):
        """Czy użytkownik może zmienić (albo usunąć) ten wpis harmonogramu."""
        if not self.restricted:
            return True
        return schedule.group_id in self.group_ids or schedule.device_id in self.device_ids

    def schedule_filter(self, qs):
        """Wpisy dla grup i ekranów z zakresu (np. do liczników na pulpicie)."""
        if not self.restricted:
            return qs
        return qs.filter(group_id__in=self.group_ids) | qs.filter(device_id__in=self.device_ids)

    def playlist_ok(self, playlist):
        """Playlistę zmienia, gdy wszystkie jej wpisy harmonogramu są w jego zakresie (albo nie ma żadnych)."""
        return not self.restricted or all(self.schedule_ok(s) for s in playlist.schedules.all())

    def media_ok(self, media):
        """Materiał zmienia, gdy każda playlista, w której jest, jest w jego zakresie."""
        if not self.restricted:
            return True
        from playlists.models import Playlist

        return all(self.playlist_ok(p) for p in Playlist.objects.filter(items__media=media).distinct())

    @property
    def label(self):
        return ", ".join(str(g) for g in self.roots) or _("brak grup")


def scope_for(user):
    if is_admin(user):
        return Scope()
    record = UserScope.objects.filter(user=user).first()
    if record is None:
        return Scope()
    roots = list(record.groups.all())
    return Scope(with_subgroups([g.pk for g in roots]), roots)


def request_scope(request):
    """Zakres zalogowanego użytkownika, liczony raz na żądanie."""
    if not hasattr(request, "_ekranis_scope"):
        request._ekranis_scope = scope_for(request.user)
    return request._ekranis_scope


def set_scope(user, groups):
    """Ustawia ograniczenie do podanych grup; None zdejmuje ograniczenie (dostęp do wszystkich ekranów)."""
    if groups is None:
        UserScope.objects.filter(user=user).delete()
        return
    record, _created = UserScope.objects.get_or_create(user=user)
    record.groups.set(groups)


def scope_description(user):
    record = UserScope.objects.filter(user=user).prefetch_related("groups").first()
    if record is None:
        return "wszystkie ekrany"
    return "grupy: " + (", ".join(str(g) for g in record.groups.all()) or "brak (nie widzi żadnych ekranów)")
