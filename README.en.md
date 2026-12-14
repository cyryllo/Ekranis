[Polski](README.md) | **English** | [Website and user guide](https://cyryllo.github.io/Ekranis/en/)

<img src="docs/ekranis-logo.svg" alt="Ekranis" height="64">

# Ekranis: information screens under one control

Ekranis is a free digital signage system for a company, school or office. From one web panel you upload videos, pictures and presentations, arrange them in playlists, plan what plays on which screens and when, and see whether every screen works. The screens are cheap single-board computers (Raspberry Pi and other boards with Armbian) connected to TVs or monitors.

Everything runs in your own network: no cloud, no subscription, no accounts in external services.

> **Project status:** version 0.9.5, before the first 1.0 release. Ekranis runs on a Debian test server, a test screen and a Raspberry Pi 5 with Armbian; the final tests are in progress. The panel, its built-in help, the installation guides and the [website](https://cyryllo.github.io/Ekranis/en/) are available in Polish and English. Changes: [CHANGELOG.md](CHANGELOG.md).
>
> Need just **one** screen today? See its little brother **[Ekranis Solo](https://github.com/cyryllo/Ekranis-solo)**: a one-screen kiosk with a web panel on the device, touch interfaces in HTML, ready as a `.deb` package.

![Dashboard: the state of all screens with a screenshot of what they show](docs/zrzuty/en/pulpit.png)

## What it does

**Content**
- Media library: videos (MP4, MOV, MKV, WEBM), pictures (JPG, PNG, GIF, WEBP), folders, tags, expiry dates ("valid until"), thumbnails and preview in the browser.
- PowerPoint, LibreOffice and PDF presentations converted automatically to an MP4 video or separate slides. The slide time and the mode can be changed later without uploading again.
- Playlists with order and display time of every picture.
- Videos larger than the screen (for example 4K) are scaled down to 1080p on the server; display profiles allow a higher resolution for stronger players.
- Weekly schedule with priorities: for groups of screens (inherited by sub-groups) or single screens, with hours, days of the week and a validity period.

**Screens**
- Adding a screen with an install script from the panel (with a one-time key inside); a new screen waits for approval.
- Agent updates from an APT repository on the server: a button in the panel or `apt upgrade`, without internet; withdrawing a screen with one button (it uninstalls itself).
- Groups and sub-groups (for example company → building → reception).
- Working hours: outside them the screen is blanked (TV in standby through HDMI-CEC, or a monitor without signal).
- A screen plays from a local copy of the files, so a network or server failure does not blank it.
- Remote commands: reload the playlist, sync, restart the player or the device, blank the screen.

**Monitoring and administration**
- Live state of every screen: online/offline, HDMI cable unplugged, frozen picture, sync, a screenshot of what is on the screen.
- E-mail alerts about failures, with muting during maintenance.
- Roles: administrator and content operator; an operator can be limited to chosen groups of screens.
- Change log (who changed what and when).
- Backups started and restored from the panel, sent to a NAS (SMB share or rsync over SSH).
- Help in the panel: step-by-step guides with screenshots.

<table>
<tr>
<td width="50%"><img src="docs/zrzuty/en/biblioteka.png" alt="Media library"><br><sub>Media library: uploading files and presentations</sub></td>
<td width="50%"><img src="docs/zrzuty/en/playlista.png" alt="Playlist editor"><br><sub>Playlist: order and display time</sub></td>
</tr>
<tr>
<td><img src="docs/zrzuty/en/harmonogram.png" alt="Weekly schedule"><br><sub>Weekly schedule for a group of screens</sub></td>
<td><img src="docs/zrzuty/en/urzadzenie.png" alt="Screen page"><br><sub>A screen: what plays now, screenshot, state and commands</sub></td>
</tr>
</table>

## How it works

```mermaid
flowchart LR
    admin["Browser<br/>(web panel)"] -- HTTPS --> server
    subgraph server["Server (Linux + Docker)"]
        app["Panel and API<br/>Django"] --- worker["Conversions<br/>LibreOffice, ffmpeg"]
        app --- db[("PostgreSQL")]
    end
    server -- "HTTPS: manifest, reports, commands" --- pi
    server -. "read-only NFS<br/>(HTTPS as fallback): files" .-> pi
    subgraph pi["Screen (Raspberry Pi, Armbian)"]
        agent["Ekranis agent"] --> cache[("Local copy<br/>of files")] --> mpv["mpv"]
    end
    mpv -- HDMI --> tv["TV<br/>or monitor"]
```

- The **server** computes a manifest for every screen: what to play, when, and in which files (sha256 checksums).
- The **agent** on the screen sends a status report every minute, fetches the manifest and commands, downloads missing files to its local copy, and switches the player to the new playlist only when it has everything.
- Files travel over NFS (read-only, separate access for every screen's IP address), and over HTTPS when NFS does not work.
- The agent uses only the Python standard library; the picture is shown by [mpv](https://mpv.io/).

## Requirements

| | |
| --- | --- |
| **Server** | Linux (Debian 12/13 or Ubuntu 24.04) with Docker; for 20 to 30 screens: 4 to 8 vCPU, 8 GB RAM, disk about 2× the size of the media library |
| **Screen** | Raspberry Pi with [Armbian](https://www.armbian.com/) (recommended system: Armbian Minimal based on Debian; another computer with Debian also works), a TV or monitor, wired network |
| **Network** | server and screens in one internal network; an NTP server (screens and server must have the same time) |

The server runs in Docker from a ready-made image, `ghcr.io/cyryllo/ekranis-server` (amd64, arm64): clone the
repository, then `deploy/host/install-dev-host.sh` sets up the host and pulls the images; updates are
`docker compose pull && docker compose up -d`. Installation guide: [docs/en/server-installation.md](docs/en/server-installation.md);
screens: [docs/en/screen-installation.md](docs/en/screen-installation.md); building from source and development:
[docs/en/development.md](docs/en/development.md). User guide: in the panel (Help) and on the
[website](https://cyryllo.github.io/Ekranis/en/guide/).

## License

Copyright (C) 2026 Cyryl Sochacki. Ekranis is free software under the [GNU Affero General Public License](LICENSE) version 3 (AGPL-3.0-only). Licenses of the dependencies: [docs/licencje.md](docs/licencje.md) (in Polish).
