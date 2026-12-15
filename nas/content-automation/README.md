# Content automation on the Synology

Two jobs replace Google Drive for the content workflow:

| Job | Replaces | Runs |
|---|---|---|
| `notion_folder_sync.py` | Zapier "new Notion ticket > Drive folder" Zap | every 5 min |
| `sort_iphone_uploads.py` | manually dragging iPhone clips into Drive | every 15 min |

Plus the iPhone Shortcut in [`shortcuts/send-to-ticket.md`](../../shortcuts/send-to-ticket.md)
to send a clip straight into a ticket's folder.

## NAS layout
```
/volume1/Content/
  Videos/
    2026-12-15 - Buying your first airbnb/
      Raw Footage/   <- you (or the Shortcut) drop clips here
      Edits/         <- editor drafts
      Final/         <- exported final
      .ticket.json   <- links back to the Notion page
  _Inbox/iPhone/
    Videos/2026-12/              <- every new iPhone video (hard links, no extra space)
    Screen Recordings/2026-12/
  .automation/  (state + log)
```

## Install (about 15 minutes)
1. DSM > Package Center: install **Python 3.9** (or newer) and **Synology Photos**.
2. DSM > Control Panel > Shared Folder: create `Content` on volume1.
3. Copy this folder to the NAS, e.g. `/volume1/Content/.automation/app/`
   (File Station upload, or `git clone` over SSH).
4. `cp config.example.json config.json` and check `iphone_backup_dir`
   (Synology Photos > Settings > Mobile backup shows the real path).
5. Notion: Settings > Connections > Develop integrations > New internal integration
   "Synology". Copy the token. Open the **Investarters Videos** database > ... >
   Connections > add "Synology".
6. `cp .env.example .env`, fill in the token and DSM user, then `chmod 600 .env`.
7. Test from SSH:
   ```
   python3 notion_folder_sync.py --dry-run
   python3 sort_iphone_uploads.py --dry-run
   ```
8. DSM > Control Panel > Task Scheduler > Create > Scheduled Task > User-defined script,
   run as `root` (or the automation user):
   - every 5 min: `python3 /volume1/Content/.automation/app/notion_folder_sync.py`
   - every 15 min: `python3 /volume1/Content/.automation/app/sort_iphone_uploads.py`

## Share links for your editor
`synology_share_links: true` makes a gofile.me link to each ticket's Raw Footage folder and puts
it in the Notion **NAS Folder** column, so the editor keeps clicking a link like they do today.
Those links only open from outside your tailnet if **QuickConnect** is on
(Control Panel > External Access > QuickConnect). If you would rather keep the NAS
Tailscale-only, set it to `false` and share the NAS with your editor via a Tailscale invite.

## Cutting over from the Zap
1. Run both side by side for a day: the Zap keeps filling **Raw Footage** (Drive),
   this fills **NAS Folder**.
2. Once new tickets get NAS folders, turn the Zap off in Zapier.
3. In `config.json` change `notion_nas_property` from `"NAS Folder"` to `"Raw Footage"`.
   New tickets then get the NAS link in the same column the Zap used, so nothing changes for your editor.

## B-roll library (clips not tied to a ticket yet)
```
/volume1/Content/B-Roll/
  Properties/<full address>/      walkthroughs, before/after, exteriors
  Lifestyle/                       driving, coffee, gym, travel, working at laptop
  Places/<city>/                   skylines, streets, neighborhoods
  Talking Head Extras/             unused takes worth keeping
  Screen Recordings/               Zillow, spreadsheets, apps
  Stock + Downloads/
```
Weekly 10-minute triage: open `_Inbox/iPhone/Videos/<month>` and drag each clip into a ticket's
Raw Footage folder or a B-Roll folder. Anything left there is still safe in Synology Photos.

To find clips later by tag, place or date, add `Content/B-Roll` as a Shared Space folder in
Synology Photos (Synology Photos > Settings > Shared Space). You get search by tags you add,
by map location (your iPhone records GPS), by date, and by detected objects, plus thumbnails.

## Sharing with editors (closest to Google Drive)
Install **Synology Drive Server** on the NAS and turn on **QuickConnect**. Then:
- Right-click a folder > **Share** > copy the link, same as Google Drive. Set it to "Can edit" to let
  them upload.
- Editors who work with you every week get their own DSM account and the free **Synology Drive**
  desktop app. It syncs like Google Drive for desktop.

