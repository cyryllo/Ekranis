# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Klient HTTP(S) do serwera ekranis; tylko biblioteka standardowa."""

import json
import os
import ssl
import urllib.error
import urllib.request

from . import __version__


class ApiError(Exception):
    def __init__(self, status, body=""):
        super().__init__(f"HTTP {status}: {body[:200]}")
        self.status = status
        self.body = body


def _read_error(err):
    try:
        return err.read().decode("utf-8", "replace")
    except Exception:  # noqa: BLE001 - treść błędu jest tylko informacyjna
        return ""
    finally:
        err.close()


class ApiClient:
    def __init__(self, server, token=None, ca_file=None, timeout=30):
        self.server = server.rstrip("/")
        self.token = token
        self.timeout = timeout
        # Systemowe urzędy (certyfikat z reverse proxy: publiczny albo firmowy) i dodatkowo wewnętrzne CA z pliku
        # rejestracyjnego (wbudowany nginx z make-certs.sh). Zmiana certyfikatu serwera nie odcina ekranów.
        self._ctx = ssl.create_default_context()
        if ca_file and os.path.exists(ca_file):
            self._ctx.load_verify_locations(cafile=ca_file)

    def _url(self, path):
        return path if path.startswith(("http://", "https://")) else self.server + path

    def _open(self, method, url, body=None, headers=None):
        hdrs = {"Accept": "application/json", "User-Agent": f"ekranis-agent/{__version__}"}
        # Token wysyłamy tylko do własnego serwera, nigdy pod obcy adres z manifestu.
        if self.token and url.startswith(self.server + "/"):
            hdrs["Authorization"] = f"Bearer {self.token}"
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        hdrs.update(headers or {})
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        ctx = self._ctx if url.startswith("https://") else None
        return urllib.request.urlopen(req, timeout=self.timeout, context=ctx)

    def post_json(self, path, body):
        try:
            with self._open("POST", self._url(path), body) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raise ApiError(err.code, _read_error(err)) from None

    def post_binary(self, path, data, content_type):
        """Wysyła surowe dane (np. zrzut ekranu JPEG) i zwraca odpowiedź JSON."""
        url = self._url(path)
        hdrs = {"Accept": "application/json", "User-Agent": f"ekranis-agent/{__version__}",
                "Content-Type": content_type}
        if self.token and url.startswith(self.server + "/"):
            hdrs["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(url, data=data, headers=hdrs, method="POST")
        ctx = self._ctx if url.startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=ctx) as resp:
                raw = resp.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            raise ApiError(err.code, _read_error(err)) from None

    def get_manifest(self, etag=None):
        """Zwraca (status, manifest|None, etag)."""
        headers = {"If-None-Match": etag} if etag else {}
        try:
            with self._open("GET", self._url("/api/v1/devices/me/manifest"), headers=headers) as resp:
                return resp.status, json.loads(resp.read()), resp.headers.get("ETag")
        except urllib.error.HTTPError as err:
            if err.code == 304:
                return 304, None, etag
            raise ApiError(err.code, _read_error(err)) from None

    def post_command_result(self, command_id, ok, result=None):
        return self.post_json(f"/api/v1/devices/me/commands/{int(command_id)}/result", {"ok": ok, "result": result or {}})

    def download(self, url, part_path, chunk_size=1 << 20):
        """Pobiera do pliku .part; wznawia, jeśli plik częściowy już istnieje."""
        existing = os.path.getsize(part_path) if os.path.exists(part_path) else 0
        headers = {"Accept": "*/*"}
        if existing:
            headers["Range"] = f"bytes={existing}-"
        try:
            resp = self._open("GET", self._url(url), headers=headers)
        except urllib.error.HTTPError as err:
            if err.code == 416 and existing:
                os.unlink(part_path)  # plik częściowy nie pasuje do serwera; następnym razem od zera
            raise ApiError(err.code, _read_error(err)) from None
        with resp:
            mode = "ab" if existing and resp.status == 206 else "wb"
            with open(part_path, mode) as out:
                while True:
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    out.write(chunk)
