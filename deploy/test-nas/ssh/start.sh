# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
set -e
ssh-keygen -A >/dev/null
install -d -m 0700 -o ekranis -g ekranis /home/ekranis/.ssh
[ -f /keys/authorized_keys ] && install -m 0600 -o ekranis -g ekranis /keys/authorized_keys /home/ekranis/.ssh/authorized_keys
chown ekranis /data
exec /usr/sbin/sshd -D -e
