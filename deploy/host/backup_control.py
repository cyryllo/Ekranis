#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Wykonawca zleceń kopii zapasowych z panelu Ekranis (uruchamiany na HOŚCIE jako root).

Panel nie ma dostępu do kopii ani do skryptów hosta. Zapisuje tylko zlecenie (plik JSON) do
<CONTROL_DIR>/requests/; jednostka ekranis-backup-control.path uruchamia ten program, który:
  - sprawdza zlecenie (dozwolone akcje i nazwy plików, nic z treści nie jest wykonywane),
  - wykonuje je istniejącymi skryptami (ekranis-backup, ekranis-restore-db),
  - zapisuje do <CONTROL_DIR>: state.json (lista kopii, miejsce, harmonogram), status.json (trwająca
    operacja) i history.json (ostatnie operacje). Te pliki nie zawierają sekretów i czyta je panel.

Akcje: backup | restore (najpierw kopia bezpieczeństwa bieżącej bazy) | delete.
Wywołanie: ekranis-backup-control            przetwarza zlecenia
           ekranis-backup-control --refresh  tylko odświeża state.json (np. po kopii z timera)
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:
    import fcntl  # Linux; na Windowsie (testy) bez blokady
except ImportError:  # pragma: no cover
    fcntl = None

DUMP_RE = re.compile(r"^ekranis-(\d{8}-\d{4}(?:\d{2})?)\.dump$")  # HHMM (starsze kopie) albo HHMMSS
ACTIONS = {"backup", "restore", "delete", "configure_remote", "test_remote"}
HISTORY_LIMIT = 30
LOG_LINES = 40

# Konfiguracja NAS z panelu: każde pole sprawdzane tu jeszcze raz, bo trafia do pliku czytanego przez bash.
REMOTE_FIELDS = {
    "smb_share": re.compile(r"^//[A-Za-z0-9.-]{1,253}/[A-Za-z0-9._$-]{1,80}$"),
    "smb_subdir": re.compile(r"^((?!\.\.)[A-Za-z0-9._-]+(/(?!\.\.)[A-Za-z0-9._-]+)*)?$"),
    "smb_user": re.compile(r"^[A-Za-z0-9._@-]{1,64}$"),
    "smb_domain": re.compile(r"^[A-Za-z0-9.-]{0,64}$"),
    "smb_vers": re.compile(r"^(3\.1\.1|3\.0|2\.1|2\.0)$"),
    "ssh_host": re.compile(r"^[A-Za-z0-9.-]{1,253}$"),
    "ssh_user": re.compile(r"^[A-Za-z0-9._-]{1,32}$"),
    "ssh_path": re.compile(r"^/((?!\.\.)[A-Za-z0-9._-]+(/(?!\.\.)[A-Za-z0-9._-]+)*)?$"),
}
REMOTE_KEYS = {  # pole konfiguracji → zmienna w /etc/default/ekranis-backup-remote
    "smb_share": "REMOTE_SMB_SHARE", "smb_subdir": "REMOTE_SMB_SUBDIR", "smb_port": "REMOTE_SMB_PORT",
    "smb_vers": "REMOTE_SMB_VERS", "smb_user": "REMOTE_SMB_USER", "smb_domain": "REMOTE_SMB_DOMAIN",
    "ssh_host": "REMOTE_SSH_HOST", "ssh_port": "REMOTE_SSH_PORT", "ssh_user": "REMOTE_SSH_USER",
    "ssh_path": "REMOTE_SSH_PATH",
}


def load_defaults():
    cfg = {
        "DEPLOY_DIR": "/opt/ekranis/deploy",
        "MEDIA_DIR": "/srv/ekranis/media",
        "BACKUP_DIR": "/srv/ekranis-backup",
        "KEEP_DAYS": "14",
        "REMOTE_TARGET": "",
        "CONTROL_DIR": "/srv/ekranis/backup-control",
        "REMOTE_FILE": "/etc/default/ekranis-backup-remote",
        "SSH_KEY": "/root/.ssh/ekranis-backup",
        "SMB_CRED": "/root/.ekranis-nas.cred",
    }
    defaults = Path(os.environ.get("EKRANIS_BACKUP_DEFAULTS", "/etc/default/ekranis-backup"))
    if defaults.exists():
        for line in defaults.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    for key in list(cfg):  # zmienne środowiska mają pierwszeństwo (testy)
        cfg[key] = os.environ.get(f"EKRANIS_{key}", cfg[key])
    cfg["BACKUP_CMD"] = json.loads(os.environ.get("EKRANIS_BACKUP_CMD", '["/usr/local/sbin/ekranis-backup"]'))
    cfg["RESTORE_CMD"] = json.loads(os.environ.get("EKRANIS_RESTORE_CMD", '["/usr/local/sbin/ekranis-restore-db"]'))
    cfg["KEYGEN_CMD"] = json.loads(os.environ.get("EKRANIS_KEYGEN_CMD", '["ssh-keygen"]'))
    return cfg


