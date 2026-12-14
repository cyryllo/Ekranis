# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand, CommandError

from devices.apt_repo import AptRepoError, publish


class Command(BaseCommand):
    help = ("Odświeża repozytorium APT agenta (/apt/): dokłada paczki z obrazu serwera, indeks i podpis. "
            "Uruchamiane przy starcie kontenera app.")

    def add_arguments(self, parser):
        parser.add_argument("--no-sign", action="store_true", help="bez podpisu GPG (tylko do testów)")

    def handle(self, *args, **opts):
        try:
            names = publish(sign=not opts["no_sign"])
        except (AptRepoError, OSError) as exc:
            raise CommandError(f"Repozytorium APT: {exc}") from exc
        listed = ", ".join(names) if names else "brak paczek"
        self.stdout.write(self.style.SUCCESS(f"Repozytorium APT gotowe: {listed}"))
