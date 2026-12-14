---
title: Backups and NAS
summary: Daily backups, on-demand backups, restoring the database, off-server backups to a NAS (SMB or SSH).
icon: download
audience: admin
order: 150
---
# Backups and NAS

Every night (around 2:30), the server makes a backup of the **database** (screens, playlists, schedule, users, settings), the **configuration** (including the certificate key), the library **files**, and the **original presentations**. Database backups are kept for 14 days; files are copied incrementally.

Everything is in **Settings → Backups**.

![Backups](../../static/panel/help/en/kopie-stan.png)

1. **Status**: the last backup, the next automatic one, and disk space. A warning appears when the last backup is older than 36 h or when there is no off-server backup.
2. **Back up now**: e.g. before bigger changes.
3. **Available backups**: date, type (automatic, manual, before restoring), who started it, size.
4. **Operation history**: results with a log; it survives a restore.

## Restoring the database

### Step 1. Choose a backup

In the **Available backups** list, find a backup from before the problem.

### Step 2. Confirm

Type the word **RESTORE** in the field next to the backup and click **Restore**.

### Step 3. Wait

The server first backs up the current database (type “before restoring”), so the restore can be undone. Then it replaces the database. The panel is unavailable for about half a minute, and then you need to log in again. Meanwhile, screens keep playing from their local storage.

> **Note:** A restore undoes **all** changes made in the panel since the backup (playlists, schedule, users). Files and configuration are restored on the server, following the server guide.

## Off-server backup (NAS)

A backup on the same disk does not protect you from a disk failure. After each backup, the server can send everything to a NAS; nothing is ever deleted on the NAS.

![NAS settings](../../static/panel/help/en/kopie-nas.png)

### Step 1. Choose the type

- **SMB share** (Windows, Synology, QNAP, OpenMediaVault): **Share** in the form `//server/share`, **Folder in the share**, **User**, **Password**, and optionally **Domain**, **Port** (445), and **SMB version**.
- **rsync over SSH**: **Server (NAS)**, **SSH port** (22), **User**, and **Directory on the NAS**.

### Step 2. Save

Click **Save**. The SMB password is stored only on the server; the panel just shows “the password is stored on the server”. With SSH, the server generates its own key and shows its **public part**: add it on the NAS to `~/.ssh/authorized_keys` of the backup user (in OpenMediaVault: Users → public keys).

### Step 3. Test the connection

Click **Test connection**: the server writes and deletes a test file on the NAS. The result appears in the “Last connection test” row. Then **Upload now (new backup)** makes a new backup and sends it to the NAS.

| Message | What to do |
| --- | --- |
| nie udało się zamontować … (Permission denied) (mount failed) | check the user, password, and domain; write permission to the share |
| could not connect | the address, the port, whether the NAS is on and reachable from the server |
| połączenie SSH nieudane: Permission denied (publickey) (SSH connection failed) | the public key has not been added on the NAS |
| brak pakietu cifs-utils (cifs-utils package missing) | ask the server administrator to install it |
