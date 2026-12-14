---
title: Devices
summary: Screen status, screenshots, remote commands (reload, restart), settings, blocking.
icon: monitor
audience: admin
order: 120
---
# Devices

The **Devices** list shows all screens: status, group, IP address, current playlist and last contact with the server.

## Device list

![Device list](../../static/panel/help/en/urzadzenia-lista.png)

1. **Filters**: search, group and status.
2. **Status** of each screen. The table below describes the most important statuses.
3. **Bulk actions**: select screens and choose **Approve**, **Reject**, **Reload playlist**, **Sync**, **Restart player** or **Update agent**.

| Status | Meaning | What to do |
| --- | --- | --- |
| OK | the screen works and is playing | — |
| Offline | no report for more than 5 minutes | check power and network |
| Player not working | the agent is running, mpv is not responding | **Restart player** |
| Frozen picture | the video is stuck | **Restart player** |
| Black picture | the screenshot is almost completely black | check the content and the TV |
| HDMI disconnected | no TV on the output | cable, TV power |
| Undervoltage / High temperature | a problem with the Pi's power supply or cooling | replace the power supply, improve ventilation |
| Low disk space | the Pi's disk is almost full | check the memory card |
| Sync | the screen is downloading new files | wait |
| Screen off | outside display hours or turned off manually; this is not a failure | **Turn screen on** if it should play now |
| Pending / Blocked | waiting for approval / blocked | **Approve** or leave it |

> **Tip:** The list and the screen page refresh themselves every minute (see the note in the bottom right corner, where you can also **turn off** refreshing). They wait while you are typing or selecting something, and while the browser tab is in the background.

## Device details

Click the screen's name.

![Device details](../../static/panel/help/en/urzadzenie-szczegoly.png)

1. **Commands** in the page header:
   - **Reload playlist**: the screen loads its content again from the start,
   - **Sync**: immediately checks for and downloads files,
   - **Restart player**: restarts mpv (helps with a frozen picture),
   - **Restart device**: reboots the Raspberry Pi,
   - **Turn screen off** / **Turn screen on**: manually, until the next change according to display hours (e.g. **Turn screen on** in the evening lasts until morning),
   - **Update agent to X** (visible when the server has a newer version): the screen downloads and installs the new agent by itself, within about a minute.
2. **Tabs**: Overview, Schedule, Events, Settings.
3. **On screen now**: the latest screenshot and the item currently playing. **Take screenshot now** refreshes the screenshot within a minute.
4. **Device status**: temperature, load, memory, free space, HDMI, power and uptime.

The **Overview** tab also has **Sync** (content version and file source: NFS or HTTPS) and **Information** (model, system, agent version, serial number, IP address).

## Updating the agent

After a server update, screens with an older agent are highlighted in the **Agent** column of the list (e.g. “0.9.2 → 0.9.3”), and the **Older agent** filter shows only those. Select them and choose **Update agent** (or use the button on the screen's page). The screen downloads the new version from the server's repository, without internet access, and shortly afterwards reports in with the new number. Manually on the screen: `sudo apt update && sudo apt upgrade`.

| Tab | Contents |
| --- | --- |
| Schedule | **What applies to this screen** (entries from groups and from the device itself, **Open schedule** link) and **Display hours**: where they come from and this screen's own windows (adding, **Edit**, **Delete**), see [Groups](grupy.md#screen-display-hours) |
| Events | **Events** reported by the screen and **Recent commands** with their results |
| Settings | **Device settings**, **Decommission screen** and **Block device** |

## Device settings

On the **Settings** tab you can change the **Name**, **Groups** (a screen can belong to several), **Rotation** and **Display profile**. Click **Save changes**; the screen picks them up with its next report.

![Device settings](../../static/panel/help/en/urzadzenie-ustawienia.png)

## Display profiles

A profile is the largest video resolution a screen receives. The default **1080p** profile (1920×1080, H.264)
suits the Raspberry Pi 5, which decodes video in software: a 4K video would play unevenly. The server scales down
videos larger than the profile in the background right after upload (the media item is then in the **Preparing**
state), while smaller ones go to the screen as originals. Orientation doesn't matter: the 1920×1080 profile also
covers a 1080×1920 portrait video.

In **Settings → Display profiles** you can add your own profile, e.g. **4K** 3840×2160 for a screen that plays
larger videos smoothly, and select it in that screen's settings. After you add a profile, the server prepares
versions of the library videos in the background; until then, the screen plays the originals. Screens without a
selected profile use the default one, and **Set as default** changes it for all of them at once. If preparing a
video fails, the screen plays the original, and the profile shows the number of errors and a **Retry** button.
The media item's page in the library shows which versions have been prepared.

## Muting alerts

During planned work (e.g. replacing a TV), choose **Mute 1 h / 8 h / 24 h** in the device page header. The panel still shows the status but doesn't send emails. **Unmute** restores notifications.

## Decommissioning a screen

You decommission a screen that is no longer used (removal, Pi replacement) from the **Settings** tab.

- **Decommission screen**: with its next report (within a minute), the screen uninstalls the agent by itself (key, downloaded files, NFS entry in `/etc/fstab`) and disappears from the panel together with its schedule entries and display hours. The mpv player stays on the Pi. Until this happens, the tab shows “Decommissioning is waiting for the screen”.
- **Remove from panel without waiting**: when the Pi is turned off, broken or no longer exists. The screen disappears from the panel immediately; if the Pi is ever turned on again, it will play the old content until you uninstall the agent on it.
- On the Pi itself, the `sudo ekranis-uninstall` command does the same (it notifies the server and uninstalls). If the screen has already been removed in the panel or the server no longer exists: `sudo ekranis-uninstall --offline`.

A record remains in the **Audit log**. Reusing the same Pi is a regular screen addition with a new enrollment file.

## Blocking

On the **Settings** tab, the **Block device** button cuts the screen off from the server, e.g. when the Pi has been stolen: it gets no content and no access to files, but plays what it has in memory. Reusing it requires a new enrollment. A screen that is simply no longer used is better **decommissioned**.
