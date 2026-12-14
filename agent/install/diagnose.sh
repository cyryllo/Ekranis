#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Diagnostyka agenta ekranis na Raspberry Pi. Tylko odczyt: niczego nie zmienia.
# Sekretów (klucz urządzenia, token z pliku enroll) nie wypisuje.
#
#   sudo /opt/ekranis-agent/install/diagnose.sh | tee diagnostyka.txt
set -u

section() { printf '\n===== %s =====\n' "$1"; }
run() { printf '$ %s\n' "$*"; "$@" 2>&1 || true; }

section "System"
run uname -a
grep -E '^(PRETTY_NAME|VERSION_CODENAME)=' /etc/os-release 2>/dev/null
printf 'Model: %s\n' "$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo '?')"
printf 'Hostname: %s\n' "$(hostname)"
run hostname -I

section "Python i mpv"
run python3 --version
mpv --version 2>&1 | head -n 2

section "Usługi"
for unit in ekranis-agent ekranis-player prezentacja panel; do
    printf '%-16s active=%-10s enabled=%s\n' "$unit" \
        "$(systemctl is-active "$unit" 2>/dev/null)" "$(systemctl is-enabled "$unit" 2>/dev/null)"
done
printf 'Restarty ekranis-player: %s\n' "$(systemctl show -p NRestarts --value ekranis-player 2>/dev/null)"
printf 'Restarty ekranis-agent:  %s\n' "$(systemctl show -p NRestarts --value ekranis-agent 2>/dev/null)"

section "Odtwarzacz (mpv przez IPC)"
python3 - <<'PY'
import json, socket
PATH = "/run/ekranis/mpv.sock"
PROPS = ["mpv-version", "idle-active", "path", "playlist-count", "playlist-pos", "time-pos",
         "video-rotate", "hwdec-current", "video-codec", "width", "height", "estimated-vf-fps"]
for prop in PROPS:
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.settimeout(3)
            s.connect(PATH)
            s.sendall((json.dumps({"command": ["get_property", prop]}) + "\n").encode())
            buf = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    raise RuntimeError("połączenie zamknięte")
                buf += chunk
                lines = buf.split(b"\n")
                answer = next((json.loads(l) for l in lines[:-1] if l.strip() and b'"error"' in l), None)
                if answer:
                    break
        value = answer.get("data") if answer.get("error") == "success" else f"({answer.get('error')})"
        print(f"{prop:18} {value}")
    except Exception as exc:  # noqa: BLE001
        print(f"{prop:18} błąd: {exc}")
PY

section "Stan agenta"
python3 - <<'PY'
import json, os
base = "/var/lib/ekranis/data"
for name in ("manifest_active.json", "manifest_pending.json"):
    path = os.path.join(base, name)
    try:
        with open(path, encoding="utf-8") as fh:
            m = json.load(fh)
        entries = m.get("schedule", [])
        print(f"{name}: wersja {m.get('version')}, wpisów {len(entries)}, obrót {m.get('rotation')}, "
              f"źródła {[s.get('type') for s in m.get('sources', [])]}")
    except FileNotFoundError:
        print(f"{name}: brak")
    except Exception as exc:  # noqa: BLE001
        print(f"{name}: błąd odczytu ({exc})")
print("tożsamość (/etc/ekranis/device.json):", "jest" if os.path.exists("/etc/ekranis/device.json") else "BRAK")
for p in ("/boot/firmware/ekranis-enroll.json", "/boot/ekranis-enroll.json", "/etc/ekranis/ekranis-enroll.json"):
    if os.path.exists(p):
        print("plik enroll czeka:", p)
PY
printf 'Pliki w cache: %s\n' "$(find /var/lib/ekranis/cache -type f ! -name '*.part' 2>/dev/null | wc -l)"
run du -sh /var/lib/ekranis/cache

section "Ekran: HDMI / DRM"
for f in /sys/class/drm/*/status; do [ -e "$f" ] && printf '%s: %s\n' "$f" "$(cat "$f")"; done
ls /sys/class/drm 2>/dev/null | head -n 20

section "CEC (sterowanie telewizorem, etap 2)"
ls -l /dev/cec* 2>/dev/null || echo "brak /dev/cec*"
printf 'cec-ctl: %s\n' "$(command -v cec-ctl || echo 'nie zainstalowane (pakiet v4l-utils)')"

section "Dekodery sprzętowe (V4L2)"
ls /dev/video* 2>/dev/null || echo "brak /dev/video*"
command -v v4l2-ctl >/dev/null && v4l2-ctl --list-devices 2>&1 | head -n 30

section "Zasilanie i temperatura"
if command -v vcgencmd >/dev/null; then run vcgencmd get_throttled; run vcgencmd measure_temp
else echo "vcgencmd: brak (normalne na Armbianie)"; fi
printf 'thermal_zone0: %s m°C\n' "$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo '?')"

section "Czas"
timedatectl 2>/dev/null | grep -E 'Local time|Time zone|synchronized|NTP service'

section "Dysk i NFS"
run df -h / /var/lib/ekranis
findmnt /mnt/ekranis/media 2>/dev/null || echo "NFS /mnt/ekranis/media: niezamontowany (ok, jeśli test bez NFS)"
grep ' /mnt/ekranis/media ' /etc/fstab 2>/dev/null || true
lsblk -d -o NAME,SIZE,MODEL,TRAN 2>/dev/null

section "Zabezpieczenia agenta"
[ -f /etc/sudoers.d/ekranis-agent ] && echo "sudoers: jest" || echo "sudoers: BRAK"
[ -f /etc/systemd/system.conf.d/ekranis-watchdog.conf ] && echo "watchdog: włączony" || echo "watchdog: brak konfiguracji"

section "Logi agenta (ostatnie 40)"
journalctl -u ekranis-agent -n 40 --no-pager 2>&1 | sed -E 's/(Bearer )[A-Za-z0-9_-]+/\1***/g'

section "Logi odtwarzacza (ostatnie 20)"
journalctl -u ekranis-player -n 20 --no-pager 2>&1

section "Błędy z ostatnich 24 h"
journalctl -u ekranis-agent -u ekranis-player --since "-24h" -p warning --no-pager 2>&1 | tail -n 40
