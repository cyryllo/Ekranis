# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
"""Fakty o urządzeniu i metryki. Każdy odczyt jest opcjonalny (Armbian, Raspberry Pi OS, dev)."""

import glob
import os
import shutil
import socket
import subprocess
import time
import urllib.parse


def _read(path, default=""):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().replace("\x00", "").strip()
    except OSError:
        return default


def device_serial():
    serial = _read("/proc/device-tree/serial-number")
    if serial:
        return serial
    for line in _read("/proc/cpuinfo").splitlines():
        if line.lower().startswith("serial"):
            value = line.split(":", 1)[-1].strip()
            if value.strip("0"):
                return value
    machine_id = _read("/etc/machine-id")
    if machine_id:
        return f"machine-{machine_id}"
    return f"host-{socket.gethostname()}"


def primary_mac():
    for iface in ("eth0", "end0", "enp1s0", "wlan0"):
        mac = _read(f"/sys/class/net/{iface}/address")
        if mac:
            return mac
    for path in sorted(glob.glob("/sys/class/net/*/address")):
        if "/lo/" not in path:
            mac = _read(path)
            if mac and mac != "00:00:00:00:00:00":
                return mac
    return ""


def local_ip_towards(server_url):
    host = urllib.parse.urlparse(server_url).hostname or "8.8.8.8"
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect((host, 9))
            return s.getsockname()[0]
    except OSError:
        return None


def os_version():
    for line in _read("/etc/os-release").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip('"')
    return ""


def device_facts(server_url):
    return {
        "serial": device_serial(),
        "mac": primary_mac(),
        "hostname": socket.gethostname(),
        "ip": local_ip_towards(server_url),
        "model": _read("/proc/device-tree/model"),
        "os_version": os_version(),
    }


def _run(cmd, timeout=5):
    if not shutil.which(cmd[0]):
        return None
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def throttled():
    """Raspberry Pi: niedobór napięcia i throttling. Na Armbianie vcgencmd może nie być."""
    out = _run(["vcgencmd", "get_throttled"])
    if not out or "=" not in out:
        return None
    try:
        value = int(out.split("=", 1)[1], 16)
    except ValueError:
        return None
    return {
        "raw": hex(value),
        "undervoltage_now": bool(value & 0x1),
        "throttled_now": bool(value & 0x4),
        "undervoltage_since_boot": bool(value & 0x10000),
        "throttled_since_boot": bool(value & 0x40000),
    }


# Złącza monitora: HDMI (Pi) oraz DisplayPort/DVI/VGA (np. komputer testowy). Bez wirtualnych i Writeback.
DISPLAY_CONNECTORS = ("HDMI-A-", "HDMI-B-", "DP-", "DVI-", "VGA-")


def hdmi_status():
    """Stan złączy monitora: {"HDMI-A-1": "connected", ...}. Klucz w raporcie zostaje "hdmi"."""
    result = {}
    for path in sorted(glob.glob("/sys/class/drm/card*-*/status")):
        name = path.split("/")[-2].split("-", 1)[-1]
        if name.startswith(DISPLAY_CONNECTORS):
            result[name] = _read(path)
    return result


def service_state(name):
    return _run(["systemctl", "is-active", name]) or "unknown"


def collect(cache_dir, services=()):
    info = {"time": time.time()}
    uptime = _read("/proc/uptime")
    if uptime:
        info["uptime"] = float(uptime.split()[0])
    try:
        info["load"] = os.getloadavg()[0]
    except (OSError, AttributeError):
        pass
    meminfo = {}
    for line in _read("/proc/meminfo").splitlines():
        key, _, rest = line.partition(":")
        if rest:
            meminfo[key] = int(rest.split()[0])
    if meminfo.get("MemTotal"):
        info["ram_used_pct"] = round(100 * (1 - meminfo.get("MemAvailable", 0) / meminfo["MemTotal"]), 1)
    temp = _read("/sys/class/thermal/thermal_zone0/temp")
    if temp.isdigit():
        info["temp_c"] = int(temp) / 1000
    try:
        usage = shutil.disk_usage(cache_dir)
        info["disk_free_pct"] = round(100 * usage.free / usage.total, 1)
    except OSError:
        pass
    thr = throttled()
    if thr is not None:
        info["throttled"] = thr
    hdmi = hdmi_status()
    if hdmi:
        info["hdmi"] = hdmi
    if services:
        info["services"] = {name: service_state(name) for name in services}
    return info
