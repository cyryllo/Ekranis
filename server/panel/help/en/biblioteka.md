---
title: Media library
summary: Uploading videos and images, folders, preview, expiry dates and deleting media items.
icon: image
audience: all
order: 20
---
# Media library

The library holds all files that can be shown on screens. You upload each file once and then use it in as many playlists as you like.

## Which files you can upload

| Type | Formats | Recommendations |
| --- | --- | --- |
| Images | JPG, PNG, GIF, WEBP | 1920×1080 for landscape screens, 1080×1920 for portrait screens |
| Videos | MP4, MOV, MKV, WEBM | Full HD (1080p); 4K videos may stutter; sound is not played |
| Presentations | PPTX, PPT, PPS, ODP, PDF | converted into a video or separate slides, see [Presentations](prezentacje.md) |

## Uploading files

### Step 1. Open the Media library

In the menu on the left, click **Media library**.

### Step 2. Set the folder and (optionally) a playlist

![File upload area](../../static/panel/help/en/biblioteka-wgrywanie.png)

1. **Folder** keeps the library organized, e.g. “Cafeteria”, “HR announcements”. You can leave the field empty.
2. **Create playlist**: if you enter a name, a playlist is created right away from the uploaded files, ordered by file name. This is handy when you upload a whole set at once.
3. Click **Choose files** or drag files from your computer onto the dashed area. You can select many files at once.

### Step 3. Wait for “Ready”

After upload, the media item briefly has the status **Processing**: the server reads its duration and resolution and creates a thumbnail. A video larger than the screen profile (1920×1080 by default, e.g. a 4K video) is also scaled down, which takes a few minutes for a long video, see [Devices](urzadzenia.md#display-profiles). The page refreshes on its own and the status changes to **Ready**. Only ready media items can be added to a playlist.

> **Tip:** Uploading the same file a second time does not create a copy. The panel recognizes it and shows the name it already has in the library.

## Browsing and preview

![Library with folders and thumbnails](../../static/panel/help/en/biblioteka-siatka.png)

1. **Folders** on the left filter the library. The number next to a folder is the number of media items in it.
2. **All / Video / Images** narrows the view to a file type. The search box at the top searches by name and tags.
3. **Click a thumbnail** to see the media item in a large window: a video plays and you can seek through it, an image is shown at full size. Close the window with the Esc key, the × button or by clicking outside it.

![Video preview in a window](../../static/panel/help/en/biblioteka-podglad.png)

Clicking the **name** of a media item opens its page: a large preview, the description, and the playlists that use it.

## Expiry dates and description

### Step 1. Open the media item page

Click the name of the media item in the library or **Edit** in the preview window.

### Step 2. Set the dates and save

![Media item page with expiry dates](../../static/panel/help/en/material-edycja.png)

1. **Name**, **Folder** and **Tags** help you find the media item later.
2. **Valid from** and **Valid until**: outside this period the media item does not play, even if it is in a playlist. This is useful for campaigns and announcements with a deadline, because you don't have to remember to take them down.
3. Click **Save**.

## Deleting a media item

On the media item page, click **Delete item**. The button is disabled as long as the media item is in any playlist. The **Where it is used** section shows these playlists and, under each one, its schedule entries (screen or group, days and hours); clicking leads to the playlist or the entry.

First remove the media item from these playlists (on the playlist page). Deleting the schedule entry alone is not enough: the item stays in the playlist, and the playlist can be scheduled again.

The server deletes the file of a deleted media item from the disk by itself after two days, when the screens certainly no longer need it.

> **Note:** Deleting from the library does not delete the file from backups, so an administrator can help you undo a mistake.
