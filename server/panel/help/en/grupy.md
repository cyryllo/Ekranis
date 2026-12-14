---
title: Screen groups
summary: Organizing screens into a tree of groups (buildings, floors, locations) and assigning content to whole groups.
icon: layers
audience: admin
order: 130
---
# Screen groups

Groups organize your screens, e.g. “Whole company → Building A → Reception”. Content scheduled for a group plays on all of its screens **and in its subgroups**, so one schedule entry is enough instead of a dozen.

![Screen groups](../../static/panel/help/en/grupy.png)

1. **Structure**: the group tree with the number of screens. Click a group to see its details.
2. **Content assigned to the group**: schedule entries for this group and those inherited from parent groups (the **Source** column); **Add entry** creates a new one.
3. **Assign screens to the group**: select screens (Ctrl or Cmd + click selects several) and click **Assign**. The **Screens directly in the group** list has an **Unassign** button next to each screen.

## New group

### Step 1. Create the group

In the **New group** section, enter a **Name**, choose the parent group in the **Parent group** field (or “(top level)”), and click **Create group**.

### Step 2. Assign screens

On the group page, in **Assign screens to the group**, select the screens and click **Assign**.

### Step 3. Schedule content

Click **Add entry**: the schedule form opens with the group already selected. Details are in [Schedule](harmonogram.md).

## Screen display hours

Outside display hours, screens are turned off: a TV goes into standby (HDMI-CEC) and a monitor gets a sleep signal. This saves power and the screens themselves. In the morning, the screen turns itself back on and keeps playing.

![Screen display hours in a group](../../static/panel/help/en/godziny-pracy.png)

1. The display hours **windows** for this group. Several windows add up, e.g. Mon–Fri 07:00–19:00 and Sat 09:00–14:00.
2. **Days**: select the days of the week.
3. **On at / Off at**: pick a time from the list (every 15 minutes) or type it, e.g. `730` or `7.30` (it becomes 07:30). A window can span midnight, e.g. 22:00–06:00.
4. **Add window**. Screens get the change within a minute.

### Step 1. Set the hours for a group

On the group page, in the **Screen display hours** card, select the days, enter **On at** and **Off at**, and click **Add window**. It is easiest to set them once for the top-level group, e.g. “Whole company”.

To change an existing window, click **Edit** in its row: the form fills in with its days and times. Adjust them and click **Save changes** (or **Cancel**). **Delete** removes the window.

### Step 2. Exceptions for subgroups and single screens

A subgroup without its own windows inherits them from the nearest group above (the card shows where they come from). A subgroup's own windows replace the inherited ones, e.g. the cafeteria 06:00–16:00. A single screen can have its own windows on the device page, **Schedule** tab.

> **Tip:** A group without display hours (and without any in the groups above it) means the screens run around the clock. A screen in several groups with display hours is on when any of them turns it on.

> **Note:** The screen turns itself off on its own, by its own clock, even when the server is unavailable. A screen that is turned off does not send screenshots or player alerts.

## Good practices

- Arrange groups by location (building, floor, room), not by content: content changes more often than a screen's location.
- A screen can belong to several groups, e.g. “Reception” and “Portrait screens”.
- **Rename** (the field and button at the top of the group page) does not affect the schedule. **Delete** is only possible once the group has no subgroups; screens from a deleted group stay, just no longer assigned to it.
