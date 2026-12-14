# SPDX-FileCopyrightText: 2026 Cyryl Sochacki
# SPDX-License-Identifier: AGPL-3.0-only
FROM debian:trixie-slim
RUN apt-get update && apt-get install -y --no-install-recommends samba && rm -rf /var/lib/apt/lists/*
COPY smb.conf /etc/samba/smb.conf
COPY start.sh /start.sh
EXPOSE 445
CMD ["sh", "/start.sh"]
