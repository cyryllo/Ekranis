# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils.translation import gettext as _, gettext_lazy

from devices.models import EnrollmentToken, Group
from devices.enroll_file import build_enroll_payload


class Command(BaseCommand):
    help = gettext_lazy("Tworzy jednorazowy token i zapisuje plik ekranis-enroll.json dla nowego urządzenia.")

    def add_arguments(self, parser):
        parser.add_argument("--name", required=True, help=_("Nazwa urządzenia, np. Recepcja-TV1"))
        parser.add_argument("--group", help=_("Nazwa grupy (musi istnieć)"))
        parser.add_argument("--days", type=int, default=None, help=_("Ważność tokenu w dniach"))
        parser.add_argument("--out", default="ekranis-enroll.json", help=_("Plik wynikowy"))

    def handle(self, *args, **opts):
        group = None
        if opts["group"]:
            group = Group.objects.filter(name=opts["group"]).first()
            if group is None:
                raise CommandError(_("Nie ma grupy %(name)r.") % {"name": opts["group"]})
        token, plain = EnrollmentToken.create(name=opts["name"], group=group, ttl_days=opts["days"])
        out = Path(opts["out"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(build_enroll_payload(token, plain), indent=2, ensure_ascii=False), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(_("Zapisano %(file)s (ważny do %(until)s)")
                                             % {"file": out, "until": f"{token.expires_at:%Y-%m-%d %H:%M}"}))
