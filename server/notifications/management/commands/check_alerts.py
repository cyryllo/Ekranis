# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from django.core.management.base import BaseCommand

from notifications import engine


class Command(BaseCommand):
    help = "Jednorazowo ocenia ekrany, aktualizuje alerty i wysyła zaległe maile (w produkcji robi to Celery beat co minutę)."

    def handle(self, *args, **opts):
        result = engine.run()
        self.stdout.write(f"Otwarte: {result['opened']}, zamknięte: {result['closed']}, wysłane maile: {result['mails']}")
