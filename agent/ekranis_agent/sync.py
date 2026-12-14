# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Pobieranie plików z manifestu do lokalnego cache.

Każdy plik: kolejne źródła z manifestu (nfs, https), zapis do .part,
kontrola sha256, potem atomowa zmiana nazwy. Mpv gra wyłącznie z cache.
"""

import hashlib
import logging
import os
import re
import shutil
import time
from pathlib import Path

from .i18n import _

log = logging.getLogger(__name__)

REL_PATH_RE = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.[a-z0-9]{1,5}$")


class SyncResult:
    def __init__(self):
        self.missing = []
        self.errors = []
        self.sources = {}
        self.downloaded = 0

    @property
    def complete(self):
        return not self.missing


def sha256_file(path, chunk_size=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def manifest_items(manifest):
    seen = {}
    for entry in (manifest or {}).get("schedule", []):
        for item in entry.get("items", []):
            seen.setdefault(item["sha256"], item)
    return list(seen.values())


class Syncer:
    def __init__(self, cache_dir, client):
        self.cache_dir = Path(cache_dir)
        self.client = client

    def path_for(self, rel_path):
        if not REL_PATH_RE.match(rel_path or ""):
            raise ValueError(_("Nieprawidłowa ścieżka pliku: %r") % (rel_path,))
        return self.cache_dir / rel_path

    def is_present(self, item):
        try:
            path = self.path_for(item["file"])
        except ValueError:
            return False
        if not path.is_file():
            return False
        size = item.get("size")
        return not size or path.stat().st_size == size

    def sync(self, manifest):
        result = SyncResult()
        for item in manifest_items(manifest):
            if self.is_present(item):
                continue
            for source in manifest.get("sources", []):
                kind = source.get("type", "?")
                try:
                    self._fetch(source, item)
                except Exception as exc:  # noqa: BLE001 - każde źródło może zawieść; próbujemy następne
                    result.errors.append(f"{kind}: {item['sha256'][:12]}: {exc}")
                    log.warning(_("Źródło %s nie dało pliku %s: %s"), kind, item["sha256"][:12], exc)
                    continue
                result.sources[kind] = result.sources.get(kind, 0) + 1
                result.downloaded += 1
                break
            else:
                result.missing.append(item["sha256"])
        return result

    def _fetch(self, source, item):
        target = self.path_for(item["file"])
        target.parent.mkdir(parents=True, exist_ok=True)
        part = target.with_name(target.name + ".part")
        kind = source.get("type")
        if kind == "nfs":
            src = Path(source["path"]) / item["file"]
            try:
                with open(src, "rb") as fin, open(part, "wb") as fout:
                    shutil.copyfileobj(fin, fout, 1 << 20)
            except OSError:
                part.unlink(missing_ok=True)
                raise
        elif kind == "https":
            self.client.download(source["url"] + item["sha256"], str(part))
        else:
            raise ValueError(_("nieznany typ źródła %r") % (kind,))
        digest = sha256_file(part)
        if digest != item["sha256"]:
            part.unlink(missing_ok=True)
            raise ValueError(_("niezgodna suma sha256"))
        os.replace(part, target)

    def cleanup(self, manifests, retention_days):
        """Usuwa pliki, których żaden manifest nie używa od `retention_days` dni."""
        keep = {item["file"] for m in manifests if m for item in manifest_items(m)}
        now = time.time()
        for rel in keep:
            path = self.cache_dir / rel
            if path.exists():
                os.utime(path, (now, now))  # mtime = ostatnie użycie
        if not self.cache_dir.exists():
            return 0
        removed = 0
        for path in self.cache_dir.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(self.cache_dir).as_posix()
            age = now - path.stat().st_mtime
            if path.name.endswith(".part"):
                stale = age > 86400
            else:
                stale = rel not in keep and age > retention_days * 86400
            if stale:
                path.unlink(missing_ok=True)
                removed += 1
        return removed
