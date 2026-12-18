# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.conf import settings
from django.core.management.base import BaseCommand
from django.template.defaultfilters import filesizeformat
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from library.cleanup import cleanup_storage


class Command(BaseCommand):
    help = gettext_lazy("Usuwa pliki bez wpisu w bazie (usunięte materiały, ich miniatury, wersje filmów i źródła "
                        "prezentacji), osierocone dłużej niż EKRANIS_ORPHAN_GRACE_HOURS. Worker robi to sam co 6 "
                        "godzin.")

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help=gettext_lazy("Tylko pokaż, co zostałoby usunięte; niczego nie zmieniaj"))
        parser.add_argument("--grace-hours", type=int, default=None,
                            help=gettext_lazy("Zapas czasu w godzinach (domyślnie z ustawień)"))

    def handle(self, *args, **opts):
        result = cleanup_storage(grace_hours=opts["grace_hours"], dry_run=opts["dry_run"])
        for reason in result.skipped:
            self.stderr.write(_("Pominięto: %(reason)s") % {"reason": reason})
        deleted = {str(c.path) for c in result.deleted}
        grace = settings.EKRANIS_ORPHAN_GRACE_HOURS if opts["grace_hours"] is None else opts["grace_hours"]
        for cand, first_seen in result.orphans:
            if str(cand.path) in deleted:
                state = _("do usunięcia") if opts["dry_run"] else _("usunięto")
            else:
                state = _("od %(since)s") % {"since": timezone.localtime(first_seen).strftime("%Y-%m-%d %H:%M")}
            self.stdout.write(f"  {cand.kind:8} {filesizeformat(cand.size):>10}  {state}  {cand.path}")
        if opts["dry_run"]:
            message = _("Nieużywane pliki: %(count)s (%(size)s), do usunięcia teraz: %(deleted)s (%(deleted_size)s); "
                        "zapas %(hours)s h. Nic nie zmieniono.")
        else:
            message = _("Nieużywane pliki: %(count)s (%(size)s), usunięto: %(deleted)s (%(deleted_size)s); "
                        "zapas %(hours)s h.")
        self.stdout.write(message % {"count": len(result.orphans), "size": filesizeformat(result.orphan_bytes),
                                     "deleted": len(result.deleted),
                                     "deleted_size": filesizeformat(result.deleted_bytes), "hours": grace})
