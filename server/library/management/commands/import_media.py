# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from devices.lookup import find_group
from devices.models import Device
from library.importer import import_directory, playlist_from_media, schedule_all_day


class Command(BaseCommand):
    help = ("Importuje pliki z katalogu do biblioteki (np. skopiowany /home/admin/mp4 ze starego ekranu). "
            "Opcjonalnie tworzy z nich playlistę w tej samej kolejności i wpis harmonogramu na cały dzień.")

    def add_arguments(self, parser):
        parser.add_argument("katalog")
        parser.add_argument("--folder", default="", help="Folder w bibliotece")
        parser.add_argument("--playlista", help="Utwórz playlistę o tej nazwie z zaimportowanych plików")
        parser.add_argument("--grupa", help="Zaplanuj playlistę dla grupy (nazwa albo ścieżka „Budynek A / Recepcja”)")
        parser.add_argument("--urzadzenie", help="Zaplanuj playlistę dla urządzenia (nazwa)")
        parser.add_argument("--priorytet", type=int, default=10)

    def handle(self, *args, **opts):
        directory = Path(opts["katalog"])
        if not directory.is_dir():
            raise CommandError(f"Nie ma katalogu {directory}")
        if (opts["grupa"] or opts["urzadzenie"]) and not opts["playlista"]:
            raise CommandError("--grupa/--urzadzenie wymagają --playlista")
        group = device = None
        if opts["grupa"]:
            group, error = find_group(opts["grupa"])
            if error:
                raise CommandError(f"{error}: {opts['grupa']}")
        if opts["urzadzenie"]:
            device = Device.objects.filter(name=opts["urzadzenie"]).first()
            if device is None:
                raise CommandError(f"Nie ma urządzenia {opts['urzadzenie']!r}")

        with transaction.atomic():
            result = import_directory(directory, folder=opts["folder"])
            self.stdout.write(f"Nowe: {result.created}, już w bibliotece: {result.existing}, pominięte: {len(result.skipped)}")
            for name, reason in result.skipped:
                self.stdout.write(f"  pominięto {name}: {reason}")
            if opts["playlista"] and result.media:
                playlist = playlist_from_media(opts["playlista"], [m for _, m in result.media])
                self.stdout.write(self.style.SUCCESS(f"Playlista „{playlist.name}”, pozycji: {len(result.media)}"))
                if group or device:
                    schedule_all_day(playlist, group=group, device=device, priority=opts["priorytet"])
                    self.stdout.write(self.style.SUCCESS(f"Zaplanowano na cały dzień dla: {group or device}"))
