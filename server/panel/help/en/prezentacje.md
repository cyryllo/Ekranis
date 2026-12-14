---
title: PowerPoint and PDF presentations
summary: Uploading PPTX and PDF files, converting to a video or separate slides, slide duration, conversion errors.
icon: file
audience: all
order: 30
---
# PowerPoint and PDF presentations

You upload presentations just like other files. The server converts them into media for the screens on its own: an **MP4 video** (one item in a playlist) or **separate slides** (each slide is an image, and the panel creates a playlist from them right away).

## Uploading a presentation

### Step 1. Choose what to create

In the **Media library**, next to the **Choose files** button:

![Presentation settings when uploading](../../static/panel/help/en/prezentacje-ustawienia.png)

1. **Presentation as**:
   - **MP4 video** (default): the whole presentation becomes a single video. It is easy to move between playlists.
   - **Separate slides**: each slide on its own; later you can delete, reorder and change the duration of individual slides.
2. **slide … s**: how many seconds to show each slide (2–600, default 10).

### Step 2. Upload the file

Click **Choose files** and select a PPTX, PPT, PPS, ODP or PDF file. If you also fill in **Create playlist**, the result goes into a playlist with that name (and if such a playlist already exists, it is appended to it).

### Step 3. Wait for the conversion

A **Converting…** card appears in the library. Conversion takes from several seconds to a few minutes, depending on the number of slides. The page refreshes on its own, and the finished video or slides appear in the library (by default in the “Presentations” folder).

![Conversion card and conversion error](../../static/panel/help/en/prezentacje-konwersja.png)

## Changing the slide duration, or a video instead of slides

Slides change too fast, or you would rather have separate slides instead of a video? You don't need to upload the presentation again.

### Step 1. Open a media item created from the presentation

In the **Media library**, click the video or any slide created from the presentation. The media item page has a **Source presentation** card with the current settings.

![Source presentation card](../../static/panel/help/en/prezentacje-zmiana.png)

### Step 2. Choose the new settings

Choose the **Result** (MP4 video or separate slides) **(1)** and the **Slide duration** **(2)**, then click **Convert again** **(3)**.

### Step 3. Wait

A **Converting…** card appears in the library. Until it finishes, screens keep playing the current version. Then the new version replaces the old one **in all playlists, in the same position** (with the same expiry dates), and the old one disappears from the library.

> **Note:** Converting again uses the original file stored on the server. If the presentation was removed from the conversion list after an error (**Delete**), the original is gone and you have to upload it again.

## Good to know

- The screen shows slides the way they look in slide show mode, but **without animations, transitions or sound**: each slide is a still image. If animations matter, in PowerPoint choose *File → Export → Create a Video* and upload the finished video.
- A portrait presentation (e.g. an A4 poster in PDF) produces a portrait 1080×1920 video.
- The original presentation file is stored on the server and included in backups.

## When the conversion fails

The card shows **Conversion failed** with the reason, plus the **Try again** and **Delete** buttons.

| Reason | What to do |
| --- | --- |
| password-protected file | save the presentation without a password and upload it again |
| damaged file | open it in PowerPoint, save it as a new file and upload it |
| slides look different than in PowerPoint (fonts) | report it to IT: the server can be given the missing company fonts |
