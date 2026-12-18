# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand
from django.utils.translation import gettext as _, gettext_lazy

from notifications import engine


class Command(BaseCommand):
    help = gettext_lazy("Jednorazowo ocenia ekrany, aktualizuje alerty i wysyła zaległe maile (w produkcji robi to "
                        "Celery beat co minutę).")

    def handle(self, *args, **opts):
        result = engine.run()
        self.stdout.write(_("Otwarte: %(opened)s, zamknięte: %(closed)s, wysłane maile: %(mails)s") % result)
