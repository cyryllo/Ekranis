# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Dane demonstracyjne do obejrzenia panelu: grupy, ekrany w różnych stanach, media, playlisty,
harmonogram, zrzuty ekranu, alerty i dziennik zmian. Tylko dla osobnej bazy demo (DEBUG).

--lang en: te same dane po angielsku (np. do angielskich zrzutów pomocy). Teksty, które zapisuje kod serwera
(alerty, zdarzenia), powstają w języku serwera, więc uruchamiaj wtedy z EKRANIS_LANGUAGE=en."""

import io
import uuid
from datetime import time, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone, translation
from PIL import Image, ImageDraw, ImageFont

from devices.models import Device, Event, Group
from devices.screenshots import save_screenshot
from ekranis import __version__
from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from notifications import engine
from notifications.models import MailSettings
from panel.access import OPERATOR_GROUP
from panel.models import AuditLog, UserPreference
from playlists.models import Playlist, PlaylistItem, Schedule

COLORS = {
    "Plakat jesień": ("#C9D3E6", "#14213D"),
    "Menu tygodnia": ("#F3D9C4", "#14213D"),
    "Agenda dnia": ("#E6E0F2", "#14213D"),
    "Zasady BHP": ("#D6E6DA", "#14213D"),
    "Rekrutacja 2027": ("#14213D", "#F2A86A"),
    "Mapa ewakuacji": ("#F6E3A8", "#14213D"),
}

# Dane demo po angielsku (--lang en). Klucze to teksty polskie użyte niżej; brak wpisu = tekst bez zmian.
# Z tego słownika korzysta też tools/make_help_screenshots.py (demo_text), żeby znaleźć obiekty po nazwie.
DEMO_EN = {
    # grupy
    "Cała firma": "Whole company", "Budynek A": "Building A", "Budynek B": "Building B", "Magazyn": "Warehouse",
    "Recepcja": "Reception", "Stołówka": "Cafeteria", "Sale konferencyjne": "Conference rooms",
    # materiały i foldery
    "Plakat jesień": "Autumn poster", "Menu tygodnia": "Weekly menu", "Agenda dnia": "Today's agenda",
    "Zasady BHP": "Safety rules", "Rekrutacja 2027": "Recruitment 2027", "Mapa ewakuacji": "Evacuation map",
    "Wideo powitalne": "Welcome video", "Spot świąteczny": "Holiday spot",
    "Kantyna": "Canteen", "Bezpieczeństwo": "Safety", "Komunikaty HR": "HR notices", "Promocje": "Promotions",
    "Przykładowa treść · panel Ekranis": "Sample content · Ekranis panel",
    # playlisty
    "Dzienna": "Daytime", "Lunch": "Lunch", "Komunikat piątkowy": "Friday announcement", "Weekend": "Weekend",
    # ekrany
    "Recepcja-TV1": "Reception-TV1", "Recepcja-TV2": "Reception-TV2", "Sala konferencyjna": "Conference room",
    "Wejście główne": "Main entrance", "Hol B": "Lobby B", "Korytarz 1p": "Corridor 1F",
    "Biuro obsługi": "Service desk", "Hol C": "Lobby C",
    # poczta i konta
    "admin@firma.local": "admin@example.com", "marketing@firma.local": "marketing@example.com",
    "ekranis@firma.local": "ekranis@example.com", "it@firma.local": "it@example.com",
    # zdarzenia i dziennik zmian
    "Restart odtwarzacza po zamrożeniu obrazu": "Player restarted after a frozen picture",
    "Zaakceptowano w panelu": "Approved in the panel",
    "Przykład: serwer SMTP nie skonfigurowany": "Example: SMTP server not configured",
    "pt 12:00–14:00, priorytet 50": "Fri 12:00–14:00, priority 50",
}


def demo_text(text, lang="pl"):
    """Tekst danych demo w wybranym języku (polski jest źródłowy)."""
    return DEMO_EN.get(text, text) if lang == "en" else text


FONT_CANDIDATES = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/segoeui.ttf",
                   "C:/Windows/Fonts/arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]


def font(size):
    """Czcionka z polskimi znakami (domyślna czcionka Pillow nie ma np. „ń”)."""
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def picture(text, bg, fg, size=(1920, 1080), lang="pl"):
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    font_big = font(size[0] // 14)
    small = font(size[0] // 40)
    draw.rectangle([0, size[1] - 24, size[0], size[1]], fill="#E07A2E")
    draw.text((size[0] // 12, size[1] // 3), text, font=font_big, fill=fg)
    draw.text((size[0] // 12, size[1] // 3 + size[0] // 10), demo_text("Przykładowa treść · panel Ekranis", lang),
              font=small, fill=fg)
    return img


def png_bytes(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


class Command(BaseCommand):
    help = translation.gettext_lazy("Wypełnia bazę przykładowymi danymi do obejrzenia panelu (tylko osobna baza demo).")

    def add_arguments(self, parser):
        parser.add_argument("--lang", choices=["pl", "en"], default="pl",
                            help=translation.gettext("język danych demo (en: także konto admin z angielskim panelem)"))

    def handle(self, *args, **opts):
        if not settings.DEBUG:
            raise CommandError(translation.gettext("Tylko w trybie deweloperskim (EKRANIS_DEBUG=1)."))
        if Device.objects.exists():
            raise CommandError(translation.gettext("Baza nie jest pusta. Użyj osobnej bazy demo."))
        lang = opts["lang"]
        if lang != settings.LANGUAGE_CODE:
            self.stderr.write(translation.gettext("Uwaga: język serwera to %(server)s, a dane demo w %(demo)s (ustaw EKRANIS_LANGUAGE=%(demo)s).")
                              % {"server": settings.LANGUAGE_CODE, "demo": lang})
        # Teksty z kodu serwera (np. alerty) w języku danych demo
        with translation.override(lang):
            self.seed(lang)
        self.stdout.write(self.style.SUCCESS(translation.gettext(
            "Dane demo gotowe. Logowanie: admin / admin-dev-12345 (administrator), "
            "marketing / marketing-dev-12345 (operator treści).")))

    def seed(self, lang):
        def t(text):
            return demo_text(text, lang)

        now = timezone.now()
        User = get_user_model()

        # Użytkownicy
        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", t("admin@firma.local"), "admin-dev-12345")
        admin = User.objects.get(username="admin")
        if lang != "pl":
            UserPreference.objects.update_or_create(user=admin, defaults={"language": lang})
        marketing = User.objects.create_user("marketing", t("marketing@firma.local"), "marketing-dev-12345")
        marketing.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))

        # Grupy
        firma = Group.objects.create(name=t("Cała firma"))
        bud_a = Group.objects.create(name=t("Budynek A"), parent=firma)
        bud_b = Group.objects.create(name=t("Budynek B"), parent=firma)
        magazyn = Group.objects.create(name=t("Magazyn"), parent=firma)
        recepcja = Group.objects.create(name=t("Recepcja"), parent=bud_a)
        stolowka = Group.objects.create(name=t("Stołówka"), parent=bud_a)
        sale = Group.objects.create(name=t("Sale konferencyjne"), parent=bud_a)

        # Media (klucze słownika media: nazwy polskie, w bazie nazwy w języku demo)
        media = {}
        for key, (bg, fg) in COLORS.items():
            name = t(key)
            size = (1080, 1920) if key == "Plakat jesień" else (1920, 1080)
            sha, rel, length = ingest_upload(
                SimpleUploadedFile(f"{name}.png", png_bytes(picture(name, bg, fg, size, lang))), ".png")
            m = Media.objects.create(name=name, kind="image", sha256=sha, rel_path=rel, size=length,
                                     original_name=f"{name}.png", created_by=marketing,
                                     folder=t({"Menu tygodnia": "Kantyna", "Zasady BHP": "Bezpieczeństwo",
                                               "Mapa ewakuacji": "Bezpieczeństwo",
                                               "Rekrutacja 2027": "Komunikaty HR"}.get(key, "Promocje")))
            process_media(m.pk)
            media[key] = m
        for key, seconds in (("Wideo powitalne", 45), ("Spot świąteczny", 30)):
            name = t(key)
            sha, rel, length = ingest_upload(SimpleUploadedFile(f"{name}.mp4", uuid.uuid4().bytes * 4000), ".mp4")
            m = Media.objects.create(name=name, kind="video", sha256=sha, rel_path=rel, size=length,
                                     original_name=f"{name}.mp4", folder=t("Promocje"), created_by=marketing)
            process_media(m.pk)
            Media.objects.filter(pk=m.pk).update(duration=seconds, width=1920, height=1080)
            media[key] = Media.objects.get(pk=m.pk)
        Media.objects.filter(name=t("Spot świąteczny")).update(valid_from=timezone.localdate() + timedelta(days=10))

        # Playlisty i harmonogram
        def playlist(name, items):
            p = Playlist.objects.create(name=t(name))
            for pos, (mname, dur) in enumerate(items, 1):
                PlaylistItem.objects.create(playlist=p, media=media[mname], position=pos, duration=dur)
            return p

        dzienna = playlist("Dzienna", [("Wideo powitalne", None), ("Agenda dnia", 15), ("Plakat jesień", 15),
                                       ("Rekrutacja 2027", 10)])
        lunch = playlist("Lunch", [("Menu tygodnia", 20), ("Plakat jesień", 10)])
        piatek = playlist("Komunikat piątkowy", [("Rekrutacja 2027", 20)])
        bhp = playlist("Bezpieczeństwo", [("Zasady BHP", 15), ("Mapa ewakuacji", 15)])
        weekend = playlist("Weekend", [("Plakat jesień", 20), ("Wideo powitalne", None)])
        Schedule.objects.create(playlist=bhp, group=firma, priority=5)
        Schedule.objects.create(playlist=dzienna, group=bud_a, days="01234", start_time=time(7), end_time=time(18),
                                priority=10)
        Schedule.objects.create(playlist=dzienna, group=bud_b, days="01234", start_time=time(7), end_time=time(17),
                                priority=10)
        Schedule.objects.create(playlist=weekend, group=bud_a, days="56", start_time=time(9), end_time=time(15),
                                priority=10)
        Schedule.objects.create(playlist=lunch, group=stolowka, days="01234", start_time=time(11), end_time=time(14),
                                priority=20)
        Schedule.objects.create(playlist=piatek, group=recepcja, days="4", start_time=time(12), end_time=time(14),
                                priority=50, date_from=timezone.localdate() - timedelta(days=20),
                                date_to=timezone.localdate() + timedelta(days=40))

        # Ekrany w różnych stanach
        sha_of = {key: m.sha256 for key, m in media.items()}

        def device(name, group, ip, *, status="active", seen=30, rotation=0, playing="Dzienna", item="Agenda dnia",
                   system=None, playback=None, sync=None, shot=None):
            name = t(name)
            d = Device.objects.create(
                name=name, serial=f"10000000{uuid.uuid4().hex[:8]}", mac=f"d8:3a:dd:{ip.split('.')[-1]:0>2}:4f:90"[:17],
                hostname="pi-" + name.lower().replace(" ", "-").replace("ł", "l").replace("ó", "o").replace("ż", "z"),
                model="Raspberry Pi 5 Model B Rev 1.0", os_version="Armbian 25.8 bookworm", agent_version=__version__,
                last_ip=ip, status=status, rotation=rotation,
                approved_at=now - timedelta(days=12) if status == "active" else None,
                last_seen=now - timedelta(seconds=seen) if seen is not None else None,
                last_status={
                    "manifest_version": "a91f3c0b", "pending_version": "a91f3c0b",
                    "playing": {"playlist": t(playing)} if playing else None,
                    "playback": playback or {"state": "playing", "file": f"{sha_of.get(item, '')}.png",
                                             "position_advancing": True},
                    "sync": sync or {"complete": True, "missing": 0, "sources": {"nfs": 6}},
                    "system": {"temp_c": 54.2, "load": 0.42, "ram_used_pct": 38, "disk_free_pct": 71,
                               "uptime": 6 * 86400 + 4 * 3600, "hdmi": {"HDMI-A-1": "connected"},
                               "throttled": {"undervoltage_now": False, "undervoltage_since_boot": False},
                               "services": {"ekranis-player": "active"}, **(system or {})},
                },
                manifest_version_reported="a91f3c0b",
            )
            d.groups.add(group)
            if shot:
                bg, fg = COLORS.get(shot, ("#C9D3E6", "#14213D"))
                size = (1080, 1920) if rotation in (90, 270) else (1920, 1080)
                save_screenshot(d, png_bytes(picture(t(shot), bg, fg, size, lang)))
            return d

        device("Recepcja-TV1", recepcja, "10.20.1.15", rotation=90, item="Plakat jesień", shot="Plakat jesień")
        device("Recepcja-TV2", recepcja, "10.20.1.16", item="Agenda dnia", shot="Agenda dnia")
        device("Stołówka", stolowka, "10.20.1.20", playing="Lunch", item="Menu tygodnia", shot="Menu tygodnia")
        device("Sala konferencyjna", sale, "10.20.1.22", item="Agenda dnia", shot="Agenda dnia")
        device("Wejście główne", bud_a, "10.20.1.10", item="Rekrutacja 2027", shot="Rekrutacja 2027")
        device("Hol B", bud_b, "10.20.2.11", item="Agenda dnia", shot="Agenda dnia",
               system={"hdmi": {"HDMI-A-1": "disconnected"}})
        device("Korytarz 1p", bud_b, "10.20.2.14", seen=2 * 3600 + 28 * 60, shot="Agenda dnia")
        device("Biuro obsługi", bud_b, "10.20.2.20", item="Rekrutacja 2027", shot="Rekrutacja 2027",
               sync={"complete": False, "missing": 1, "sources": {"nfs": 5},
                     "errors": ["https: 3f2a9c1e5b7d: HTTP 404"]})
        device("Magazyn", magazyn, "10.20.3.5", playing="Bezpieczeństwo", item="Zasady BHP", shot="Zasady BHP",
               system={"throttled": {"undervoltage_now": False, "undervoltage_since_boot": True}, "temp_c": 67.5})
        device("Hol C", bud_a, "10.20.1.31", status="pending", seen=60, playing=None)

        # Ustawienia poczty (adresy przykładowe, wysyłka i tak się nie uda bez prawdziwego serwera)
        cfg = MailSettings.load()
        cfg.smtp_host, cfg.from_email, cfg.recipients = "", t("ekranis@firma.local"), t("it@firma.local")
        cfg.save()

        # Alerty i zdarzenia
        engine.update_alerts(now - timedelta(minutes=30))
        engine.update_alerts(now)
        for d, kind, msg in ((Device.objects.get(name=t("Magazyn")), "samonaprawa",
                              "Restart odtwarzacza po zamrożeniu obrazu"),
                             (Device.objects.get(name=t("Stołówka")), "approved", "Zaakceptowano w panelu"),
                             (None, "mail_error", "Przykład: serwer SMTP nie skonfigurowany")):
            Event.objects.create(device=d, kind=kind, message=t(msg))

        # Dziennik zmian (akcje zawsze po polsku: tłumaczy je dopiero widok dziennika)
        for user, action, otype, repr_, details in (
            (marketing, "wgranie", "media", t("Menu tygodnia"), f"{t('Menu tygodnia')}.png, folder: {t('Kantyna')}"),
            (marketing, "dodanie pozycji", "playlist", t("Lunch"), t("Menu tygodnia")),
            (admin, "dodanie wpisu", "schedule", f"{t('Komunikat piątkowy')} → {t('Budynek A')} / {t('Recepcja')}",
             t("pt 12:00–14:00, priorytet 50")),
            (admin, "akceptacja", "device", t("Recepcja-TV2"), ""),
        ):
            AuditLog.objects.create(user=user, username=user.username, action=action, object_type=otype,
                                    object_repr=repr_, details=details)
