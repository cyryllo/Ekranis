# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from datetime import timedelta

from django import template
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy, ngettext

register = template.Library()

DAY_SHORT = [gettext_lazy("pn"), gettext_lazy("wt"), gettext_lazy("śr"), gettext_lazy("czw"), gettext_lazy("pt"),
             gettext_lazy("sb"), gettext_lazy("nd")]


@register.filter
def duration(seconds):
    """125 → „2:05”."""
    if seconds in (None, ""):
        return "—"
    seconds = int(round(float(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


@register.filter
def duration_text(delta):
    """timedelta → „45 s”, „12 min”, „2 h 5 min”, „3 dni 4 h”."""
    if delta is None:
        return "—"
    secs = int(delta.total_seconds())
    if secs < 60:
        return f"{secs} s"
    minutes = secs // 60
    if minutes < 60:
        return f"{minutes} min"
    hours, minutes = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} h {minutes} min" if minutes else f"{hours} h"
    days, hours = divmod(hours, 24)
    days_text = ngettext("%(n)s dzień", "%(n)s dni", days) % {"n": days}
    return f"{days_text} {hours} h" if hours else days_text


@register.filter
def ago(value):
    """Czas względny: „30 s temu”, „2 h 28 min temu”, „wczoraj 18:15”."""
    if not value:
        return _("nigdy")
    now = timezone.now()
    delta = now - value
    if delta < timedelta(0):
        return _("przed chwilą")
    secs = int(delta.total_seconds())
    if secs < 60:
        return _("%(n)s s temu") % {"n": secs}
    if secs < 3600:
        return _("%(n)s min temu") % {"n": secs // 60}
    if secs < 6 * 3600:
        hours, minutes = divmod(secs // 60, 60)
        if minutes:
            return _("%(hours)s h %(minutes)s min temu") % {"hours": hours, "minutes": minutes}
        return _("%(hours)s h temu") % {"hours": hours}
    local = timezone.localtime(value)
    today = timezone.localdate()
    if local.date() == today:
        return _("dziś %(time)s") % {"time": f"{local:%H:%M}"}
    if local.date() == today - timedelta(days=1):
        return _("wczoraj %(time)s") % {"time": f"{local:%H:%M}"}
    return f"{local:%d.%m.%Y %H:%M}"


@register.filter
def days_label(days):
    """„01234” → „pn–pt”, „56” → „sb–nd”, „0123456” → „codziennie”."""
    days = "".join(sorted(set(days or "")))
    if days == "0123456":
        return _("codziennie")
    if not days:
        return "—"
    nums = [int(d) for d in days]
    if len(nums) > 2 and nums == list(range(nums[0], nums[-1] + 1)):
        return f"{DAY_SHORT[nums[0]]}–{DAY_SHORT[nums[-1]]}"
    if len(nums) == 2 and nums[1] == nums[0] + 1:
        return f"{DAY_SHORT[nums[0]]}–{DAY_SHORT[nums[1]]}"
    return ", ".join(str(DAY_SHORT[n]) for n in nums)


@register.filter
def hours_label(schedule):
    if schedule.start_time and schedule.end_time:
        return f"{schedule.start_time:%H:%M}–{schedule.end_time:%H:%M}"
    return _("cały dzień")


@register.filter
def get_item(mapping, key):
    try:
        return mapping.get(key)
    except AttributeError:
        return None


@register.filter
def initials(user):
    name = (user.get_full_name() or user.get_username() or "?").strip()
    parts = name.split()
    return ("".join(p[0] for p in parts[:2]) if len(parts) > 1 else name[:2]).upper()


@register.simple_tag(takes_context=True)
def query(context, **kwargs):
    """Bieżący query string z podmienionymi parametrami: {% query stan='ok' strona=None %}."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    encoded = params.urlencode()
    return f"?{encoded}" if encoded else "?"


@register.filter
def split(value, sep=" "):
    """„a b c”|split → ["a", "b", "c"] (lista nazw pól w szablonie)."""
    return str(value).split(sep)


@register.filter
def get_field(form, name):
    """Pole formularza po nazwie: form|get_field:"smb_share"."""
    return form[name]


@register.simple_tag
def help_link(slug, section=""):
    """Podpowiedź „?” prowadząca do rozdziału pomocy (w nowej karcie, żeby nie tracić wypełnionego formularza).
    section: kotwica polskiego nagłówka, np. {% help_link "harmonogram" "priorytety" %}."""
    from django.utils.html import format_html

    from ..help_topics import section_link

    url, title = section_link(slug, section)
    label = _("Pomoc: %(title)s") % {"title": title}
    return format_html('<a class="help-q" href="{}" target="_blank" rel="noopener" title="{}" aria-label="{}">?</a>',
                       url, label, label)
