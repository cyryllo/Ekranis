---
title: Users, roles and audit log
summary: Creating accounts, passwords, roles, limiting an operator to selected screen groups, blocking access, and the audit log.
icon: sliders
audience: admin
order: 160
---
# Users, roles and audit log

## New account

### Step 1. Open the user list

**Settings → Users and roles**.

![Users and roles](../../static/panel/help/en/uzytkownicy.png)

### Step 2. Create the account

In the **New user** section, enter a **Username** and a **Password** (at least 10 characters), choose a **Role**, and click **Add user**:

- **Content operator**: library, playlists, schedule, and dashboard, with no access to devices or settings;
- **Administrator**: everything.

If the operator should handle only some of the screens (e.g. one building), check **Limit to groups** right away and choose their groups; see [below](#restricting-to-groups).

Give the username and password to the person, preferably through a separate channel.

### Step 3. Changing the role and blocking

In the **Users** list (username, role, status, last login), the **Change to operator** / **Change to administrator** buttons change the role, and **Block** cuts off access (e.g. when someone leaves). A blocked account cannot log in, but its audit log entries remain; **Unblock** restores access.

## Passwords

- **Your own password** can be changed by everyone (administrator and operator): click your username in the bottom left corner, on the **My account** page enter the **Current password**, the **New password** twice, and click **Change password**. Your session continues; you do not have to sign in again.
- **Someone else's password** (e.g. when they forgot theirs) is set by an administrator: in the **Users** list, click **Set password** next to the account, enter the new password twice and click **Save password**. Give it to the person; they can change it themselves on the **My account** page.

A password has at least 10 characters and cannot be too simple or similar to the username. Every password change is recorded in the audit log (without the password itself).

> **Tip:** The password of the account created when installing the server (`createsuperuser`) can be changed only on the **My account** page, after signing in to that account.

## Restricting to groups

Without a limit, a content operator sees and changes all screens. With the **Limit to groups** option, they work only on the screens of the selected groups (including their subgroups):

| Part of the panel | What an operator limited to groups can do |
| --- | --- |
| Dashboard | sees only their own screens and their events |
| Schedule | chooses only their own groups and screens; adds, changes, and deletes entries for them; sees entries from parent groups (e.g. “Whole company”) but cannot change them |
| Playlists | creates new ones and schedules any playlist on their screens; changes only those that play exclusively on their screens (or nowhere), and can view the rest |
| Library | sees the whole library and uploads files; changes the description and dates only for media items that do not play on other operators' screens |

### Step 1. Turn on the limit

In the **Users** list, in the **Screens** column, click **Change** next to the operator's account, check **Limit to groups** and choose their groups, then click **Save**. For a new account, the same fields are in the **New user** section.

### Step 2. Check

The **Screens** column shows the selected groups, and after logging in, the operator sees them under their username in the menu. The change takes effect immediately and is recorded in the audit log.

> **Note:** An administrator always sees everything, so the limit applies only to operators (it is removed when the role is changed to administrator). If you delete the group an operator was limited to and they had no other groups, they will not see any screens until you choose a new group for them.

## Audit log

The **Audit log** (menu → System) shows every change made in the panel: who, what, and when, with filters by person and object type, plus search. Screen reports do not go into the log, only actions by people.

![Audit log](../../static/panel/help/en/dziennik.png)

> **Tip:** For a question like “who took down this announcement?”, filter the log by the **Playlist** or **Schedule** type and type the playlist name in the search box.
