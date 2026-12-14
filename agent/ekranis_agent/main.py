# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Pętla agenta: raport → manifest → synchronizacja → odtwarzanie.

Manifest „pending” to najnowszy pobrany z serwera. Staje się „active”
(tym, co gra) dopiero, gdy wszystkie jego pliki są w cache. Oba są
zapisywane na dysku, więc po restarcie Pi gra od razu, także bez sieci.
"""

import argparse
import json
import logging
import os
import random
import subprocess
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from . import __version__, i18n, sysinfo
from .client import ApiClient, ApiError
from .config import load_config
from .display import Display
from .i18n import _
from .identity import ensure_identity, find_enroll_file, forget_identity, load_identity
from .player import MpvError, Player, PlayerUnavailable, item_options
from .scheduler import select
from .sync import Syncer

log = logging.getLogger("ekranis_agent")

# Polecenie „Wycofaj ekran”: dokładnie ta linia jest dozwolona w sudoers (install/setup.sh).
RETIRE_COMMAND = ["/usr/bin/systemd-run", "--unit", "ekranis-uninstall", "--collect",
                  "/opt/ekranis-agent/install/uninstall.sh", "--from-agent"]
# Polecenie „Aktualizuj agenta”: też osobna jednostka, bo aktualizacja paczki restartuje agenta.
UPDATE_COMMAND = ["/usr/bin/systemd-run", "--unit", "ekranis-update", "--collect",
                  "/opt/ekranis-agent/install/update-agent.sh"]


def unregister(cfg):
    """Zgłasza serwerowi wycofanie urządzenia (ekranis-uninstall). Zwraca kod wyjścia."""
    identity = load_identity(cfg)
    if identity is None:
        print(_("Urządzenie nie jest zarejestrowane: nie ma czego zgłaszać."))
        return 0
    client = ApiClient(identity["server"], token=identity["device_secret"], ca_file=cfg["ca_file"],
                       timeout=cfg["http_timeout"])
    try:
        client.post_json("/api/v1/devices/me/unregister", {})
    except ApiError as exc:
        if exc.status == 401:
            print(_("Serwer już nie zna tego urządzenia (usunięte albo zablokowane w panelu)."))
            return 0
        print(_("Serwer odrzucił wyrejestrowanie: %s") % exc)
        return 1
    except OSError as exc:
        print(_("Brak połączenia z serwerem %s: %s") % (identity["server"], exc))
        return 1
    print(_("Wyrejestrowano z %s: ekran zniknął z panelu.") % identity["server"])
    return 0


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


class Agent:
    def __init__(self, cfg, identity):
        self.cfg = cfg
        self.identity = identity
        self.client = ApiClient(identity["server"], token=identity["device_secret"],
                                ca_file=cfg["ca_file"], timeout=cfg["http_timeout"])
        self.data_dir = Path(cfg["data_dir"])
        self.data_dir.mkdir(parents=True, exist_ok=True)
        Path(cfg["cache_dir"]).mkdir(parents=True, exist_ok=True)
        self.syncer = Syncer(cfg["cache_dir"], self.client)
        self.player = Player(cfg["mpv_socket"], enabled=cfg["player_enabled"])
        display_file = self.data_dir / "display.json"
        self.display = Display(cfg, (lambda: load_json(display_file), lambda data: save_json(display_file, data)))
        self.display_on = True

        self.lock = threading.Lock()
        self.active = load_json(self.data_dir / "manifest_active.json")
        self.pending = load_json(self.data_dir / "manifest_pending.json") or self.active
        self.sync_due = time.monotonic() if self._pending_differs() else None
        self.sync_thread = None
        self.last_sync = {}
        self.status = "unknown"
        self.heartbeat_interval = int(cfg["heartbeat_interval"])
        self.next_heartbeat = 0.0
        self.needs_reenroll = False
        self.current_entry = None
        self._last_player_error = None
        self._last_screenshot_error = None
        self.next_screenshot = time.monotonic() + float(cfg.get("screenshot_first_after", 60))

    def _pending_differs(self):
        return bool(self.pending) and (not self.active or self.pending["version"] != self.active["version"])

    # --- pętla ---------------------------------------------------------------

    def run(self, once=False):
        log.info(_("Agent %s startuje jako „%s”"), __version__, self.identity.get("name"))
        while not self.needs_reenroll:
            now = time.monotonic()
            if now >= self.next_heartbeat:
                self.heartbeat()
                self.next_heartbeat = now + self.heartbeat_interval
            if once and self.sync_due is not None:
                self.sync_due = now  # tryb testowy: bez losowego opóźnienia
            self.maybe_start_sync()
            if once:
                if self.sync_thread:
                    self.sync_thread.join()
                self.update_display()
                self.update_player()
                return
            self.update_display()
            self.update_player()
            self.maybe_screenshot()
            time.sleep(self.cfg["tick_seconds"])

    # --- raport --------------------------------------------------------------

    def heartbeat(self):
        payload = {
            "agent_version": __version__,
            "manifest_version": (self.active or {}).get("version", ""),
            "pending_version": (self.pending or {}).get("version", ""),
            # Wygaszony ekran ma celowo zatrzymany odtwarzacz: to nie awaria.
            "playback": self.player.status() if self.display_on else {"state": "display_off"},
            "display": self.display.report(),
            "playing": ({"entry_id": self.current_entry.get("id"), "playlist": self.current_entry.get("playlist")}
                        if self.current_entry else None),
            "sync": self.last_sync,
            "system": sysinfo.collect(self.cfg["cache_dir"], services=[self.cfg["player_service"]]),
        }
        try:
            response = self.client.post_json("/api/v1/devices/me/heartbeat", payload)
        except ApiError as exc:
            if exc.status == 401:
                log.error(_("Serwer nie rozpoznaje urządzenia (401)."))
                if find_enroll_file(self.cfg):
                    log.warning(_("Jest nowy plik enroll; rejestruję urządzenie ponownie."))
                    forget_identity(self.cfg)
                    self.needs_reenroll = True
            else:
                log.warning(_("Raport odrzucony: %s"), exc)
            return
        except OSError as exc:
            log.warning(_("Brak połączenia z serwerem: %s"), exc)
            return

        i18n.server_language(response.get("language"))
        if response.get("status") != self.status:
            log.info(_("Status urządzenia: %s"), response.get("status"))
        self.status = response.get("status")
        self.heartbeat_interval = int(response.get("heartbeat_interval") or self.heartbeat_interval)
        version = response.get("manifest_version")
        if self.status == "active" and version and version != (self.pending or {}).get("version"):
            self.fetch_manifest()
        for command in response.get("commands", []):
            self.execute(command)

    def fetch_manifest(self, immediate=False):
        try:
            status, manifest, _etag = self.client.get_manifest()
        except (ApiError, OSError) as exc:
            log.warning(_("Nie udało się pobrać manifestu: %s"), exc)
            return
        if status != 200 or not manifest:
            return
        with self.lock:
            self.pending = manifest
        save_json(self.data_dir / "manifest_pending.json", manifest)
        delay = 0 if immediate or not self.active else random.uniform(0, self.cfg["download_jitter_seconds"])
        self.sync_due = time.monotonic() + delay
        log.info(_("Nowy manifest %s; synchronizacja za %.0f s"), manifest["version"], delay)

    # --- synchronizacja ------------------------------------------------------

    def maybe_start_sync(self):
        if self.sync_due is None or time.monotonic() < self.sync_due:
            return
        if self.sync_thread and self.sync_thread.is_alive():
            return
        self.sync_due = None
        manifest = self.pending
        self.sync_thread = threading.Thread(target=self._sync, args=(manifest,), name="sync", daemon=True)
        self.sync_thread.start()

    def _sync(self, manifest):
        result = self.syncer.sync(manifest)
        self.last_sync = {
            "version": manifest["version"],
            "complete": result.complete,
            "downloaded": result.downloaded,
            "missing": len(result.missing),
            "sources": result.sources,
            "errors": result.errors[-5:],
            "at": time.time(),
        }
        if not result.complete:
            log.warning(_("Synchronizacja niepełna (brakujące pliki: %d); ponowię."), len(result.missing))
            self.sync_due = time.monotonic() + self.cfg["sync_retry_seconds"]
            return
        with self.lock:
            if self.pending and self.pending["version"] == manifest["version"]:
                self.active = manifest
        save_json(self.data_dir / "manifest_active.json", manifest)
        log.info(_("Manifest %s gotowy (pobrane pliki: %d)"), manifest["version"], result.downloaded)
        try:
            self.syncer.cleanup([self.active, self.pending], self.cfg["cache_retention_days"])
        except OSError as exc:
            log.warning(_("Sprzątanie cache: %s"), exc)

    # --- odtwarzanie ---------------------------------------------------------

    def current_entries(self):
        with self.lock:
            manifest = self.active
        if not manifest:
            self.current_entry = None
            return None, 0
        entry, items = select(manifest, datetime.now())
        self.current_entry = entry
        entries = [(str(self.syncer.path_for(i["file"])), item_options(i)) for i in items if self.syncer.is_present(i)]
        return entries, int(manifest.get("rotation", 0))

    def update_display(self):
        with self.lock:
            manifest = self.active
        was_on = self.display_on
        self.display_on = self.display.update(manifest, datetime.now())
        if self.display_on and not was_on:
            self.player.reset()  # odtwarzacz wstał od nowa: wczytaj playlistę

    def update_player(self):
        if not self.display_on:
            return
        entries, rotation = self.current_entries()
        if entries is None or not self.player.enabled:
            return
        try:
            if self.player.apply(entries, rotation, force=self.player.needs_reapply()):
                log.info(_("Odtwarzam playlistę (pozycji: %d)"), len(entries))
            self._last_player_error = None
        except (PlayerUnavailable, MpvError, OSError) as exc:
            if str(exc) != self._last_player_error:
                log.warning(_("Odtwarzacz: %s"), exc)
                self._last_player_error = str(exc)

    # --- zrzuty ekranu --------------------------------------------------------

    def take_screenshot(self):
        """Zrzut przez mpv i wysyłka na serwer. Zwraca odpowiedź serwera (jasność)."""
        path = self.data_dir / "screenshot.jpg"
        path.unlink(missing_ok=True)
        self.player.screenshot(str(path))
        deadline = time.monotonic() + 5
        while not (path.exists() and path.stat().st_size > 0):
            if time.monotonic() > deadline:
                raise OSError(_("mpv nie zapisał zrzutu ekranu"))
            time.sleep(0.1)
        return self.client.post_binary("/api/v1/devices/me/screenshot", path.read_bytes(), "image/jpeg")

    def maybe_screenshot(self):
        interval = float(self.cfg.get("screenshot_interval") or 0)
        if not interval or self.status != "active" or not self.display_on or time.monotonic() < self.next_screenshot:
            return
        self.next_screenshot = time.monotonic() + interval
        try:
            self.take_screenshot()
            self._last_screenshot_error = None
        except (PlayerUnavailable, MpvError, ApiError, OSError) as exc:
            # Np. odtwarzacz jeszcze nic nie gra (tuż po starcie): ponów wcześniej niż za pełny interwał.
            retry = float(self.cfg.get("screenshot_retry") or 120)
            self.next_screenshot = time.monotonic() + min(interval, retry)
            if str(exc) != self._last_screenshot_error:
                log.warning(_("Zrzut ekranu: %s (ponowię za %d s)"), exc, min(interval, retry))
                self._last_screenshot_error = str(exc)

    # --- polecenia -----------------------------------------------------------

    def _systemctl(self, *args):
        subprocess.run(["sudo", "-n", "systemctl", *args], check=True, timeout=60)

    def execute(self, command):
        kind, command_id = command.get("kind"), command.get("id")
        log.info(_("Polecenie z serwera: %s"), kind)
        ok, result = True, {}
        try:
            if kind == "reload":
                self.player.reset()
                self.update_player()
            elif kind == "sync":
                self.fetch_manifest(immediate=True)
                self.sync_due = time.monotonic()
            elif kind == "screenshot":
                result = self.take_screenshot()
            elif kind == "restart_player":
                self._systemctl("restart", self.cfg["player_service"])
                self.player.reset()
            elif kind in ("display_off", "display_on"):
                with self.lock:
                    manifest = self.active
                self.display.set_override("off" if kind == "display_off" else "on", manifest, datetime.now())
                self.update_display()
                result = self.display.report()
                ok = (result["state"] == "on") == (kind == "display_on")
            elif kind == "reboot":
                self._report(command_id, True, {"note": _("restart za chwilę")})
                self._systemctl("reboot")
                return
            elif kind == "retire":
                # Osobna jednostka systemd: odinstalowanie zatrzyma agenta, więc nie może być jego procesem.
                # Skrypt sam wyrejestruje urządzenie (po chwili, żeby ten wynik zdążył dojść do serwera).
                subprocess.run(["sudo", "-n", *RETIRE_COMMAND], check=True, timeout=60)
                result = {"note": _("odinstalowuję agenta i wyrejestrowuję ekran")}
            elif kind == "update_agent":
                # Nowa wersja zgłosi się sama po restarcie agenta (wersja w raporcie i na liście ekranów).
                subprocess.run(["sudo", "-n", *UPDATE_COMMAND], check=True, timeout=60)
                result = {"note": _("aktualizuję agenta %s z repozytorium serwera") % __version__}
            else:
                ok, result = False, {"error": _("nieobsługiwane polecenie %r") % (kind,)}
        except Exception as exc:  # noqa: BLE001 - wynik trafia do panelu
            ok, result = False, {"error": str(exc)}
        self._report(command_id, ok, result)

    def _report(self, command_id, ok, result):
        try:
            self.client.post_command_result(command_id, ok, result)
        except (ApiError, OSError) as exc:
            log.warning(_("Nie wysłano wyniku polecenia %s: %s"), command_id, exc)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="ekranis-agent")
    parser.add_argument("--config", help=_("ścieżka do agent.json"))
    parser.add_argument("--once", action="store_true", help=_("jeden cykl: raport, synchronizacja, odtwarzanie"))
    parser.add_argument("--unregister", action="store_true",
                        help=_("zgłoś serwerowi wycofanie urządzenia (używa ekranis-uninstall)"))
    args = parser.parse_args(argv)

    cfg = load_config(args.config)
    i18n.configure(cfg)
    if args.unregister:
        return unregister(cfg)
    logging.basicConfig(level=cfg["log_level"], format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    while True:
        identity = None
        while identity is None:
            try:
                identity = ensure_identity(cfg)
            except (ApiError, OSError, ValueError, KeyError) as exc:
                log.error(_("Rejestracja nieudana: %s"), exc)
            if identity is None:
                if args.once:
                    log.error(_("Brak tożsamości i pliku enroll (szukam: %s)"), ", ".join(cfg["enroll_files"]))
                    return 1
                time.sleep(30)
        agent = Agent(cfg, identity)
        agent.run(once=args.once)
        if args.once or not agent.needs_reenroll:
            return 0
