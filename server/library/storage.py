# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Magazyn plików nazwanych po sha256: <store>/ab/cd/<sha256><ext>."""

import errno
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path

from django.conf import settings

REL_PATH_RE = re.compile(r"^[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]{64}\.[a-z0-9]{1,5}$")

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v"}


def kind_for_extension(ext: str):
    ext = ext.lower()
    if ext in VIDEO_EXTENSIONS:
        return "video"
    if ext in IMAGE_EXTENSIONS:
        return "image"
    return None


def rel_path_for(sha256: str, ext: str) -> str:
    return f"{sha256[:2]}/{sha256[2:4]}/{sha256}{ext.lower()}"


def abs_path(rel_path: str) -> Path:
    if not REL_PATH_RE.match(rel_path):
        raise ValueError(f"Nieprawidłowa ścieżka w magazynie: {rel_path!r}")
    return Path(settings.EKRANIS_MEDIA_STORE) / rel_path


def _move_into_store(tmp_name: str, target: Path):
    """Atomowe przeniesienie do magazynu. Gdy incoming i magazyn są na różnych systemach plików
    (np. osobne wolumeny w Dockerze), kopiuje obok celu i podmienia, żeby klient NFS nigdy nie
    zobaczył niepełnego pliku."""
    try:
        os.replace(tmp_name, target)
        return
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
    fd, part = tempfile.mkstemp(dir=target.parent, prefix=".part-")
    try:
        with os.fdopen(fd, "wb") as out, open(tmp_name, "rb") as src:
            shutil.copyfileobj(src, out, 1024 * 1024)
        os.chmod(part, 0o644)
        os.replace(part, target)
    except BaseException:
        if os.path.exists(part):
            os.unlink(part)
        raise
    os.unlink(tmp_name)


def ingest_upload(uploaded_file, ext: str):
    """Zapisuje wgrany plik do magazynu. Zwraca (sha256, rel_path, size).

    Plik trafia najpierw do katalogu incoming, a po policzeniu sumy jest
    przenoszony atomowo (_move_into_store). Jeśli taki plik już jest
    w magazynie, kopia tymczasowa jest usuwana.
    """
    incoming = Path(settings.EKRANIS_INCOMING_DIR)
    incoming.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    fd, tmp_name = tempfile.mkstemp(dir=incoming, prefix="upload-")
    try:
        with os.fdopen(fd, "wb") as out:
            for chunk in uploaded_file.chunks():
                digest.update(chunk)
                size += len(chunk)
                out.write(chunk)
        sha = digest.hexdigest()
        rel = rel_path_for(sha, ext)
        target = abs_path(rel)
        if target.exists():
            os.unlink(tmp_name)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            os.chmod(tmp_name, 0o644)  # eksport NFS z root_squash: plik musi być czytelny dla wszystkich
            _move_into_store(tmp_name, target)
        return sha, rel, size
    except BaseException:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
