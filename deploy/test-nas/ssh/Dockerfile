# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends openssh-server rsync && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /run/sshd && useradd -m -s /bin/bash ekranis \
    && printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\nPermitRootLogin no\n' > /etc/ssh/sshd_config.d/ekranis.conf
COPY start.sh /start.sh
EXPOSE 22
CMD ["sh", "/start.sh"]
