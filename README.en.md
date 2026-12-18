[Polski](README.md) | **English** | [Website and user guide](https://cyryllo.github.io/Ekranis/en/)

<img src="server/panel/static/panel/brand/ekranis-logo.svg" alt="Ekranis" height="64">

# Ekranis: information screens under one control

Ekranis is a free digital signage system for a company, school or office. From one web panel you upload videos,
pictures and presentations, arrange them in playlists, plan what plays on which screens and when, and see whether
every screen works. The screens are cheap Raspberry Pi computers with Armbian connected to TVs or monitors.

Everything runs in your own network: no cloud, no subscription, no accounts in external services.

![Dashboard: the state of all screens with a screenshot of what they show](docs/zrzuty/en/pulpit.png)

> **Project status:** version 0.9.6, before the 1.0 release (tests on Raspberry Pi in progress). The panel, help and
> documentation are in English and Polish. Changes: [CHANGELOG.md](CHANGELOG.md).
>
> Need just **one** screen? See **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**: a one-screen kiosk
> with a web panel on the device.

## What it does

- **Content:** videos, pictures, and PowerPoint and PDF presentations (converted automatically to a video or slides),
  folders, tags and expiry dates.
- **Playlists and schedule:** order and display time, a weekly plan with priorities for groups of screens or single
  screens.
- **Screens:** installation with one script from the panel, groups and sub-groups, working hours (TV standby through
  HDMI-CEC), remote commands, updates from the server. A screen plays from a local copy, so a network failure does
  not blank it.
- **Monitoring:** live state of every screen with a screenshot, e-mail alerts (e.g. screen offline, HDMI unplugged).
- **Administration:** roles and operators limited to groups of screens, change log, backups from the panel (also to
  a NAS), step-by-step help in the panel.

<table>
<tr>
<td width="50%"><img src="docs/zrzuty/en/biblioteka.png" alt="Media library"><br><sub>Media library</sub></td>
<td width="50%"><img src="docs/zrzuty/en/harmonogram.png" alt="Weekly schedule"><br><sub>Weekly schedule</sub></td>
</tr>
</table>

## How it works

![Diagram: browser, server, screen with the agent and mpv, TV](docs/zrzuty/en/schemat.svg)

The server computes what each screen should play and when. The agent on the screen reports its state every minute,
downloads missing files to its local copy (over read-only NFS, with HTTPS as fallback) and switches the
[mpv](https://mpv.io/) player to the new playlist only when it has everything. Details:
[docs/koncepcja-ekranis.md](docs/koncepcja-ekranis.md) (in Polish).

## Requirements

| | |
| --- | --- |
| **Server** | Linux (Debian 12/13 or Ubuntu 24.04) with Docker; for 20 to 30 screens: 4 to 8 vCPU, 8 GB RAM |
| **Screen** | Raspberry Pi with [Armbian](https://www.armbian.com/) (Armbian Minimal recommended), a TV or monitor, wired network |
| **Network** | server and screens in one internal network, a common time server (NTP) |

## Getting started

The server runs in Docker from the ready-made image `ghcr.io/cyryllo/ekranis-server`. On a clean Debian:

```bash
sudo git clone https://github.com/cyryllo/Ekranis.git /opt/ekranis
sudo bash /opt/ekranis/deploy/host/install-dev-host.sh --no-web-stack --ip <SERVER_IP>
sudo docker compose -f /opt/ekranis/deploy/docker-compose.yml exec app python manage.py createsuperuser
```

Then in the panel at `https://<SERVER_IP>/panel/`: **Add device**, download the script and run it on the Raspberry Pi.

| | |
| --- | --- |
| User guide | [cyryllo.github.io/Ekranis/en/guide](https://cyryllo.github.io/Ekranis/en/guide/) (the same as **Help** in the panel) |
| Server installation (certificate, NFS, backups, updates) | [docs/en/server-installation.md](docs/en/server-installation.md) |
| Screen installation | [docs/en/screen-installation.md](docs/en/screen-installation.md) |
| For developers (panel on your own computer, tests, building the image) | [docs/en/development.md](docs/en/development.md) |

Bug reports and change proposals are welcome.

## License

Copyright (C) 2026 Cyryl Sochacki. Ekranis is free software under the [GNU Affero General Public License](LICENSE)
version 3 (AGPL-3.0-only), without any warranty. Anyone who offers a modified version of the panel to others over
a network must give them its source code. Licenses of the dependencies, fonts and HTMX:
[docs/licencje.md](docs/licencje.md) (in Polish).
