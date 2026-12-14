#!/usr/bin/env bash
# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
# Diagnostyka agenta ekranis na Raspberry Pi. Tylko odczyt: niczego nie zmienia.
# Sekretów (klucz urządzenia, token z pliku enroll) nie wypisuje.
#
#   sudo /opt/ekranis-agent/install/diagnose.sh | tee diagnostyka.txt
set -u
# Komunikaty po polsku albo po angielsku: EKRANIS_LANG (pl/en), a gdy pusta: LC_ALL, LC_MESSAGES, LANG (pl* → polski).
case "${EKRANIS_LANG:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pl*) EKRANIS_LANG=pl ;; *) EKRANIS_LANG=en ;; esac
export EKRANIS_LANG
msg() { if [ "$EKRANIS_LANG" = pl ]; then printf '%s\n' "$1"; else printf '%s\n' "$2"; fi; }

section() { printf '\n===== %s =====\n' "$1"; }
run() { printf '$ %s\n' "$*"; "$@" 2>&1 || true; }

section "System"
run uname -a
grep -E '^(PRETTY_NAME|VERSION_CODENAME)=' /etc/os-release 2>/dev/null
printf 'Model: %s\n' "$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo '?')"
printf 'Hostname: %s\n' "$(hostname)"
run hostname -I

section "$(msg "Python i mpv" "Python and mpv")"
run python3 --version
mpv --version 2>&1 | head -n 2

section "$(msg "Usługi" "Services")"
for unit in ekranis-agent ekranis-player prezentacja panel; do
    printf '%-16s active=%-10s enabled=%s\n' "$unit" \
        "$(systemctl is-active "$unit" 2>/dev/null)" "$(systemctl is-enabled "$unit" 2>/dev/null)"
done
printf '%s %s\n' "$(msg 'Restarty ekranis-player:' 'ekranis-player restarts:')" "$(systemctl show -p NRestarts --value ekranis-player 2>/dev/null)"
printf '%s %s\n' "$(msg 'Restarty ekranis-agent: ' 'ekranis-agent restarts: ')" "$(systemctl show -p NRestarts --value ekranis-agent 2>/dev/null)"

section "$(msg "Odtwarzacz (mpv przez IPC)" "Player (mpv over IPC)")"
python3 - <<'PY'
import json, os, socket
M = lambda pl, en: pl if os.environ.get("EKRANIS_LANG") == "pl" else en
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
                    raise RuntimeError(M("połączenie zamknięte", "connection closed"))
                buf += chunk
                lines = buf.split(b"\n")
                answer = next((json.loads(l) for l in lines[:-1] if l.strip() and b'"error"' in l), None)
                if answer:
                    break
        value = answer.get("data") if answer.get("error") == "success" else f"({answer.get('error')})"
        print(f"{prop:18} {value}")
    except Exception as exc:  # noqa: BLE001
        print(f"{prop:18} {M('błąd', 'error')}: {exc}")
PY

section "$(msg "Stan agenta" "Agent state")"
python3 - <<'PY'
import json, os
M = lambda pl, en: pl if os.environ.get("EKRANIS_LANG") == "pl" else en
base = "/var/lib/ekranis/data"
for name in ("manifest_active.json", "manifest_pending.json"):
    path = os.path.join(base, name)
    try:
        with open(path, encoding="utf-8") as fh:
            m = json.load(fh)
        entries = m.get("schedule", [])
        print(M(f"{name}: wersja {m.get('version')}, wpisów {len(entries)}, obrót {m.get('rotation')}, ",
                f"{name}: version {m.get('version')}, entries {len(entries)}, rotation {m.get('rotation')}, ")
              + M("źródła", "sources") + f" {[s.get('type') for s in m.get('sources', [])]}")
    except FileNotFoundError:
        print(f"{name}: {M('brak', 'missing')}")
    except Exception as exc:  # noqa: BLE001
        print(f"{name}: {M('błąd odczytu', 'read error')} ({exc})")
