# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Zrzuty ekranu do pomocy w panelu (server/panel/static/panel/help/*.png) i do README (docs/zrzuty/*.png).

Stawia tymczasową instancję panelu z danymi przykładowymi (SQLite w katalogu tymczasowym), loguje się
w przeglądarce Edge (Playwright, bez okna), robi zrzuty z ramkami i numerami kroków, a na koniec zatrzymuje
instancję i usuwa jej dane. Prawdziwe dane nie są potrzebne ani dotykane.

    server/.venv/Scripts/python -m pip install -r tools/requirements-docs.txt     (raz)
    server/.venv/Scripts/python tools/make_help_screenshots.py [--assets KATALOG] [--only nazwa1,nazwa2] [--lang en]

--only: nazwy zrzutów pomocy; zrzuty do README mają przedrostek „readme-” (np. readme-pulpit).

--lang en: panel i dane demo po angielsku (seed_demo --lang en, EKRANIS_LANGUAGE=en); zrzuty pod tymi samymi
           nazwami do server/panel/static/panel/help/en/ i docs/zrzuty/en/. Teksty w selektorach (przyciski,
           nagłówki) tłumaczy server/locale/en/LC_MESSAGES/django.po.

--assets: katalog ze slajdami prezentacji (slajd-01.png …) i filmem prezentacja.mp4, np. z konwersji
          docs/Ekrany informacyjne — nowy system.pptx na serwerze; bez niego zostają same plansze z seed_demo.
