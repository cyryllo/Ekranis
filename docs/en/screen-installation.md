# Ekranis screen on Raspberry Pi (Armbian): installation and test

Goal: verify on real hardware that the agent enrolls, downloads content (over NFS, with HTTPS as a fallback), controls
mpv and copes with failures. The results will decide the player settings and the file profiles (e.g. whether videos
should be converted to HEVC).

Time: about 1-2 hours of tests plus 24 hours of observation.

Notation: `<SERVER_IP>` is the address of the Ekranis server (Docker installation,
[server-installation.md](server-installation.md)), `<PANEL>` is the panel address, e.g. `https://<SERVER_IP>/panel/`
or `https://<SERVER_IP>:8443/panel/` when ports 80/443 are taken by Apache on the host. `<PI_IP>` is the address of the
Raspberry Pi. You type `pc$` commands on your own computer (PowerShell or Git Bash), `pi$` commands on the Pi over SSH,
`srv$` commands on the server.

## 1. What to prepare

- Raspberry Pi 4 or 5, system on an SD card or an NVMe drive, the official power supply (Pi 5: 5 V 5 A), cooling
  (preferably active: the 24-hour test means continuous playback), a TV or monitor over HDMI (Pi 4/5: port HDMI0,
  the one closer to the power connector), a wired network.
- Pi and server on the same network: the Pi must be able to reach `<SERVER_IP>` over HTTPS (the panel port) and NFS
  (TCP 2049).
- 2-3 test files: a JPG/PNG image and a 1080p video, ideally the same video in H.264 and in HEVC (H.265).
- If you test on one of the existing screens running the old script: first copy its files so you can upload them to
  the library:

```
pc$ scp -r admin@<PI_IP>:/home/admin/mp4 ./stare-mp4-<screen-name>
```

## 2. Armbian on Raspberry Pi

The recommended screen system is **Armbian** (Minimal, Debian based): Ekranis is tested and developed on it.
Another computer with Debian also works, but without guarantees.

