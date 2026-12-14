# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
import json
import os
from pathlib import Path

DEFAULT_CONFIG_PATH = "/etc/ekranis/agent.json"

DEFAULTS = {
    # Pliku enroll szukamy w kilku miejscach: Armbian nie ma partycji /boot/firmware.
    "enroll_files": [
        "/boot/firmware/ekranis-enroll.json",
        "/boot/ekranis-enroll.json",
        "/etc/ekranis/ekranis-enroll.json",
    ],
    "identity_file": "/etc/ekranis/device.json",
    "ca_file": "/etc/ekranis/ca.pem",
    "data_dir": "/var/lib/ekranis",
    "cache_dir": "/var/lib/ekranis/cache",
    "mpv_socket": "/run/ekranis/mpv.sock",
    "player_enabled": True,
    "player_service": "ekranis-player",
    "heartbeat_interval": 60,
    "tick_seconds": 5,
    "download_jitter_seconds": 60,
    "sync_retry_seconds": 120,
    "cache_retention_days": 3,
    "screenshot_interval": 900,       # sekundy; 0 = bez automatycznych zrzutów
    "screenshot_first_after": 60,     # pierwszy zrzut po starcie agenta
    "screenshot_retry": 120,          # ponowienie po nieudanym zrzucie (np. nic jeszcze nie gra)
    "display_control": True,          # godziny pracy ekranu: wygaszanie obrazu poza oknami z manifestu
    "display_helper": "/opt/ekranis-agent/install/display-power.sh",
    "http_timeout": 30,
    "log_level": "INFO",
    # Język komunikatów agenta: "pl" albo "en". Pusty: język serwera (z rejestracji i raportu),
    # a zanim serwer go poda: z systemu (EKRANIS_LANG, LC_ALL, LANG; „pl…” → polski, inaczej angielski).
    "language": "",
}


def load_config(path=None):
    path = path or os.environ.get("EKRANIS_AGENT_CONFIG") or DEFAULT_CONFIG_PATH
    cfg = dict(DEFAULTS)
    p = Path(path)
    if p.exists():
        with p.open(encoding="utf-8") as fh:
            cfg.update(json.load(fh))
    cfg["_config_path"] = str(p)
    return cfg