# --- konfiguracja NAS ----------------------------------------------------------

def read_remote(cfg):
    """Konfiguracja NAS do pokazania w panelu: bez hasła (tylko informacja, czy jest zapisane)."""
    values = {}
    path = Path(cfg["REMOTE_FILE"])
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip("'")
    public = {"mode": values.get("REMOTE_MODE") or ("path" if cfg.get("REMOTE_TARGET") else "off")}
    for field, var in REMOTE_KEYS.items():
        public[field] = values.get(var, "")
    public["has_password"] = Path(cfg["SMB_CRED"]).exists()
    pub = Path(cfg["SSH_KEY"] + ".pub")
    public["public_key"] = pub.read_text(encoding="utf-8").strip() if pub.exists() else ""
    return public


def _port(value, default):
    try:
        port = int(value or default)
    except (TypeError, ValueError):
        raise ValueError("port musi być liczbą")
    if not 1 <= port <= 65535:
        raise ValueError("port poza zakresem 1–65535")
    return port


def ensure_ssh_key(cfg, log):
    key = Path(cfg["SSH_KEY"])
    if key.exists():
        return
    key.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(key.parent, 0o700)
    if run(cfg["KEYGEN_CMD"] + ["-t", "ed25519", "-N", "", "-f", str(key), "-C", "ekranis-backup", "-q"], log) != 0:
        raise ValueError("nie udało się wygenerować klucza SSH")
    log.append(f"wygenerowano klucz {key}")


def configure_remote(cfg, data, log):
    """Zapisuje /etc/default/ekranis-backup-remote (i dane logowania SMB albo klucz SSH). Zwraca komunikat."""
    if not isinstance(data, dict):
        raise ValueError("brak konfiguracji")
    mode = data.get("mode")
    if mode not in ("off", "smb", "ssh"):
        raise ValueError("nieznany rodzaj kopii poza serwerem")
    values = {"REMOTE_MODE": mode}
    if mode == "smb":
        fields = {"smb_share": data.get("smb_share", ""), "smb_subdir": data.get("smb_subdir", ""),
                  "smb_user": data.get("smb_user", ""), "smb_domain": data.get("smb_domain", ""),
                  "smb_vers": data.get("smb_vers") or "3.0"}
        values["REMOTE_SMB_PORT"] = str(_port(data.get("smb_port"), 445))
        values["REMOTE_SMB_CRED"] = cfg["SMB_CRED"]
    elif mode == "ssh":
        fields = {"ssh_host": data.get("ssh_host", ""), "ssh_user": data.get("ssh_user", ""),
                  "ssh_path": data.get("ssh_path", "")}
        values["REMOTE_SSH_PORT"] = str(_port(data.get("ssh_port"), 22))
        values["REMOTE_SSH_KEY"] = cfg["SSH_KEY"]
    else:
        fields = {}
    for field, value in fields.items():
        value = str(value).strip()
        if not REMOTE_FIELDS[field].match(value):
            raise ValueError(f"nieprawidłowa wartość pola {field}")
        values[REMOTE_KEYS[field]] = value

    if mode == "smb":
        password = data.get("smb_password") or ""
        if password:
            if len(password) > 256 or any(c in password for c in "\r\n\0"):
                raise ValueError("nieprawidłowe hasło")
            lines = [f"username={values['REMOTE_SMB_USER']}", f"password={password}"]
            if values.get("REMOTE_SMB_DOMAIN"):
                lines.append(f"domain={values['REMOTE_SMB_DOMAIN']}")
            cred = Path(cfg["SMB_CRED"])
            cred.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(cred, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
            os.chmod(cred, 0o600)
        elif not Path(cfg["SMB_CRED"]).exists():
            raise ValueError("podaj hasło do udziału")
    if mode == "ssh":
        ensure_ssh_key(cfg, log)

    body = [f"# Zapisane z panelu Ekranis {now_iso()}. Zmieniaj w panelu (Ustawienia → Kopie zapasowe)."]
    body += [f"{key}='{value}'" for key, value in values.items()]  # wartości bez apostrofów (sprawdzone wyżej)
    target = Path(cfg["REMOTE_FILE"])
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.name}.tmp")
    tmp.write_text("\n".join(body) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, target)
    return {"off": "kopia poza serwerem wyłączona", "smb": f"zapisano udział {values.get('REMOTE_SMB_SHARE')}",
            "ssh": f"zapisano {values.get('REMOTE_SSH_USER')}@{values.get('REMOTE_SSH_HOST')}"}[mode]


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def write_json(path, data):
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.chmod(tmp, 0o644)
    for attempt in range(5):  # Windows (testy): plik chwilowo zablokowany np. przez antywirusa
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.2)


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def dir_size(path):
    total = files = 0
    for root, _, names in os.walk(path):
        for name in names:
            try:
                total += os.path.getsize(os.path.join(root, name))
                files += 1
            except OSError:
                pass
    return total, files