1. From [armbian.com](https://www.armbian.com/) download the image for your model, the **Minimal / IOT** version
   (without a desktop), preferably Debian based.
2. Write the image to an SD card (balenaEtcher, Raspberry Pi Imager → "Use custom").
   **NVMe drive (Pi 5):** write the image to the drive through a USB-to-NVMe adapter, or boot Armbian from an SD card
   and write the image to the drive from there, then remove the card:

   ```
   pi$ xzcat Armbian_*.img.xz | sudo dd of=/dev/nvme0n1 bs=4M status=progress conv=fsync
   ```

   If the Pi 5 does not boot from NVMe, update the bootloader: Raspberry Pi Imager → *Misc utility images →
   Bootloader (Pi 5) → NVMe/USB Boot* on an ordinary SD card, boot from it once, remove the card. If `lsblk` does not
   show `nvme0n1`, the drive may be incompatible with the Pi 5.
3. First boot (monitor and keyboard): root password, **user `admin`** (the agent runs under this account), time zone
   **Europe/Warsaw**. If the wizard connects the Pi to Wi-Fi, the installation script (`--no-wifi`) will remove that
   connection.
4. Static IP address (`armbian-config` or a DHCP reservation): the server exports NFS to the specific screen address.
5. Update and connectivity check:

```
pi$ sudo apt update && sudo apt full-upgrade && sudo reboot
pi$ curl -k -s -o /dev/null -w "%{http_code}\n" <PANEL>logowanie/    # expected: 200
pi$ timedatectl                                                       # System clock synchronized: yes
```

## 3. Installation script (recommended)

In the panel: **Add device** → name (e.g. `Test-Pi`), group, rotation → **Download script**. The script contains the
enrollment file and installs the agent from the server repository:

```
pc$ scp ekranis-install-Test-Pi.sh admin@<PI_IP>:~
pi$ sudo bash ekranis-install-Test-Pi.sh --no-wifi && rm ekranis-install-Test-Pi.sh
```

Continue with section 5 (checklist). Sections 3a and 4 describe installation from the ready-made `.deb` package,
when the screen cannot get the agent from the server repository during installation.

## 3a. Agent package and enrollment file

Take the ready-made package, in the same version as the server:

- from the server: `https://<SERVER_IP>/apt/ekranis-agent_<VERSION>_all.deb` (the link is also in the **Add device**
  wizard, "Installation" step),
- or from [GitHub Releases](https://github.com/cyryllo/Ekranis/releases) (the release with the server's version
  number; `SHA256SUMS` next to the package lets you check the checksum).

Enrollment file: in the panel choose **Add device**. Name e.g. `Test-Pi`, any group, rotation matching how the screen
physically stands (existing screens: 90°). Download the file. Copy both files to the Pi:

```
pc$ scp ekranis-enroll-Test-Pi.json admin@<PI_IP>:~/ekranis-enroll.json
pc$ scp ekranis-agent_<VERSION>_all.deb admin@<PI_IP>:~
```

## 4. Installation from the package

```
pi$ sudo install -d -m 700 -o admin -g admin /etc/ekranis
pi$ sudo install -m 600 -o admin -g admin ~/ekranis-enroll.json /etc/ekranis/ekranis-enroll.json
pi$ echo 'EKRANIS_NFS=<SERVER_IP>:/srv/ekranis/media' | sudo tee /etc/default/ekranis-agent
pi$ sudo apt install ./ekranis-agent_<VERSION>_all.deb
```

The package adds the server repository from the enrollment file by itself, so later versions arrive through `apt`
(section 6a).

Wi-Fi and the old presentation script are switched off by the script included in the package (it can be run
repeatedly; without `--enroll-file` it keeps the current enrollment):

```
pi$ sudo /opt/ekranis-agent/install/install-screen.sh --deb ~/ekranis-agent_<VERSION>_all.deb --no-wifi
```

- `--no-wifi` disconnects Wi-Fi and removes saved networks (the files go to `/root/ekranis-stare-<date>/`). The screen
  is meant to run over a cable; the script refuses if the wired link has no address.
- `--replace-legacy` only on a screen with the old script: it disables `prezentacja.service` and `panel.service`.
  Without this option, while the old script is running, the agent gets installed but the player does not start.
- `--nfs <SERVER_IP>:/srv/ekranis/media` changes the share with the files (e.g. after moving the server).

### What gets installed

On Armbian minimal (Debian 13) the system already has `python3` and `sudo`. Added are:

| Package | Purpose |
| --- | --- |
| `ekranis-agent` | the agent and the `ekranis-agent`, `ekranis-player` services |
| `mpv` | the player (output through DRM, no desktop); pulls in about 190 libraries (ffmpeg, Mesa, fonts), about 400 MB in total |
| `nfs-common` | mounting the share with the files; Armbian has recommended packages disabled (`APT::Install-Recommends "0"`), so we list it explicitly (since version 0.9.0 the agent package requires it itself) |
| `v4l-utils` | `cec-ctl`: putting the TV to sleep and waking it up over HDMI-CEC (Armbian minimal does not include it) |

Not needed: a desktop environment, a login manager, a web browser.

Video decoding: on Armbian the Pi 5 decodes in software (the Armbian kernel lacks the Pi 5 HEVC decoder driver, and
mpv from Debian does not support it). At 1080p this takes about 10% CPU and is enough; a hardware decoder would only be
needed for 4K HEVC (in that case use Raspberry Pi OS Lite).

Behind a proxy with TLS inspection, `apt update` may report an SSL error for the Armbian repository on GitHub
(`github.armbian.com`); the Debian repositories work and the installation goes through.

NFS only works once the device has been approved (the server then adds its address to the export). Until then, and
whenever NFS fails, files come over HTTPS as a fallback.

## 5. Checklist

In the "Result" column write OK or a description of the problem.

| No. | Test | How | Expected | Result |
| --- | --- | --- | --- | --- |
| T1 | Services running | `pi$ systemctl is-active ekranis-agent ekranis-player` | `active` `active` | |
| T2 | Enrollment | Panel → Devices | "Test-Pi is pending approval" within a minute; the file `/etc/ekranis/ekranis-enroll.json` is gone | |
| T3 | Approval | Click **Approve** | Within a minute status OK, agent log shows "Device status: active" | |
| T4 | First content | Upload an image and a video, create a playlist, add a schedule entry (all day) for the group or the device | The screen shows the content within ~2 min | |
| T5 | NFS | `pi$ findmnt /mnt/ekranis/media` after T4; diagnostics ("Disk and NFS" section) | Share mounted read-only, files read from NFS | |
| T6 | Image duration | In the playlist set the image to 5 s, then 20 s | The image lasts as long as set (stopwatch) | |
| T7 | Rotation | Device details → Settings → change the rotation | The picture rotates within ~1-2 min without a restart | |
| T8 | Video decoding | Play the H.264 video, then the HEVC one. During playback: `pi$ sudo /opt/ekranis-agent/install/diagnose.sh` (mpv section), `top`, temperature in the panel | Note `hwdec-current`, mpv CPU %, temperature and whether playback is smooth. On a Pi 5 with Armbian `hwdec-current: no` is expected (software decoding, about 10% CPU at 1080p) | |
| T9 | Change without a black screen | Add an item to the playlist | The new item comes in without restarting mpv (`NRestarts` in the diagnostics unchanged) | |
| T10 | Schedule | Add an entry with priority 50, starting in 5 min and lasting 10 min | The screen switches on time and then switches back | |
| T11 | Display hours | Add a display hours window to the device ending in 3 min, then delete it | The screen goes dark on time (monitor without signal / TV in standby) and comes back after the window is deleted | |
| T12 | Commands from the panel | Reload playlist, Sync now, Restart player, Turn screen off/Turn screen on, Restart device | In the Events tab the commands are "Done"; the Pi actually restarts | |
| T13 | mpv self-healing | `pi$ sudo systemctl kill -s KILL ekranis-player` | mpv comes back in ~10 s with the same playlist | |
| T14 | No network | Unplug the network cable for 10 min | The screen keeps playing; the panel shows "Offline" after ~5 min; after reconnecting "Online" within a minute | |
| T15 | Server down | `srv$ docker compose stop app nginx` for 10 min, then `docker compose start app nginx` | The screen keeps playing; after the server starts everything comes back | |
| T16 | Pi restart without network | Disconnect the network and restart the Pi | After boot it plays from local storage; note the time to the first picture | |
| T17 | HDMI | Unplug HDMI for 2 min | The panel shows "HDMI disconnected" (if the system reports the HDMI state); after reconnecting it returns to OK | |
| T18 | Readings | Device details → Overview | Temperature, RAM, disk and uptime have values (Power may be empty, shown as a dash, without `vcgencmd`) | |
| T19 | Clock | `pi$ timedatectl` | `System clock synchronized: yes`, time zone Europe/Warsaw | |
| T20 | Stability | Leave it running for 24 h | No player restarts, no warnings in the logs, temperature without throttling | |
| T21 | Screenshot | Device details → **Take screenshot now** (also with 90° rotation) | Within a minute the panel has a screenshot matching what is on the screen, rotated as on the screen | |
| T22 | Email alert | Configure email in the panel, then disconnect the Pi from the network for 10 min | "Offline" email after ~5-6 min, "Recovered" email after reconnecting (requires SMTP credentials) | |

## 6. What to collect

1. The completed table from section 5.
2. Diagnostics after T4 and after T20:

```
pi$ sudo /opt/ekranis-agent/install/diagnose.sh > ~/diagnostyka.txt 2>&1
pc$ scp admin@<PI_IP>:~/diagnostyka.txt .
```

The script does not print the device key or the token.

3. Notes on video smoothness from T8. If something looked wrong, a phone photo of the screen helps.

## 6a. Agent update

The installation adds the agent repository from the server (`/etc/apt/sources.list.d/ekranis.sources`, key in
`/usr/share/keyrings/`, the server CA only for its address in `/etc/apt/apt.conf.d/60ekranis`). After a server
update:

```
pi$ sudo apt update && sudo apt upgrade
```

| No. | Test | How | Expected | Result |
| --- | --- | --- | --- | --- |
| T26 | Installation with the script | Script from the wizard on a clean system (or after decommissioning) | Agent from the server repository, enrollment, after approval the group content plays | |
| T27 | "Update agent" button | Newer version on the server, button on the screen page or bulk action | The list shows "old → new", within ~1 min the screen reports the new version | |
| T25 | Update via apt | Server on a newer version, on the Pi `apt update` and `apt upgrade` | `apt` shows a newer `ekranis-agent` from the server, after the update the agent starts in the new version, the panel shows it under Information | |

## 7. Decommissioning a screen

From the panel: Devices → screen → Settings → **Decommission screen** (the agent uninstalls itself and disappears from
the panel). The same on the Pi:

```
pi$ sudo ekranis-uninstall              # reports to the server and uninstalls
pi$ sudo ekranis-uninstall --offline    # when the screen is already deleted in the panel or there is no server
```

Removed: services, agent code, key and settings, downloaded files, the NFS entry in `/etc/fstab`, sudoers. Kept: mpv
and `nfs-common`. To check in the test:

| No. | Test | How | Expected | Result |
| --- | --- | --- | --- | --- |
| T23 | Decommissioning from the panel | **Decommission screen** | Within ~1-2 min the screen disappears from the panel, the Audit log has an unregistration entry; on the Pi `systemctl status ekranis-agent` → no such service, `grep ekranis /etc/fstab` empty, `/etc/ekranis` and `/var/lib/ekranis` do not exist, `findmnt /mnt/ekranis/media` empty | |
| T24 | Adding again | New installation script from the panel (section 3) | The screen comes back as new | |

Returning to the old solution on a screen that had it:

```
pi$ sudo ekranis-uninstall
pi$ sudo systemctl enable --now prezentacja.service panel.service
```

The files of the old solution (`/home/admin/mp4`, `/home/admin/prezentacja.py`, `/home/admin/panel`) are not touched
by the installation.

## 8. Moving to another server

When a screen is to move to another server, it gets a new enrollment file from that server's panel:

```
pi$ sudo systemctl stop ekranis-agent
pi$ sudo rm /etc/ekranis/device.json /var/lib/ekranis/manifest_*.json
pi$ sudo install -m 600 -o admin -g admin ~/ekranis-enroll.json /etc/ekranis/ekranis-enroll.json
pi$ sudo sed -i 's#^[^ ]* /mnt/ekranis/media #<NEW_SERVER>:/srv/ekranis/media /mnt/ekranis/media #' /etc/fstab
pi$ sudo sed -i 's#^EKRANIS_NFS=.*#EKRANIS_NFS=<NEW_SERVER>:/srv/ekranis/media#' /etc/default/ekranis-agent
pi$ sudo systemctl daemon-reload && sudo systemctl start ekranis-agent
```

The NFS entry in `/etc/fstab` has to be changed manually (as above): `setup.sh` only adds it when it is not there yet.