print(M("tożsamość", "identity"), "(/etc/ekranis/device.json):",
      M("jest", "present") if os.path.exists("/etc/ekranis/device.json") else M("BRAK", "MISSING"))
for p in ("/boot/firmware/ekranis-enroll.json", "/boot/ekranis-enroll.json", "/etc/ekranis/ekranis-enroll.json"):
    if os.path.exists(p):
        print(M("plik enroll czeka:", "enrollment file waiting:"), p)
PY
printf '%s %s\n' "$(msg 'Pliki w cache:' 'Files in cache:')" "$(find /var/lib/ekranis/cache -type f ! -name '*.part' 2>/dev/null | wc -l)"
run du -sh /var/lib/ekranis/cache

section "$(msg "Ekran: HDMI / DRM" "Display: HDMI / DRM")"
for f in /sys/class/drm/*/status; do [ -e "$f" ] && printf '%s: %s\n' "$f" "$(cat "$f")"; done
ls /sys/class/drm 2>/dev/null | head -n 20

section "$(msg "CEC (sterowanie telewizorem, etap 2)" "CEC (TV control, stage 2)")"
ls -l /dev/cec* 2>/dev/null || msg "brak /dev/cec*" "no /dev/cec*"
printf 'cec-ctl: %s\n' "$(command -v cec-ctl || msg 'nie zainstalowane (pakiet v4l-utils)' 'not installed (package v4l-utils)')"

section "$(msg "Dekodery sprzętowe (V4L2)" "Hardware decoders (V4L2)")"
ls /dev/video* 2>/dev/null || msg "brak /dev/video*" "no /dev/video*"
command -v v4l2-ctl >/dev/null && v4l2-ctl --list-devices 2>&1 | head -n 30

section "$(msg "Zasilanie i temperatura" "Power and temperature")"
if command -v vcgencmd >/dev/null; then run vcgencmd get_throttled; run vcgencmd measure_temp
else msg "vcgencmd: brak (normalne na Armbianie)" "vcgencmd: missing (normal on Armbian)"; fi
printf 'thermal_zone0: %s m°C\n' "$(cat /sys/class/thermal/thermal_zone0/temp 2>/dev/null || echo '?')"

section "$(msg "Czas" "Time")"
timedatectl 2>/dev/null | grep -E 'Local time|Time zone|synchronized|NTP service'

section "$(msg "Dysk i NFS" "Disk and NFS")"
run df -h / /var/lib/ekranis
findmnt /mnt/ekranis/media 2>/dev/null \
    || msg "NFS /mnt/ekranis/media: niezamontowany (ok, jeśli test bez NFS)" \
           "NFS /mnt/ekranis/media: not mounted (fine when testing without NFS)"
grep ' /mnt/ekranis/media ' /etc/fstab 2>/dev/null || true
lsblk -d -o NAME,SIZE,MODEL,TRAN 2>/dev/null

section "$(msg "Zabezpieczenia agenta" "Agent safeguards")"
[ -f /etc/sudoers.d/ekranis-agent ] && msg "sudoers: jest" "sudoers: present" || msg "sudoers: BRAK" "sudoers: MISSING"
[ -f /etc/systemd/system.conf.d/ekranis-watchdog.conf ] \
    && msg "watchdog: włączony" "watchdog: enabled" || msg "watchdog: brak konfiguracji" "watchdog: not configured"

section "$(msg "Logi agenta (ostatnie 40)" "Agent logs (last 40)")"
journalctl -u ekranis-agent -n 40 --no-pager 2>&1 | sed -E 's/(Bearer )[A-Za-z0-9_-]+/\1***/g'

section "$(msg "Logi odtwarzacza (ostatnie 20)" "Player logs (last 20)")"
journalctl -u ekranis-player -n 20 --no-pager 2>&1

section "$(msg "Błędy z ostatnich 24 h" "Errors from the last 24 h")"
journalctl -u ekranis-agent -u ekranis-player --since "-24h" -p warning --no-pager 2>&1 | tail -n 40
