# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
set -e
id ekranis >/dev/null 2>&1 || useradd -M -s /usr/sbin/nologin ekranis
printf '%s\n%s\n' "$NAS_PASSWORD" "$NAS_PASSWORD" | smbpasswd -s -a ekranis >/dev/null
chown ekranis /data
exec smbd --foreground --no-process-group --debug-stdout
