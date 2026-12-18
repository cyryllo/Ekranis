# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.translation import gettext as _, gettext_lazy

from devices.lookup import find_group
from devices.models import Device
from library.importer import import_directory, playlist_from_media, schedule_all_day


class Command(BaseCommand):
    help = gettext_lazy("Importuje pliki z katalogu do biblioteki (np. skopiowany /home/admin/mp4 ze starego ekranu). "
                        "Opcjonalnie tworzy z nich playlistę w tej samej kolejności i wpis harmonogramu na cały dzień.")

    def add_arguments(self, parser):
        # Opcje po angielsku i po polsku (dawne nazwy działają dalej).
        parser.add_argument("katalog", metavar=_("katalog"), help=_("Katalog z plikami do importu"))
        parser.add_argument("--folder", default="", help=_("Folder w bibliotece"))
        parser.add_argument("--playlist", "--playlista", dest="playlista",
                            help=_("Utwórz playlistę o tej nazwie z zaimportowanych plików"))
        parser.add_argument("--group", "--grupa", dest="grupa",
                            help=_("Zaplanuj playlistę dla grupy (nazwa albo ścieżka „Budynek A / Recepcja”)"))
        parser.add_argument("--device", "--urzadzenie", dest="urzadzenie",
                            help=_("Zaplanuj playlistę dla urządzenia (nazwa)"))
        parser.add_argument("--priority", "--priorytet", dest="priorytet", type=int, default=10,
                            help=_("Priorytet wpisu w harmonogramie"))

    def handle(self, *args, **opts):
        directory = Path(opts["katalog"])
        if not directory.is_dir():
            raise CommandError(_("Nie ma katalogu %(dir)s") % {"dir": directory})
        if (opts["grupa"] or opts["urzadzenie"]) and not opts["playlista"]:
            raise CommandError(_("--group/--device wymagają --playlist"))
        group = device = None
        if opts["grupa"]:
            group, error = find_group(opts["grupa"])
            if error:
                raise CommandError(f"{error}: {opts['grupa']}")
        if opts["urzadzenie"]:
            device = Device.objects.filter(name=opts["urzadzenie"]).first()
            if device is None:
                raise CommandError(_("Nie ma urządzenia %(name)r") % {"name": opts["urzadzenie"]})

        with transaction.atomic():
            result = import_directory(directory, folder=opts["folder"])
            self.stdout.write(_("Nowe: %(created)s, już w bibliotece: %(existing)s, pominięte: %(skipped)s")
                              % {"created": result.created, "existing": result.existing, "skipped": len(result.skipped)})
            for name, reason in result.skipped:
                self.stdout.write("  " + _("pominięto %(name)s: %(reason)s") % {"name": name, "reason": reason})
            if opts["playlista"] and result.media:
                playlist = playlist_from_media(opts["playlista"], [m for _, m in result.media])
                self.stdout.write(self.style.SUCCESS(_("Playlista „%(name)s”, pozycji: %(count)s")
                                                     % {"name": playlist.name, "count": len(result.media)}))
                if group or device:
                    schedule_all_day(playlist, group=group, device=device, priority=opts["priorytet"])
                    self.stdout.write(self.style.SUCCESS(_("Zaplanowano na cały dzień dla: %(target)s") % {"target": group or device}))
