# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand
from django.utils.translation import gettext as _, gettext_lazy

from library.models import Media
from library.thumbnails import has_thumb, make_thumbnail


class Command(BaseCommand):
    help = gettext_lazy("Tworzy brakujące miniatury materiałów (np. po aktualizacji albo odtworzeniu kopii).")

    def add_arguments(self, parser):
        parser.add_argument("--all", "--wszystkie", dest="wszystkie", action="store_true",
                            help=_("Odtwórz także istniejące miniatury"))

    def handle(self, *args, **opts):
        made = failed = skipped = 0
        for media in Media.objects.filter(status=Media.Status.READY).order_by("pk"):
            if has_thumb(media) and not opts["wszystkie"]:
                skipped += 1
                continue
            if make_thumbnail(media):
                made += 1
            else:
                failed += 1
        self.stdout.write(self.style.SUCCESS(_("Miniatury: utworzone %(made)s, nieudane %(failed)s, już były %(skipped)s.")
                                             % {"made": made, "failed": failed, "skipped": skipped}))
