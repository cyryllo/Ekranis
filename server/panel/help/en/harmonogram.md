---
title: Schedule and priorities
summary: Which playlist plays on which screens, on which days and at what times. How priorities and groups work.
icon: calendar
audience: all
order: 50
---
# Schedule and priorities

The schedule links a playlist to screens: you choose a **screen group** (or a single device), **days**, **times** and a **priority**.

## Calendar

In the menu, click **Schedule**.

![Schedule calendar](../../static/panel/help/en/harmonogram-kalendarz.png)

1. **Show for**: choose a group or a device. The calendar shows the whole week: everything that applies to the selected screens, including entries for parent groups.
2. **Blocks** in the calendar are entries. Click a block to see its details; the **Edit** button lets you change it.
3. **New entry** adds a playlist to the schedule.

> **Tip:** This page refreshes itself every minute (see the note in the bottom right corner, where you can also **turn off** refreshing). It waits while you are typing or selecting something, and while the browser tab is in the background.

## New entry

### Step 1. Open the form

Click **New entry** (or **Schedule** on the playlist page).

![Schedule entry form](../../static/panel/help/en/harmonogram-wpis.png)

### Step 2. Choose the playlist and screens

- **Playlist**: what should play.
- **For**: **Groups** or **A single device**, and below that, the group (e.g. “Building A / Reception”) or the device.

### Step 3. Set the time

- **Days** of the week: select the days on which the entry applies.
- **From (time) / To (time)**: pick from the list (in 15-minute steps) or type a time, e.g. `730` → 07:30. Empty means all day. An entry can span midnight, e.g. 22:00–06:00.
- **From (date) / To (date)**: the period when the entry applies; empty means no end date. Useful for campaigns.

### Step 4. Set the priority and save

- **Priority** decides which entry wins when several apply at the same time (see below).
- **Active**: clear it to turn the entry off temporarily without deleting it.

Click **Save**. Screens pick up the change within 1–3 minutes.

## Priorities

When several entries apply to the same screen at the same time, the one with the **higher number** plays. Suggested values:

| Priority | Used for | Example |
| --- | --- | --- |
| 5 | background, when nothing else is playing | “Safety” for the whole company, all day |
| 10 | regular playlist | “Daily”, Mon–Fri 07:00–18:00 |
| 20 | location-specific content at certain times | “Lunch” in the cafeteria, 11:00–14:00 |
| 50 | announcement for a set time | “Friday announcement”, Fri 12:00–14:00 |

**Same priority:** when two entries with the same priority apply at the same time on the same screen, the entry **added first** plays and the other one does not play at all during that time (playlists are not mixed). The panel warns you about this when you save the entry, and in the calendar when you select the entry. If the new entry should win, give it a higher priority.

> **Tip:** Schedule announcements as separate entries with a higher priority instead of editing the main playlist. When the announcement period ends, the screen automatically returns to its regular content.

## Groups and subgroups

Content assigned to a group also applies to its subgroups: an entry for “Building A” works on screens in “Building A / Reception”. An entry for a subgroup or a single device with a higher priority can override it on selected screens.

## If nothing changed on the screen

Wait 3 minutes. If still nothing, check:

1. whether the playlist has an entry for this screen (or its group),
2. whether the entry applies right now: days, times, period, and **Active** selected,
3. whether another entry with a higher or the same priority is playing at that time (you can see this in the calendar; with the same priority, the entry added first wins),
4. whether the media items are outside their validity dates or still in the **Processing** state.
