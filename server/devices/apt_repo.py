# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Repozytorium APT agenta na serwerze: ekrany aktualizują się przez `apt update && apt upgrade`.

Płaskie repozytorium („deb <adres>/apt/ ./”) w katalogu EKRANIS_APT_DIR, serwowane przez nginx pod /apt/:
paczki *.deb, Packages(.gz), Release, InRelease i Release.gpg podpisane kluczem GPG z EKRANIS_APT_KEY_DIR
oraz klucz publiczny ekranis-archive-keyring.gpg (pobiera go instalacja agenta, install/apt-repo.sh).

Paczki trafiają tu z obrazu serwera (EKRANIS_AGENT_DEB_DIR, budowane z kodu agenta przy budowie obrazu),
więc nowa wersja serwera od razu udostępnia ekranom agenta w tej samej wersji.
"""

import gzip
import hashlib
import io
import logging
import os
import shutil
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path

from django.conf import settings

log = logging.getLogger(__name__)

KEYRING_NAME = "ekranis-archive-keyring.gpg"
KEEP_VERSIONS = 3  # starsze wersje zostają do cofnięcia (apt install ekranis-agent=<wersja>)


class AptRepoError(Exception):
    pass


# --- odczyt paczki .deb (archiwum ar z control.tar.*) bez dpkg ----------------------------------

def _ar_members(data: bytes):
    if not data.startswith(b"!<arch>\n"):
        raise AptRepoError("to nie jest paczka .deb (brak nagłówka ar)")
    pos = 8
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        name = header[:16].decode("ascii").strip().rstrip("/")
        size = int(header[48:58].decode("ascii").strip())
        start = pos + 60
        yield name, data[start:start + size]
        pos = start + size + (size % 2)


def deb_control(path) -> dict:
    """Pola pliku DEBIAN/control paczki (kolejność zachowana)."""
    data = Path(path).read_bytes()
    for name, member in _ar_members(data):
        if name.startswith("control.tar"):
            mode = {"control.tar.gz": "r:gz", "control.tar.xz": "r:xz", "control.tar": "r:"}.get(name)
            if mode is None:
                raise AptRepoError(f"nieobsługiwana kompresja {name} (paczkę buduj z dpkg-deb -Zxz)")
            with tarfile.open(fileobj=io.BytesIO(member), mode=mode) as tar:
                for info in tar.getmembers():
                    if info.name.lstrip("./") == "control":
                        return parse_control(tar.extractfile(info).read().decode("utf-8"))
    raise AptRepoError(f"brak pliku control w {path}")


def parse_control(text: str) -> dict:
    fields, key = {}, None
    for line in text.splitlines():
        if line[:1] in (" ", "\t") and key:
            fields[key] += "\n" + line
        elif ":" in line:
            key, _, value = line.partition(":")
            fields[key] = value.strip()
    return fields


def _version_key(version: str):
    """Porządek wersji wystarczający dla naszych numerów (X.Y.Z, ewentualnie +dopisek)."""
    main, _, extra = version.partition("+")
    parts = tuple(int(p) if p.isdigit() else 0 for p in main.replace("~", ".").split("."))
    return parts, extra


def is_older(version, than):
    """Czy wersja agenta (z raportu ekranu) jest starsza niż dostępna w repozytorium."""
    if not version or not than:
        return False
    return _version_key(version) < _version_key(than)


_available_cache = {}


def available_version(package="ekranis-agent", repo=None):
    """Najnowsza wersja paczki w repozytorium (z pliku Packages) albo None. Pamiętane do zmiany pliku."""
    index = Path(repo or settings.EKRANIS_APT_DIR) / "Packages"
    try:
        stamp = index.stat().st_mtime_ns
    except OSError:
        return None
    key = (str(index), package)
    if _available_cache.get(key, (None,))[0] != stamp:
        versions = [fields.get("Version") for fields in map(parse_control, index.read_text(encoding="utf-8").split("\n\n"))
                    if fields.get("Package") == package and fields.get("Version")]
        _available_cache[key] = (stamp, max(versions, key=_version_key) if versions else None)
    return _available_cache[key][1]


# --- budowa repozytorium -------------------------------------------------------------------------

def _hashes(data: bytes):
    return {"MD5sum": hashlib.md5(data).hexdigest(), "SHA1": hashlib.sha1(data).hexdigest(),
            "SHA256": hashlib.sha256(data).hexdigest()}


def _write(path: Path, data: bytes):
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_bytes(data)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def collect_debs(repo: Path, source: Path | None):
    """Kopiuje nowe paczki z obrazu do repozytorium i usuwa najstarsze wersje (zostaje KEEP_VERSIONS).

    Raz opublikowana wersja się nie zmienia (jak w repozytoriach Debiana): przebudowa obrazu bez podbicia numeru
    daje paczkę o innej sumie kontrolnej, a jej podmiana pod tą samą nazwą psułaby pobieranie na ekranach
    („Hash Sum mismatch”). Poprawkę agenta publikuje się nowym numerem wersji.
    """
    repo.mkdir(parents=True, exist_ok=True)
    if source and source.is_dir():
        for deb in sorted(source.glob("*.deb")):
            target = repo / deb.name
            if not target.exists():
                shutil.copyfile(deb, target)
                os.chmod(target, 0o644)
                log.info("Repozytorium APT: dodano %s", deb.name)
            elif target.read_bytes() != deb.read_bytes():
                log.warning("Repozytorium APT: %s już opublikowana, zostaje poprzednia (nowa treść wymaga nowego "
                            "numeru wersji)", deb.name)
    by_package = {}
    for deb in repo.glob("*.deb"):
        control = deb_control(deb)
        by_package.setdefault(control["Package"], []).append((_version_key(control["Version"]), deb, control))
    kept = []
    for versions in by_package.values():
        versions.sort(key=lambda item: item[0], reverse=True)
        for _, deb, _control in versions[KEEP_VERSIONS:]:
            deb.unlink()
            log.info("Repozytorium APT: usunięto starą wersję %s", deb.name)
        kept += [(deb, control) for _, deb, control in versions[:KEEP_VERSIONS]]
    return sorted(kept, key=lambda item: item[0].name)


def packages_index(entries) -> bytes:
    stanzas = []
    for deb, control in entries:
        data = deb.read_bytes()
        fields = dict(control)
        fields["Filename"] = f"./{deb.name}"
        fields["Size"] = str(len(data))
        fields.update(_hashes(data))
        stanzas.append("\n".join(f"{key}: {value}" for key, value in fields.items()))
    return ("\n\n".join(stanzas) + "\n").encode("utf-8") if stanzas else b""


def release_file(files: dict, label: str) -> bytes:
    lines = [f"Origin: {label}", f"Label: {label}", "Suite: stable", "Architectures: all",
             f"Date: {datetime.now(timezone.utc):%a, %d %b %Y %H:%M:%S UTC}"]
    for algo in ("MD5Sum", "SHA1", "SHA256"):
        lines.append(f"{algo}:")
        key = {"MD5Sum": "MD5sum"}.get(algo, algo)
        for name, data in files.items():
            lines.append(f" {_hashes(data)[key]} {len(data):>8} {name}")
    return ("\n".join(lines) + "\n").encode("utf-8")


# --- podpis ---------------------------------------------------------------------------------------

def _gpg(key_dir: Path, *args, data=None):
    gpg = shutil.which("gpg")
    if not gpg:
        raise AptRepoError("brak programu gpg (pakiet gnupg)")
    result = subprocess.run([gpg, "--homedir", str(key_dir), "--batch", "--yes", "--pinentry-mode", "loopback",
                             "--passphrase", "", *args], input=data, capture_output=True, timeout=120)
    if result.returncode != 0:
        raise AptRepoError(f"gpg {args[0]}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def ensure_key(key_dir: Path, name: str):
    """Klucz podpisu repozytorium (tworzony raz; leży w kopii zapasowej konfiguracji)."""
    key_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(key_dir, 0o700)
    if not _gpg(key_dir, "--list-secret-keys", "--with-colons").strip():
        log.info("Repozytorium APT: tworzę klucz podpisu")
        _gpg(key_dir, "--quick-generate-key", f"{name} APT <apt@ekranis.invalid>", "ed25519", "sign", "never")


def publish(repo: Path | None = None, source: Path | None = None, key_dir: Path | None = None, sign=True):
    """Odświeża repozytorium. Zwraca listę opublikowanych paczek (nazwy plików)."""
    repo = Path(repo or settings.EKRANIS_APT_DIR)
    source = Path(source or settings.EKRANIS_AGENT_DEB_DIR)
    key_dir = Path(key_dir or settings.EKRANIS_APT_KEY_DIR)
    entries = collect_debs(repo, source)
    packages = packages_index(entries)
    _write(repo / "Packages", packages)
    _write(repo / "Packages.gz", gzip.compress(packages, mtime=0))
    release = release_file({"Packages": packages, "Packages.gz": gzip.compress(packages, mtime=0)},
                           settings.EKRANIS_PRODUCT_NAME)
    _write(repo / "Release", release)
    if sign:
        ensure_key(key_dir, settings.EKRANIS_PRODUCT_NAME)
        _write(repo / "InRelease", _gpg(key_dir, "--clearsign", "--digest-algo", "SHA256", "-o", "-", data=release))
        _write(repo / "Release.gpg", _gpg(key_dir, "--detach-sign", "--digest-algo", "SHA256", "-o", "-",
                                          data=release))
        _write(repo / KEYRING_NAME, _gpg(key_dir, "--export"))
    return [deb.name for deb, _ in entries]


def build_test_deb(directory, package="ekranis-agent", version="0.0.1"):
    """Minimalna paczka .deb (ar + control.tar.xz) do testów, bez dpkg-deb."""
    directory = Path(directory)
    control = (f"Package: {package}\nVersion: {version}\nArchitecture: all\nMaintainer: test\n"
               f"Depends: python3\nDescription: test\n paczka testowa\n").encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tar:
        info = tarfile.TarInfo("./control")
        info.size = len(control)
        tar.addfile(info, io.BytesIO(control))
    members = [("debian-binary", b"2.0\n"), ("control.tar.xz", buf.getvalue()), ("data.tar.xz", b"")]
    out = bytearray(b"!<arch>\n")
    for name, data in members:
        out += f"{name + '/':<16}{0:<12}{0:<6}{0:<6}{'100644':<8}{len(data):<10}`\n".encode()
        out += data + (b"\n" if len(data) % 2 else b"")
    path = directory / f"{package}_{version}_all.deb"
    path.write_bytes(bytes(out))
    return path
