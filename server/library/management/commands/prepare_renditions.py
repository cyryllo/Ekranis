# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand

from library.models import DisplayProfile, Media, Rendition
from library.tasks import prepare_profile
from library.transcode import missing_for_profile


class Command(BaseCommand):
    help = ("Zleca workerowi brakujące wersje filmów pod profile wyświetlania (np. po aktualizacji albo dodaniu "
            "profilu). Uruchamiane przy starcie kontenera app; samo zlecenie trwa chwilę.")

    def add_arguments(self, parser):
        parser.add_argument("--ponow", action="store_true",
                            help="Spróbuj ponownie wersji z błędem i przerwanych (np. po restarcie workera)")

    def handle(self, *args, **opts):
        if opts["ponow"]:
            removed, _ = (Rendition.objects.exclude(profile=None)
                          .filter(status__in=[Media.Status.FAILED, Media.Status.PROCESSING]).delete())
            self.stdout.write(f"Usunięte wersje z błędem albo przerwane: {removed}.")
        for profile in DisplayProfile.objects.order_by("pk"):
            missing = len(missing_for_profile(profile))
            if missing:
                prepare_profile.delay(profile.pk)
            self.stdout.write(f"Profil {profile.name}: filmów do zmniejszenia {missing}.")
