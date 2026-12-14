# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Sterowanie mpv przez gniazdo IPC (JSON). mpv działa jako osobna usługa
ekranis-player z --idle, więc restart agenta nie przerywa odtwarzania."""

import json
import os
import re
import socket

from .i18n import _

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


class PlayerUnavailable(Exception):
    pass


class MpvError(Exception):
    pass


class MpvIPC:
    def __init__(self, path, timeout=5.0):
        self.path = path
        self.timeout = timeout
        self._request_id = 0

    def call(self, *args):
        if not hasattr(socket, "AF_UNIX"):
            raise PlayerUnavailable(_("Brak gniazd UNIX na tym systemie."))
        self._request_id += 1
        rid = self._request_id
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(self.timeout)
                sock.connect(self.path)
                sock.sendall((json.dumps({"command": list(args), "request_id": rid}) + "\n").encode("utf-8"))
                buffer = b""
                while True:
                    chunk = sock.recv(65536)
                    if not chunk:
                        raise MpvError(_("mpv zamknął połączenie"))
                    buffer += chunk
                    while b"\n" in buffer:
                        line, buffer = buffer.split(b"\n", 1)
                        if not line.strip():
                            continue
                        message = json.loads(line)
                        if message.get("request_id") != rid:
                            continue  # zdarzenia mpv
                        if message.get("error") != "success":
                            raise MpvError(f"{args[0]}: {message.get('error')}")
                        return message.get("data")
        except (FileNotFoundError, ConnectionRefusedError) as exc:
            raise PlayerUnavailable(_("mpv nie nasłuchuje na %s") % self.path) from exc

    def get(self, name):
        return self.call("get_property", name)

    def set(self, name, value):
        return self.call("set_property", name, value)


def item_options(item):
    if item.get("kind") == "image" and item.get("duration"):
        return f"image-display-duration={int(item['duration'])}"
    return ""


class Player:
    def __init__(self, socket_path, enabled=True):
        self.enabled = enabled
        self.ipc = MpvIPC(socket_path)
        self._signature = None
        self._version = None
        self._last_pos = None

    def available(self):
        return self.enabled and os.path.exists(self.ipc.path)

    def reset(self):
        self._signature = None

    def _mpv_version(self):
        if self._version is None:
            raw = str(self.ipc.get("mpv-version") or "")
            match = re.search(r"(\d+)\.(\d+)", raw)
            self._version = (int(match.group(1)), int(match.group(2))) if match else (0, 0)
        return self._version

    def _loadfile(self, path, mode, options):
        args = ["loadfile", path, mode]
        if options:
            # mpv 0.38 dodało argument `index` przed opcjami.
            args += [-1, options] if self._mpv_version() >= (0, 38) else [options]
        self.ipc.call(*args)

    def apply(self, entries, rotation=0, force=False):
        """entries: lista (ścieżka, opcje). Zwraca True, jeśli playlista została podmieniona."""
        if not self.enabled:
            return False
        signature = (tuple(entries), int(rotation))
        if signature == self._signature and not force:
            return False
        self.ipc.set("video-rotate", int(rotation))
        self.ipc.set("loop-playlist", "inf")
        if not entries:
            self.ipc.call("stop")
        # mpv działa z --reset-on-next-file=all: ustawienia globalne wracają przy każdym pliku do wartości
        # zapamiętanej przy starcie, więc obrót (jak czas obrazu) idzie jako opcja każdej pozycji, także 0.
        rotate = f"video-rotate={int(rotation)}"
        for index, (path, options) in enumerate(entries):
            per_file = ",".join(o for o in (options, rotate) if o)
            self._loadfile(path, "replace" if index == 0 else "append", per_file)
        self._signature = signature
        return True

    def screenshot(self, path):
        """Zrzut tego, co jest na ekranie, do pliku JPEG. Tryb „window” = obraz po obrocie i skalowaniu;
        gdy wyjście wideo go nie obsługuje, „video” = sama klatka filmu."""
        if not self.enabled:
            raise PlayerUnavailable(_("odtwarzacz wyłączony w konfiguracji"))
        self.ipc.set("screenshot-format", "jpg")
        self.ipc.set("screenshot-jpeg-quality", 80)
        try:
            self.ipc.call("screenshot-to-file", path, "window")
        except MpvError:
            self.ipc.call("screenshot-to-file", path, "video")

    def needs_reapply(self):
        """mpv po restarcie usługi jest bezczynny, a my mamy coś do grania."""
        if not self.enabled or not self._signature or not self._signature[0]:
            return False
        try:
            return bool(self.ipc.get("idle-active"))
        except (PlayerUnavailable, MpvError, OSError):
            return False

    def _optional(self, name):
        try:
            return self.ipc.get(name)
        except MpvError:
            return None

    def status(self):
        if not self.enabled:
            return {"state": "disabled"}
        try:
            idle = bool(self.ipc.get("idle-active"))
        except (PlayerUnavailable, MpvError, OSError) as exc:
            return {"state": "unavailable", "error": str(exc)}
        # Przy obrazach i na chwilę między plikami mpv nie ma time-pos (a czasem path):
        # to zwykły stan, nie awaria odtwarzacza.
        path = self._optional("path")
        pos = self._optional("time-pos")
        advancing = None
        # Obraz: mpv (0.40) podaje pozycję 0.0, a ten sam obraz w kolejnym obiegu playlisty miał tę samą ścieżkę
        # i pozycję, więc wyglądał jak zamrożony film. Dla obrazów czas nic nie mówi: zostaje None („nie wiadomo”).
        image = bool(path) and os.path.splitext(path)[1].lower() in IMAGE_EXTENSIONS
        if pos is not None and self._last_pos is not None and not image:
            advancing = pos != self._last_pos[1] or path != self._last_pos[0]
        self._last_pos = (path, pos)
        return {
            "state": "idle" if idle else "playing",
            "file": os.path.basename(path) if path else None,
            "position": pos,
            "position_advancing": advancing,
        }
