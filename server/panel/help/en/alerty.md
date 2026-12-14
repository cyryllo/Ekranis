---
title: Alerts and email notifications
summary: When a screen lands on the problem list, when an email goes out, quiet hours, and email setup.
icon: bell
audience: admin
order: 140
---
# Alerts and email notifications

Every minute, the server checks the status of each screen. A problem that lasts longer than its threshold goes to **Alerts** and (if email is set up) sends a single email. When the problem clears, a “resolved” email follows.

## Alert list

In the menu, click **Alerts**. The counter next to the menu item shows the number of screens with a problem.

![Alerts](../../static/panel/help/en/alerty.png)

1. **Active**: current problems, with **Restart player** and **Sync** buttons.
2. **Alert history**: resolved problems and how long they lasted.
3. **Events**: everything the screens reported (approvals, restarts, self-repairs).

## When an email goes out

| Problem | Email after |
| --- | --- |
| Offline (no report) | 5 min without a report |
| Player not working, frozen picture, HDMI disconnected | 2 min |
| Undervoltage, high temperature | 5 min |
| Black picture, low disk space | immediately |
| Incomplete sync | 30 min |

**Quiet hours** (22:00–06:00 by default): at night, only critical (red) problems are sent. The rest wait until morning. A muted screen (see [Devices](urzadzenia.md#muting-alerts)) sends no emails at all.

## Email settings

### Step 1. Open the settings

**Settings → Email notifications** (or **Email settings** on the alerts page).

![Email settings](../../static/panel/help/en/poczta.png)

### Step 2. Enter the SMTP server

**SMTP host**, **Port** (usually 587 with STARTTLS or 465 with SSL), **Encryption**, **SMTP user** and **SMTP password** (an empty password means “no change”), **Sender address** and **Sender name**.

### Step 3. Recipients and quiet hours

**Alert recipients**: one address per line. Check **Quiet hours** and set **Quiet from** / **Quiet until**.

### Step 4. Save and send a test

Click **Save**, then in the test section click **Send test** to your own address (the test uses the saved settings). The last email sent and any mail server error are shown on this page.

> **Tip:** An empty “SMTP host” field turns sending off. Alerts are still shown in the panel.
