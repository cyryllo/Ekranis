---
title: Adding a screen
summary: Enrolling a new Raspberry Pi: enrollment file, agent installation, approval. Also many screens at once.
icon: plus-circle
audience: admin
order: 110
---
# Adding a screen

A new screen (a Raspberry Pi with Armbian and a TV) joins the system with an **enrollment file**: a one-time file with the server address and a token. After the first connection, the device gets its own key and the token stops working.

## One screen

### Step 1. Enter the screen details

In the menu, click **Add device**.

![New screen details](../../static/panel/help/en/dodaj-krok1.png)

1. **Device name**: how the screen will appear in the panel, e.g. “Reception-TV1”.
2. **Group**: the screen immediately gets this group's content. You can leave “(no group)” and assign it later.
3. **File validity**: after this time an unused file stops working (7 days by default).
4. **Rotation**: 90° or 270° for TVs mounted in portrait orientation.

Click **Generate enrollment file**.

### Step 2. Download the installation script

![Installation files ready](../../static/panel/help/en/dodaj-krok2.png)

Click **Download script**. The `ekranis-install-<nazwa>.sh` file contains everything the screen needs (server address, one-time token, certificate) and works only once, until its expiry date. **Enrollment file only** is useful only when installing from the `.deb` package. Then click **Next: installation**.

### Step 3. Install the agent on the screen

![Installation commands](../../static/panel/help/en/dodaj-krok3.png)

Copy the script to the screen (a Raspberry Pi or another computer with Armbian or Debian; Armbian Minimal is recommended, the `admin` account, wired network), e.g. with `scp` or a USB stick, and run:

```
sudo bash ekranis-install-<nazwa>.sh --no-wifi
```

The script installs the agent, the mpv player and the system services from this server's repository. `--no-wifi` disables Wi-Fi (without this option it stays on). If the screen can't reach the server during installation, use the **.deb package** method. After installation, delete the script from the screen (it contains the token).

The installation adds this server's agent repository on the screen. The screen gets newer agent versions (after a server update)
with the usual `sudo apt update && sudo apt upgrade` command.

> **Note:** The `--replace-legacy` option (or `EKRANIS_REPLACE_LEGACY=yes`) turns off the previous presentation script on this device. Without it the agent runs, but the player won't take over the screen.

Click **Next: wait for connection**.

### Step 4. Approve the device

![Waiting for the device](../../static/panel/help/en/dodaj-krok4.png)

When the agent starts, the device appears on this page (it refreshes itself). Check the name, IP address and serial number, then click **Approve**. From then on, the screen downloads content and the server shares files with it over NFS.

> **Tip:** Devices waiting for approval also appear in **Devices** with the gray **Pending** status. You can **Reject** an unknown device there.

## Many screens at once

On the **Add device** page, choose **In bulk (CSV)**.

![Many devices from a CSV file](../../static/panel/help/en/dodaj-wiele.png)

1. Click **Download CSV template**: columns `nazwa` (name), `grupa` (group), `obrot` (rotation), separated by commas or semicolons. Give the group by name or path, e.g. `Building A / Reception`.
2. Upload the completed file. The panel shows a preview and checks each row.
3. Click **Generate ZIP package**: it contains a separate enrollment file for each screen.

## If the device doesn't appear

| Symptom | What to check |
| --- | --- |
| nothing on the list after a few minutes | whether the Pi has network access and can reach the server (`curl -k https://<serwer>/`); `journalctl -u ekranis-agent` on the Pi |
| invalid or expired token error in the agent log | the file has expired or was already used: generate a new one |
| screen approved, but black | whether the `ekranis-player` service is running; whether the group has an entry in the schedule |
