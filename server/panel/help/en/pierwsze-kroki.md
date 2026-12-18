---
title: Getting started
summary: Signing in, the menu and the dashboard. Where to start when you open the panel for the first time.
icon: home
audience: all
order: 10
---
# Getting started

The panel manages content on information screens: you upload videos, images and presentations, arrange them into playlists, and the schedule decides which playlist plays on which screen and when. Screens pick up changes on their own within a few minutes.

Panel address: **[ADRES PANELU]**. Your account is created by an administrator.

## Signing in

### Step 1. Open the panel in your browser

Enter the panel address in your browser (Edge, Chrome, Firefox). The sign-in page appears.

![Sign-in page](../../static/panel/help/en/logowanie.png)

### Step 2. Enter your username and password

Enter the username and password you received from your administrator and click **Sign in**. To change your password after signing in, click your username in the bottom left corner (the **My account** page).

> **Tip:** If your browser shows a certificate warning, ask your IT department to add your organization's certificate authority (the `ca.crt` file) to the trusted certificates. The warning does not mean a threat, only that the browser does not know the internal certificate yet.

## Dashboard

After you sign in, you see the **Dashboard**: an overview of all screens with a thumbnail of what each one is showing right now, and its status.

![Dashboard with screens](../../static/panel/help/en/pulpit.png)

1. **Menu** on the left: all parts of the panel. What you see in the menu depends on your role (see below).
2. **Screen tiles**: the thumbnail is a screenshot taken about every 15 minutes. Below it are the name, group and current playlist. The dot color shows the screen status.
3. **Help**, that is, this guide, is always in the bottom left corner.

| Status | Meaning |
| --- | --- |
| green, “OK” | the screen works and is playing |
| yellow | the screen works, but something needs attention (e.g. an unplugged HDMI cable, high temperature) |
| red | the screen is not responding or the player is not working |
| gray | the screen is waiting for approval by an administrator |

## Roles in the panel

| Role | What it can do |
| --- | --- |
| **Content operator** | dashboard, media library, playlists and schedule |
| **Administrator** | everything a content operator can do, plus devices, groups, alerts, settings, backups, users and the audit log |

## How it works in brief

1. You upload media items to the [Media library](biblioteka.md).
2. You arrange them into a [Playlist](playlisty.md).
3. In the [Schedule](harmonogram.md) you choose on which screens and when the playlist plays.
4. Every minute, screens ask the server for changes, download new files and start playing them on their own. This usually takes 1–3 minutes.

## Help

**Help** in the bottom left corner opens the topics as tiles.

![Help: topic tiles](../../static/panel/help/en/pomoc-kafle.png)

1. **Tiles**: click a topic; each one guides you step by step, with screenshots.
2. **Search** looks through all topics and takes you straight to the right section.

> **Tip:** Every change is recorded in the audit log (who, what, when), so you don't need to be afraid to experiment. Nothing happens “blindly”.