def list_backups(cfg):
    db_dir, cfg_dir = Path(cfg["BACKUP_DIR"]) / "db", Path(cfg["BACKUP_DIR"]) / "config"
    items = []
    for dump in sorted(db_dir.glob("ekranis-*.dump"), reverse=True):
        match = DUMP_RE.match(dump.name)
        if not match:
            continue
        stamp = match.group(1)
        config = cfg_dir / f"config-{stamp}.tar.gz"
        meta = read_json(dump.with_name(dump.name + ".meta.json"), {})
        items.append({
            "file": dump.name,
            "stamp": stamp,
            "created": datetime.fromtimestamp(dump.stat().st_mtime, timezone.utc).astimezone().isoformat(timespec="seconds"),
            "db_bytes": dump.stat().st_size,
            "config_bytes": config.stat().st_size if config.exists() else None,
            "label": meta.get("label", "automatyczna"),
            "user": meta.get("user", ""),
        })
    return items


def next_timer_run():
    try:
        out = subprocess.run(["systemctl", "show", "ekranis-backup.timer", "--property=NextElapseUSecRealtime",
                              "--value"], capture_output=True, text=True, timeout=10).stdout.strip()
        return out or None
    except (OSError, subprocess.SubprocessError):
        return None


def refresh_state(cfg):
    control = Path(cfg["CONTROL_DIR"])
    backup_dir = Path(cfg["BACKUP_DIR"])
    backups = list_backups(cfg) if backup_dir.exists() else []
    media_bytes, media_files = dir_size(backup_dir / "media")
    docs_bytes, docs_files = dir_size(backup_dir / "documents")
    total_bytes, _ = dir_size(backup_dir)
    usage = shutil.disk_usage(backup_dir if backup_dir.exists() else "/")
    write_json(control / "state.json", {
        "version": 1,
        "updated": now_iso(),
        "backups": backups,
        "last_backup": backups[0]["created"] if backups else None,
        "media": {"files": media_files, "bytes": media_bytes},
        "documents": {"files": docs_files, "bytes": docs_bytes},
        "remote_last": read_json(backup_dir / ".remote-status.json", None),
        "backup_dir": str(backup_dir),
        "backup_dir_bytes": total_bytes,
        "disk_free": usage.free,
        "disk_total": usage.total,
        "keep_days": int(cfg["KEEP_DAYS"]) if str(cfg["KEEP_DAYS"]).isdigit() else None,
        "remote": (remote := read_remote(cfg)),
        "remote_target": remote["mode"] != "off",
        "remote_test": read_json(backup_dir / ".remote-test.json", None),
        "next_run": next_timer_run(),
    })


# Kod 2 z ekranis-backup: kopia lokalna jest, nie udała się tylko wysyłka poza serwer (NAS).
REMOTE_ONLY_FAILED = 2


def run(cmd, log):
    # Dziennik po polsku (teksty źródłowe): panel tłumaczy go na język osoby, która czyta (panel/host_messages.py).
    env = {**os.environ, "EKRANIS_LANG": "pl"}
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3600, stdin=subprocess.DEVNULL, env=env)
    log.extend((proc.stdout + proc.stderr).strip().splitlines())
    return proc.returncode


