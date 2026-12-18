# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand
from django.utils.translation import gettext as _, gettext_lazy

from library.models import DisplayProfile, Media, Rendition
from library.tasks import prepare_profile
from library.transcode import missing_for_profile


class Command(BaseCommand):
    help = gettext_lazy("Zleca workerowi brakujące wersje filmów pod profile wyświetlania (np. po aktualizacji albo "
                        "dodaniu profilu). Uruchamiane przy starcie kontenera app; samo zlecenie trwa chwilę.")

    def add_arguments(self, parser):
        parser.add_argument("--retry", "--ponow", dest="ponow", action="store_true",
                            help=_("Spróbuj ponownie wersji z błędem i przerwanych (np. po restarcie workera)"))

    def handle(self, *args, **opts):
        if opts["ponow"]:
            removed, _details = (Rendition.objects.exclude(profile=None)
                          .filter(status__in=[Media.Status.FAILED, Media.Status.PROCESSING]).delete())
            self.stdout.write(_("Usunięte wersje z błędem albo przerwane: %(count)s.") % {"count": removed})
        for profile in DisplayProfile.objects.order_by("pk"):
            missing = len(missing_for_profile(profile))
            if missing:
                prepare_profile.delay(profile.pk)
            self.stdout.write(_("Profil %(name)s: filmów do zmniejszenia %(count)s.") % {"name": profile.name, "count": missing})
