# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand, CommandError
from django.utils.translation import gettext as _, gettext_lazy

from devices.apt_repo import AptRepoError, publish


class Command(BaseCommand):
    help = gettext_lazy("Odświeża repozytorium APT agenta (/apt/): dokłada paczki z obrazu serwera, indeks i podpis. "
                        "Uruchamiane przy starcie kontenera app.")

    def add_arguments(self, parser):
        parser.add_argument("--no-sign", action="store_true", help=_("bez podpisu GPG (tylko do testów)"))

    def handle(self, *args, **opts):
        try:
            names = publish(sign=not opts["no_sign"])
        except (AptRepoError, OSError) as exc:
            raise CommandError(_("Repozytorium APT: %(error)s") % {"error": exc}) from exc
        listed = ", ".join(names) if names else _("brak paczek")
        self.stdout.write(self.style.SUCCESS(_("Repozytorium APT gotowe: %(packages)s") % {"packages": listed}))