def make_backup(cfg, label, user, log):
    db_dir = Path(cfg["BACKUP_DIR"]) / "db"
    before = set(db_dir.glob("ekranis-*.dump")) if db_dir.exists() else set()
    code = run(cfg["BACKUP_CMD"], log)
    if code not in (0, REMOTE_ONLY_FAILED):
        return None
    if code == REMOTE_ONLY_FAILED:
        log.append("UWAGA: kopia lokalna jest, wysyłka poza serwer nieudana")
    created = sorted(set(db_dir.glob("ekranis-*.dump")) - before)
    newest = created[-1] if created else max(db_dir.glob("ekranis-*.dump"), key=lambda p: p.stat().st_mtime)
    write_json(newest.with_name(newest.name + ".meta.json"), {"label": label, "user": user, "created": now_iso()})
    return newest.name


def handle(cfg, request, log):
    """Zwraca (ok, komunikat). Treść zlecenia służy tylko do wyboru akcji i nazwy pliku."""
    action, user = request.get("action"), str(request.get("user", ""))[:150]
    if action not in ACTIONS:
        return False, "nieznana akcja"
    if action == "configure_remote":
        try:
            return True, configure_remote(cfg, request.get("remote"), log)
        except ValueError as exc:
            return False, str(exc)
    if action == "test_remote":
        code = run(cfg["BACKUP_CMD"] + ["--test-remote"], log)
        result = read_json(Path(cfg["BACKUP_DIR"]) / ".remote-test.json", {})
        return code == 0, result.get("message") or ("połączenie OK" if code == 0 else "test nieudany")
    if action == "backup":
        name = make_backup(cfg, "ręczna", user, log)
        return (True, f"utworzono {name}") if name else (False, "kopia nieudana")

    name = str(request.get("file", ""))
    if not DUMP_RE.match(name):
        return False, "nieprawidłowa nazwa kopii"
    dump = Path(cfg["BACKUP_DIR"]) / "db" / name
    if not dump.is_file():
        return False, f"brak kopii {name}"

    if action == "delete":
        if len(list_backups(cfg)) <= 1:
            return False, "to jedyna kopia; nie usuwam"
        stamp = DUMP_RE.match(name).group(1)
        for path in (dump, dump.with_name(name + ".meta.json"),
                     Path(cfg["BACKUP_DIR"]) / "config" / f"config-{stamp}.tar.gz"):
            path.unlink(missing_ok=True)
        return True, f"usunięto {name}"

    # restore: najpierw kopia bieżącej bazy, żeby dało się cofnąć
    safety = make_backup(cfg, f"przed odtworzeniem {name}", user, log)
    if not safety:
        return False, "nie udała się kopia bezpieczeństwa; nie odtwarzam"
    if run(cfg["RESTORE_CMD"] + [str(dump), "--yes"], log) != 0:
        return False, f"odtworzenie {name} nieudane (kopia bezpieczeństwa: {safety})"
    return True, f"odtworzono {name} (kopia bezpieczeństwa: {safety})"


def process(cfg):
    control = Path(cfg["CONTROL_DIR"])
    requests_dir = control / "requests"
    requests_dir.mkdir(parents=True, exist_ok=True)
    history_path = control / "history.json"
    for req_file in sorted(requests_dir.glob("*.json")):
        try:
            request = json.loads(req_file.read_text(encoding="utf-8"))
            if not isinstance(request, dict):
                raise ValueError
        except (OSError, ValueError):
            request = {}
        req_file.unlink(missing_ok=True)
        entry = {"id": req_file.stem[:80], "action": request.get("action"), "file": request.get("file"),
                 "user": str(request.get("user", ""))[:150], "started": now_iso()}
        write_json(control / "status.json", {"running": entry, "updated": now_iso()})
        log = []
        try:
            ok, message = handle(cfg, request, log)
        except Exception as exc:  # błąd wykonawcy nie może zablokować kolejnych zleceń
            ok, message = False, f"błąd: {exc}"
        entry.update({"finished": now_iso(), "ok": ok, "message": message, "log": log[-LOG_LINES:]})
        history = [entry] + read_json(history_path, [])
        write_json(history_path, history[:HISTORY_LIMIT])
        write_json(control / "status.json", {"running": None, "updated": now_iso()})
        refresh_state(cfg)


def main(argv):
    cfg = load_defaults()
    control = Path(cfg["CONTROL_DIR"])
    control.mkdir(parents=True, exist_ok=True)
    with open(control / ".lock", "w") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        if "--refresh" in argv:
            refresh_state(cfg)
        else:
            process(cfg)
            refresh_state(cfg)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