"""

import argparse
import importlib.util
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "server"
OUT = SERVER / "panel" / "static" / "panel" / "help"  # inne języki: OUT/<język>/
README_OUT = ROOT / "docs" / "zrzuty"  # zrzuty bez ramek do README (readme=True w definicji); inne języki: /<język>/
LOCALE = SERVER / "locale"
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
ADMIN = ("admin", "admin-dev-12345")
ORANGE = "#E07A2E"

EXTRA_DEMO = r'''
import json, os, shutil
from datetime import timedelta
from pathlib import Path
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont
from devices.models import Device, Group
from devices.screenshots import save_screenshot
from library.models import Media
from library.storage import ingest_upload
from library.tasks import process_media
from library.thumbnails import thumb_path
from notifications.models import MailSettings
from playlists.models import Playlist, PlaylistItem
from django.conf import settings
from panel.management.commands.seed_demo import demo_text

assets = Path(os.environ.get("DEMO_ASSETS", "")) if os.environ.get("DEMO_ASSETS") else None
now = timezone.now()
LANG = os.environ.get("DEMO_LANG", "pl")
def nm(text): return demo_text(text, LANG)  # nazwy obiektów z seed_demo
def tr(pl, en): return en if LANG == "en" else pl
PRES = tr("Prezentacje", "Presentations")
PRES_NAME = tr("Ekrany informacyjne — nowy system", "Information screens — the new system")

def poster(text, size=(1920, 1080), bg="#14213D", fg="#F2A86A"):
    img = Image.new("RGB", size, bg)
    d = ImageDraw.Draw(img)
    d.text((size[0] // 12, size[1] // 3), text, font=ImageFont.load_default(size=size[0] // 14), fill=fg)
    return img

# Miniatury dla filmów z seed_demo (lokalnie bez ffmpeg): plansza z tytułem
for m in Media.objects.filter(kind="video"):
    if not thumb_path(m).exists():
        thumb_path(m).parent.mkdir(parents=True, exist_ok=True)
        img = poster(m.name); img.thumbnail((480, 480)); img.save(thumb_path(m), "JPEG", quality=82)

presentation = None
if assets and (assets / "prezentacja.mp4").exists():
    slides = sorted(assets.glob("slajd-*.png"))
    sha, rel, size = ingest_upload(SimpleUploadedFile("prezentacja.mp4", (assets / "prezentacja.mp4").read_bytes()), ".mp4")
    presentation = Media.objects.create(name=PRES_NAME, kind="video", sha256=sha, rel_path=rel,
                                        size=size, original_name=f"{PRES_NAME}.pptx", folder=PRES)
    process_media(presentation.pk)
    Media.objects.filter(pk=presentation.pk).update(duration=len(slides) * 6, width=1920, height=1080)
    img = Image.open(slides[0]).convert("RGB"); img.thumbnail((480, 480)); img.save(thumb_path(presentation), "JPEG", quality=82)
    slide_media = []
    for n, path in enumerate(slides[:6], 1):
        sha, rel, size = ingest_upload(SimpleUploadedFile(path.name, path.read_bytes()), ".png")
        m = Media.objects.create(name=tr("Ekrany informacyjne — slajd", "Information screens — slide") + f" {n:02d}",
                                 kind="image", sha256=sha, rel_path=rel, size=size, original_name=f"{PRES_NAME}.pptx",
                                 folder=PRES)
        process_media(m.pk)
        slide_media.append(m)
    playlist = Playlist.objects.create(name=tr("Prezentacja: nowy system", "Presentation: the new system"),
                                       description=tr("Slajdy z prezentacji dla zarządu", "Slides from the board presentation"))
    for pos, m in enumerate(slide_media, 1):
        PlaylistItem.objects.create(playlist=playlist, media=m, position=pos, duration=12)
    dzienna = Playlist.objects.get(name=nm("Dzienna"))
    PlaylistItem.objects.create(playlist=dzienna, media=presentation, position=dzienna.items.count() + 1)
    for name, slide in (("Recepcja-TV2", slides[0]), ("Sala konferencyjna", slides[min(3, len(slides) - 1)])):
        save_screenshot(Device.objects.get(name=nm(name)), slide.read_bytes())
    # Prezentacja źródłowa filmu (karta „Konwertuj ponownie” na stronie materiału)
    from library.documents import store_source
    from library.models import Document
    src, src_size = store_source(SimpleUploadedFile("nowy-system.pptx", b"demo"), ".pptx")
    doc = Document.objects.create(name=presentation.name, original_name=presentation.original_name, source_path=str(src),
                                  size=src_size, mode=Document.Mode.VIDEO, slide_seconds=6, folder=PRES,
                                  status=Document.Status.READY, pages=len(slides), finished_at=timezone.now())
    doc.result_media.set([presentation])

# Godziny pracy: Budynek A pn–pt 7–19 i sb 9–14; „Biuro obsługi” wygaszone (poza godzinami)
from datetime import time as dtime
from devices.models import DisplayHours
bud_a = Group.objects.get(name=nm("Budynek A"))
DisplayHours.objects.create(group=bud_a, days="01234", start_time=dtime(7), end_time=dtime(19))
DisplayHours.objects.create(group=bud_a, days="5", start_time=dtime(9), end_time=dtime(14))
office = Device.objects.get(name=nm("Biuro obsługi"))
office.last_status = {**(office.last_status or {}), "display": {"state": "off", "reason": "schedule"},
                      "playback": {"state": "display_off"}}
office.save()

# Operator ograniczony do grupy (Ustawienia → Użytkownicy, kolumna „Ekrany”)
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group as AuthGroup
from panel.access import OPERATOR_GROUP
from panel.scope import set_scope
reception = get_user_model().objects.create_user(tr("recepcja-a", "reception-a"),
                                                 tr("recepcja@firma.local", "reception@example.com"), "recepcja-dev-12345")
reception.groups.add(AuthGroup.objects.get(name=OPERATOR_GROUP))
set_scope(reception, [bud_a])

cfg = MailSettings.load()
domain = tr("firma.local", "example.com")
cfg.smtp_host, cfg.smtp_port, cfg.smtp_username = f"smtp.{domain}", 587, f"ekranis@{domain}"
cfg.from_email, cfg.from_name, cfg.recipients = f"ekranis@{domain}", "Ekranis", f"it@{domain}\nhelpdesk@{domain}"
cfg.quiet_enabled, cfg.last_sent_at = True, now - timedelta(hours=3)
cfg.save()

# Kopie zapasowe: stan, jaki zapisuje wykonawca na hoście (etykiety kopii po polsku: panel je tłumaczy)
TEST_OK = tr("połączenie OK, zapis działa", "connection OK, writing works")
control = Path(settings.EKRANIS_BACKUP_CONTROL_DIR); (control / "requests").mkdir(parents=True, exist_ok=True)
def iso(dt): return timezone.localtime(dt).isoformat(timespec="seconds")
backups = []
for days, label, user, hm in ((0, "ręczna", "admin", None), (0, "automatyczna", "", (2, 31, 6)), (1, "automatyczna", "", (2, 31, 4)), (2, "przed odtworzeniem ekranis-20261120-023104.dump", "admin", (10, 15, 12)), (2, "automatyczna", "", (2, 31, 5))):
    t = timezone.localtime(now - timedelta(days=days, hours=1 if hm is None else 0))
    if hm: t = t.replace(hour=hm[0], minute=hm[1], second=hm[2])
    stamp = t.strftime("%Y%m%d-%H%M%S")
    backups.append({"file": f"ekranis-{stamp}.dump", "stamp": stamp, "created": iso(t), "db_bytes": 104857 + days * 900,
                    "config_bytes": 8192, "label": label, "user": user})
state = {"version": 1, "updated": iso(now), "backups": backups, "last_backup": backups[0]["created"],
         "media": {"files": 128, "bytes": 2_400_000_000}, "documents": {"files": 6, "bytes": 42_000_000},
         "backup_dir": "/srv/ekranis-backup", "backup_dir_bytes": 2_520_000_000, "disk_free": 380_000_000_000,
         "disk_total": 460_000_000_000, "keep_days": 14, "remote_target": True,
         "remote": {"mode": "smb", "smb_share": tr("//nas.firma.local/kopie", "//nas.example.com/backups"), "smb_subdir": "ekranis", "smb_port": "445",
                    "smb_vers": "3.0", "smb_user": "ekranis", "smb_domain": "", "ssh_host": "", "ssh_port": "",
                    "ssh_user": "", "ssh_path": "", "has_password": True, "public_key": ""},
         "remote_last": {"time": backups[1]["created"], "ok": True, "message": tr("wysłano", "sent"), "mode": "smb"},
         "remote_test": {"time": iso(now - timedelta(days=1)), "ok": True, "message": TEST_OK, "mode": "smb"},
         "next_run": timezone.localtime(now + timedelta(days=1)).strftime("%a %Y-%m-%d") + " 02:34:52 CET"}
(control / "state.json").write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
(control / "status.json").write_text(json.dumps({"running": None}), encoding="utf-8")
history = [{"id": "1", "action": "backup", "file": "", "user": "admin", "started": backups[0]["created"], "finished": backups[0]["created"],
            "ok": True, "message": tr("utworzono", "created") + f" {backups[0]['file']}",
            "log": [tr("== Baza danych (ekranis)", "== Database (ekranis)"), "== Media",
                    tr("== Kopia poza serwerem (smb)", "== Off-server copy (smb)"), tr("   wysłano", "   sent")]},
           {"id": "2", "action": "test_remote", "file": "", "user": "admin", "started": state["remote_test"]["time"], "finished": state["remote_test"]["time"],
            "ok": True, "message": TEST_OK, "log": []}]
(control / "history.json").write_text(json.dumps(history, ensure_ascii=False), encoding="utf-8")

ids = {
    "group_bud_a": Group.objects.get(name=nm("Budynek A")).pk,
    "group_recepcja": Group.objects.get(name=nm("Recepcja")).pk,
    "playlist_dzienna": Playlist.objects.get(name=nm("Dzienna")).pk,
    "playlist_piatek": Playlist.objects.get(name=nm("Komunikat piątkowy")).pk,
    "device_tv2": str(Device.objects.get(name=nm("Recepcja-TV2")).pk),
    "media_edit": (Media.objects.filter(kind="image").exclude(folder=PRES).order_by("pk").first()).pk,
    "presentation": presentation.pk if presentation else None,
}
Path(os.environ["DEMO_IDS"]).write_text(json.dumps(ids), encoding="utf-8")
print("demo: ok", ids)
'''

DOCUMENTS_DEMO = r'''
import os
from django.utils import timezone
from library.models import Document
def tr(pl, en): return en if os.environ.get("DEMO_LANG") == "en" else pl
folder = tr("Prezentacje", "Presentations")
sales, parking = tr("Wyniki sprzedaży Q3", "Q3 sales results"), tr("Regulamin parkingu", "Parking rules")
Document.objects.create(name=sales, original_name=f"{sales}.pptx", source_path="/tmp/x.pptx",
                        size=4_200_000, mode="video", slide_seconds=10, status="converting", folder=folder)
Document.objects.create(name=parking, original_name=f"{parking}.pdf", source_path="/tmp/y.pdf",
                        size=880_000, mode="slides", slide_seconds=15, status="failed", folder=folder,
                        error=tr("office: kod 1. Plik jest zabezpieczony hasłem.", "office: exit code 1. The file is password-protected."),
                        finished_at=timezone.now())
print("dokumenty: ok")
'''


def free_port(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def manage(env, *args, stdin=None):
    return subprocess.run([sys.executable, "manage.py", *args], cwd=SERVER, env=env, input=stdin, text=True,
                          capture_output=True, check=True, encoding="utf-8").stdout


def ui_texts(lang):
    """Teksty interfejsu do selektorów: polski → wybrany język (z server/locale/<język>/LC_MESSAGES/django.po)."""
    if lang == "pl":
        return {}
    # ekranis/i18n.py ładowany wprost z pliku: import pakietu ekranis wciągnąłby Celery i ustawienia Django
    spec = importlib.util.spec_from_file_location("ekranis_i18n", SERVER / "ekranis" / "i18n.py")
    i18n = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(i18n)
    i18n.compile_dir(LOCALE)  # świeże .mo dla instancji demo (pliki .mo są poza gitem)
    _header, entries = i18n.read_po(LOCALE / lang / "LC_MESSAGES" / "django.po")
    return {e.msgid: e.msgstr for e in entries if e.msgctxt is None and e.msgid_plural is None and e.translated}


def prepare(tmp, assets, lang):
    support = "helpdesk@firma.local, tel. 100" if lang == "pl" else "helpdesk@example.com, ext. 100"
    env = {**os.environ, "EKRANIS_DEBUG": "1", "EKRANIS_SECRET_KEY": secrets.token_urlsafe(40),
           "EKRANIS_ALLOWED_HOSTS": "127.0.0.1,localhost", "EKRANIS_PUBLIC_URL": BASE,
           "EKRANIS_DATABASE_URL": f"sqlite:///{(tmp / 'demo.sqlite3').as_posix()}",
           "EKRANIS_MEDIA_STORE": str(tmp / "media"), "EKRANIS_INCOMING_DIR": str(tmp / "incoming"),
           "EKRANIS_SCREENSHOT_DIR": str(tmp / "screenshots"), "EKRANIS_THUMB_DIR": str(tmp / "thumbs"),
           "EKRANIS_BACKUP_CONTROL_DIR": str(tmp / "backup-control"),
           "EKRANIS_NFS_EXPORTS_FILE": str(tmp / "exports" / "ekranis.exports"),
           "EKRANIS_SUPPORT_CONTACT": support, "EKRANIS_REDIS_URL": "", "EKRANIS_LANGUAGE": lang,
           "DEMO_IDS": str(tmp / "ids.json"), "DEMO_ASSETS": str(assets or ""), "DEMO_LANG": lang,
           "PYTHONIOENCODING": "utf-8"}
    print("== Baza demo"); manage(env, "migrate", "--noinput")
    print(manage(env, "seed_demo", "--lang", lang).strip())
    print(manage(env, "shell", "-c", EXTRA_DEMO).strip().splitlines()[-1])
    return env, json.loads((tmp / "ids.json").read_text(encoding="utf-8"))


HIGHLIGHT_JS = """([els, color]) => {
  const made = [];
  els.forEach(([el, n]) => {
    const r = el.getBoundingClientRect();
    const maxW = document.documentElement.clientWidth;
    const left = Math.max(r.left + scrollX - 5, 2), right = Math.min(r.right + scrollX + 5, maxW - 2);
    const box = document.createElement('div');
    box.className = 'ekr-doc-hl';
    Object.assign(box.style, {position: 'absolute', left: left + 'px', top: (r.top + scrollY - 5) + 'px',
      width: (right - left) + 'px', height: (r.height + 10) + 'px', border: '3px solid ' + color, borderRadius: '10px',
      boxShadow: '0 0 0 3px rgba(224,122,46,.18)', zIndex: 99998, pointerEvents: 'none', boxSizing: 'border-box'});
    document.body.appendChild(box);
    if (n) {
      const b = document.createElement('div');
      b.className = 'ekr-doc-hl';
      b.textContent = n;
      Object.assign(b.style, {position: 'absolute', left: Math.max(left - 13, 4) + 'px', top: Math.max(r.top + scrollY - 18, 4) + 'px',
        width: '28px', height: '28px', borderRadius: '50%', background: color, color: '#fff', font: '700 15px Inter, sans-serif',
        display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 99999, pointerEvents: 'none',
        boxShadow: '0 2px 6px rgba(0,0,0,.25)'});
      document.body.appendChild(b);
    }
  });
}"""


def shots(ids, texts, lang):
    """Lista zrzutów: nazwa, adres, ramki [(selektor, numer)], wycinek, akcje przed zrzutem.
    Teksty interfejsu w selektorach przez _() (tłumaczenie z texts), dane wpisywane w formularze przez tr()."""
    g = ids

    def _(text):
        if text not in texts and lang != "pl":
            print(f"   UWAGA: brak tłumaczenia „{text}” ({lang})")
        return texts.get(text, text)

    def tr(pl, en):
        return en if lang == "en" else pl

    return [
        dict(name="logowanie", url="/panel/logowanie/", anon=True, clip=".login", clip2=".login-credit", pad=48),
        dict(name="pulpit", url="/panel/", hl=[("nav.side", 1), ("section:has(#ekrany-h)", 2),
                                                ("a.nav[href='/panel/pomoc/']", 3)]),
        dict(name="biblioteka-wgrywanie", url="/panel/media/", clip="[data-dropzone]", pad=24,
             hl=[("label:has(input[name=folder])", 1), ("label:has(input[name=playlist])", 2),
                 ("label.btn.primary", 3)]),
        dict(name="biblioteka-siatka", url="/panel/media/", hl=[("section:has(#fold-h)", 1),
             (".toolbar .chips", 2), ("article.mcard button.mthumb >> nth=0", 3)]),
        dict(name="biblioteka-podglad", url="/panel/media/?rodzaj=video",
             actions=[("click", "article.mcard button.mthumb >> nth=0"), ("wait", 1500)]),
        dict(name="material-edycja", url=f"/panel/media/{g['media_edit']}/", full=True,
             hl=[("div.field:has(#id_name)", 1), ("div.field:has(#id_valid_from)", 2),
                 ("div.field:has(#id_valid_to)", 2), (f"button:has-text('{_('Zapisz')}')", 3)]),
        dict(name="prezentacje-ustawienia", url="/panel/media/", clip="[data-dropzone]", pad=24,
             hl=[("label:has(select[name=doc_mode])", 1), ("label:has(input[name=slide_seconds])", 2)]),
        dict(name="prezentacje-konwersja", url="/panel/media/", prepare=DOCUMENTS_DEMO,
             clip="article.mcard >> nth=0", clip2="article.mcard >> nth=1", pad=16),
        *([dict(name="prezentacje-zmiana", url=f"/panel/media/{g['presentation']}/", full=True,
                clip="section:has(#src-h)", pad=12,
                hl=[("label:has(select[name=doc_mode])", 1), ("label:has(input[name=slide_seconds])", 2),
                    (f"button:has-text('{_('Konwertuj ponownie')}')", 3)])] if g["presentation"] else []),
        dict(name="playlisty-nowa", url="/panel/playlisty/", hl=[("section:has(#nowa-h)", 1), ("section:has(#pl-h)", 2)]),
        dict(name="playlisty-edytor", url=f"/panel/playlisty/{g['playlist_dzienna']}/", full=True,
             hl=[("#editor .items", 1), ("#editor .item >> nth=2 >> .inline >> nth=0", 2),
                 ("#editor .dur-input >> nth=0", 3),
                 ("#library", 4)]),
        dict(name="harmonogram-kalendarz", url=f"/panel/harmonogram/?cel=g{g['group_recepcja']}",
             hl=[(".toolbar select >> nth=0", 1), (".calgrid", 2), (f"a.btn:has-text('{_('Nowy wpis')}')", 3)]),
        dict(name="harmonogram-wpis",
             url=f"/panel/harmonogram/nowy/?cel=g{g['group_recepcja']}&playlista={g['playlist_piatek']}", full=True),
        dict(name="urzadzenia-lista", url="/panel/urzadzenia/",
             actions=[("click", "input[data-row-check] >> nth=0"), ("click", "input[data-row-check] >> nth=1")],
             hl=[(".toolbar >> nth=0", 1), ("tbody tr >> nth=0 >> .pill", 2),
                 (f"button:has-text('{_('Przeładuj playlistę')}') >> xpath=..", 3)]),
        dict(name="urzadzenie-szczegoly", url=f"/panel/urzadzenia/{g['device_tv2']}/", height=1100,
             hl=[(".top .actions >> nth=0", 1), (".tabs", 2), (f"section:has(h2:has-text('{_('Na ekranie teraz')}'))", 3),
                 (f"section:has(h2:has-text('{_('Stan urządzenia')}'))", 4)]),
        dict(name="urzadzenie-ustawienia", url=f"/panel/urzadzenia/{g['device_tv2']}/?tab=ustawienia",
             clip=f"section:has(h2:has-text('{_('Ustawienia urządzenia')}'))", pad=16),
        dict(name="dodaj-krok1", url="/panel/urzadzenia/dodaj/?krok=1",
             actions=[("fill", "#id_name", tr("Hol C — TV2", "Lobby C — TV2"))],
             hl=[("div.field:has(#id_name)", 1), ("div.field:has(#id_group)", 2), ("div.field:has(#id_ttl_days)", 3),
                 ("div.field:has(input[name=rotation])", 4)]),
        dict(name="dodaj-krok2", url=None, actions=[("click", f"button:has-text('{_('Wygeneruj plik rejestracyjny')}')"),
                                                    ("wait", 800)],
             hl=[(f"a:has-text('{_('Pobierz skrypt')}')", 1), (f"text={_('Dalej: instalacja')}", 2)]),
        dict(name="dodaj-krok3", url=None, actions=[("click", f"text={_('Dalej: instalacja')}"), ("wait", 800)], full=True),
        dict(name="dodaj-krok4", url=None, actions=[("click", f"text={_('Dalej: czekaj na połączenie')}"), ("wait", 800)]),
        dict(name="dodaj-wiele", url="/panel/urzadzenia/dodaj/?tryb=csv"),
        dict(name="grupy", url=f"/panel/grupy/{g['group_bud_a']}/", full=True,
             hl=[(f"section:has(h2:has-text('{_('Struktura')}'))", 1),
                 (f"section:has(h2:has-text('{_('Treści przypisane do grupy')}'))", 2),
                 (f"form:has(label:has-text('{_('Przypisz ekrany do grupy')}'))", 3)]),
        dict(name="godziny-pracy", url=f"/panel/grupy/{g['group_bud_a']}/", full=True,
             clip="section:has(#godziny-h)", pad=12,
             hl=[("section:has(#godziny-h) table", 1), ("section:has(#godziny-h) .days", 2),
                 ("section:has(#godziny-h) div.field:has(input[data-timepick]) >> nth=0", 3),
                 ("section:has(#godziny-h) div.field:has(input[data-timepick]) >> nth=1", 3),
                 (f"section:has(#godziny-h) button:has-text('{_('Dodaj okno')}')", 4)]),
        dict(name="alerty", url="/panel/alerty/",
             hl=[(".tabs a >> nth=0", 1), (".tabs a >> nth=1", 2), (".tabs a >> nth=2", 3)]),
        dict(name="poczta", url="/panel/ustawienia/?sekcja=poczta", full=True, clip=".col-main", pad=8),
        dict(name="kopie-stan", url="/panel/ustawienia/?sekcja=kopie", full=True, clip=".col-main", pad=8,
             hl=[("#backup-status > section >> nth=0 >> dl.kv", 1), (f"button:has-text('{_('Zrób kopię teraz')}')", 2),
                 (f"section:has(h2:has-text('{_('Dostępne kopie')}'))", 3),
                 (f"section:has(h2:has-text('{_('Historia operacji')}'))", 4)]),
        dict(name="kopie-nas", url="/panel/ustawienia/?sekcja=kopie", full=True, clip="section:has(#nas-h)", pad=12),
        dict(name="uzytkownicy", url="/panel/ustawienia/?sekcja=uzytkownicy", full=True, clip=".col-main", pad=8),
        dict(name="dziennik", url="/panel/dziennik/"),
        dict(name="pomoc-kafle", url="/panel/pomoc/", hl=[(".help-tiles >> nth=0", 1), (".top .search", 2)]),
        # README: całe widoki, bez ramek i numerów
        dict(name="pulpit", readme=True, url="/panel/"),
        dict(name="biblioteka", readme=True, url="/panel/media/"),
        dict(name="playlista", readme=True, url=f"/panel/playlisty/{g['playlist_dzienna']}/"),
        dict(name="harmonogram", readme=True, url=f"/panel/harmonogram/?cel=g{g['group_recepcja']}"),
        dict(name="urzadzenie", readme=True, url=f"/panel/urzadzenia/{g['device_tv2']}/"),
    ]


REVIEW = ["/panel/pomoc/", "/panel/pomoc/biblioteka/", "/panel/pomoc/harmonogram/", "/panel/pomoc/kopie-zapasowe/"]


def run_shots(env, ids, only, review=None, lang="pl"):
    from playwright.sync_api import sync_playwright

    out = OUT if lang == "pl" else OUT / lang
    readme_out = README_OUT if lang == "pl" else README_OUT / lang
    out.mkdir(parents=True, exist_ok=True)
    readme_out.mkdir(parents=True, exist_ok=True)
    texts = ui_texts(lang)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        ctx_args = dict(viewport={"width": 1440, "height": 900}, locale={"pl": "pl-PL", "en": "en-US"}[lang],
                        device_scale_factor=1)
        anon = browser.new_context(**ctx_args)
        ctx = browser.new_context(**ctx_args)
        page = ctx.new_page()
        page.goto(BASE + "/panel/logowanie/")
        page.fill("#id_username", ADMIN[0]); page.fill("#id_password", ADMIN[1])
        page.click("button[type=submit]"); page.wait_for_url(BASE + "/panel/")
        anon_page = anon.new_page()
        for shot in shots(ids, texts, lang):
            key = f"readme-{shot['name']}" if shot.get("readme") else shot["name"]
            if only and key not in only and not (shot["url"] is None and only & {"dodaj-krok1"}):
                continue
            pg = anon_page if shot.get("anon") else page
            if shot.get("prepare"):
                manage(env, "shell", "-c", shot["prepare"])
            pg.set_viewport_size({"width": 1440, "height": shot.get("height", 900)})
            if shot["url"]:
                pg.goto(BASE + shot["url"]); pg.wait_for_load_state("networkidle")
            for action in shot.get("actions", []):
                if action[0] == "click":
                    pg.locator(action[1]).first.click(); pg.wait_for_load_state("networkidle")
                elif action[0] == "fill":
                    pg.locator(action[1]).fill(action[2])
                elif action[0] == "wait":
                    pg.wait_for_timeout(action[1])
            if shot.get("full"):
                # Całą stronę fotografujemy jednym ekranem: przyklejone menu (100vh) ma wtedy pełną wysokość.
                height = pg.evaluate("document.documentElement.scrollHeight")
                pg.set_viewport_size({"width": 1440, "height": height})
                pg.wait_for_timeout(200)
            pg.evaluate("document.querySelectorAll('.ekr-doc-hl').forEach(e => e.remove())")
            pg.evaluate("document.activeElement && document.activeElement.blur()")
            marks = []
            for selector, number in shot.get("hl", []):
                loc = pg.locator(selector).first
                if loc.count():
                    marks.append((loc.element_handle(), number))
                else:
                    print(f"   UWAGA {shot['name']}: nie znaleziono {selector}")
            if marks:
                pg.evaluate(HIGHLIGHT_JS, [[[m[0], m[1]] for m in marks], ORANGE])
            target = (readme_out if shot.get("readme") else out) / f"{shot['name']}.png"
            kwargs = {"path": str(target)}
            if shot.get("clip"):
                boxes = [pg.locator(shot["clip"]).first.bounding_box()]
                if shot.get("clip2"):
                    boxes.append(pg.locator(shot["clip2"]).first.bounding_box())
                scroll = [0, 0]
                pad = shot.get("pad", 12) + 20  # zapas na numer kroku
                x1 = min(b["x"] for b in boxes) - pad; y1 = min(b["y"] for b in boxes) - pad
                x2 = max(b["x"] + b["width"] for b in boxes) + pad; y2 = max(b["y"] + b["height"] for b in boxes) + pad
                kwargs["clip"] = {"x": max(x1 + scroll[0], 0), "y": max(y1 + scroll[1], 0), "width": x2 - x1, "height": y2 - y1}
            pg.screenshot(**kwargs)
            shrink(target)
            print(f"   {target.name}: {Image.open(target).size[0]}×{Image.open(target).size[1]}, "
                  f"{target.stat().st_size // 1024} KB")
        if review:
            review.mkdir(parents=True, exist_ok=True)
            for url in REVIEW:  # kontrola wyglądu stron pomocy (nie trafia do dokumentacji)
                page.set_viewport_size({"width": 1440, "height": 900})
                page.goto(BASE + url); page.wait_for_load_state("networkidle")
                height = page.evaluate("document.documentElement.scrollHeight")
                page.set_viewport_size({"width": 1440, "height": min(height, 12000)})
                page.wait_for_timeout(300)
                name = url.strip("/").replace("/", "-") or "pomoc"
                page.screenshot(path=str(review / f"{name}.png"))
                print(f"   kontrola: {review / (name + '.png')}")
        browser.close()


def shrink(path):
    """PNG z paletą 256 kolorów: kilka razy mniejszy, a interfejs wygląda tak samo."""
    img = Image.open(path).convert("RGB")
    img.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.FLOYDSTEINBERG).save(path, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--assets", type=Path)
    parser.add_argument("--only", default="")
    parser.add_argument("--review", type=Path, help="katalog na zrzuty stron pomocy do kontroli wyglądu")
    parser.add_argument("--lang", choices=["pl", "en"], default="pl",
                        help="język panelu i danych demo (en: zrzuty do help/en/ i docs/zrzuty/en/)")
    args = parser.parse_args()
    if not free_port(PORT):
        sys.exit(f"Port {PORT} jest zajęty.")
    tmp = Path(tempfile.mkdtemp(prefix="ekranis-docs-"))
    server = None
    try:
        env, ids = prepare(tmp, args.assets, args.lang)
        server = subprocess.Popen([sys.executable, "manage.py", "runserver", f"127.0.0.1:{PORT}", "--noreload"],
                                  cwd=SERVER, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            try:
                urllib.request.urlopen(BASE + "/panel/logowanie/", timeout=2)
                break
            except OSError:
                time.sleep(0.5)
        print("== Zrzuty")
        run_shots(env, ids, set(filter(None, args.only.split(","))), args.review, args.lang)
    finally:
        if server:
            server.terminate(); server.wait(10)
        shutil.rmtree(tmp, ignore_errors=True)
        print("== Instancja demo zatrzymana i usunięta")


if __name__ == "__main__":
    main()
