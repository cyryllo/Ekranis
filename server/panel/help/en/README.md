# Ekranis help (user guide)

The panel shows these same files under “Help” (bottom left corner): topic tiles, search, and steps with screenshots.
Screenshots are refreshed by `tools/make_help_screenshots.py` (described in the file).

This directory holds the English versions. Each file has the same name as its Polish original in `server/panel/help/`;
if a topic or screenshot has no English version, the panel shows the Polish one.

| Topic | Audience | Summary |
| --- | --- | --- |
| [Getting started](pierwsze-kroki.md) | everyone | Signing in, the menu and the dashboard. Where to start when you open the panel for the first time. |
| [Media library](biblioteka.md) | everyone | Uploading videos and images, folders, preview, expiry dates and deleting media items. |
| [PowerPoint and PDF presentations](prezentacje.md) | everyone | Uploading PPTX and PDF files, converting to a video or separate slides, slide duration, conversion errors. |
| [Playlists](playlisty.md) | everyone | Creating playlists, order, image display time and checking where a playlist plays. |
| [Schedule and priorities](harmonogram.md) | everyone | Which playlist plays on which screens, on which days and at what times. How priorities and groups work. |
| [Frequently asked questions](pytania.md) | everyone | Short answers for common situations: no change on the screen, a black screen, a stuttering video. |
| [Adding a screen](dodawanie-ekranu.md) | administrators | Enrolling a new Raspberry Pi: enrollment file, agent installation, approval. Also many screens at once. |
| [Devices](urzadzenia.md) | administrators | Screen status, screenshots, remote commands (reload, restart), settings, blocking. |
| [Screen groups](grupy.md) | administrators | Organizing screens into a tree of groups (buildings, floors, locations) and assigning content to whole groups. |
| [Alerts and email notifications](alerty.md) | administrators | When a screen lands on the problem list, when an email goes out, quiet hours, and email setup. |
| [Backups and NAS](kopie-zapasowe.md) | administrators | Daily backups, on-demand backups, restoring the database, off-server backups to a NAS (SMB or SSH). |
| [Users, roles and audit log](uzytkownicy.md) | administrators | Creating accounts, administrator and operator roles, blocking access, and the audit log. |

New topic: a file `<name>.md` with the same name as the Polish one and a header (`title`, `summary`, `icon`,
`audience: all|admin`, `order`). Steps: `### Step 1. …`; boxes: `> **Tip:** …` or `> **Note:** …`;
screenshots: `![Caption](../../static/panel/help/en/file.png)`.
