# Google Drive → Synology migration

Goal: everything from Google (Drive 8.66 TB, Photos 1.05 TB) on the NAS, verified, so the paid
Google storage plan can be cancelled. Nothing in Google gets deleted until the checklist at the
bottom is all ticked.

## Where things stand (2026-12-15)

| Piece | How | Status |
|---|---|---|
| My Drive, 13 top folders | DSM **Cloud Sync**, one task per folder, *download remote changes only*, into shared folder `Antonios Drive` | Done, up to date |
| Files Cloud Sync skipped | names with `/ : ?` or ending in `.`/space, plus Google Docs with no Office copy (3,336 paths, ~685 GiB) | `gapfill` container copying into `Antonios Drive/_gapfill` |
| Google Photos | Google Takeout, 50 GB zips, downloaded *by the NAS* through `takeout-browser` | Downloading into `Antonios Drive/Google Photos Takeout` |
| Shared drives (HHH ×3) | Owned by House Hack Helpers, not counted in this account's storage | Out of scope |

Why Cloud Sync missed files: it applies Windows filename rules, so anything named like
`Week of 8/10/26`, `Calling Probates 4:22:25` or `TCNJ Economics ` (trailing space) is silently
skipped. rclone writes those names fine on the NAS.

## Tools in this folder

- `../compare.py`: diff a Drive listing against a NAS listing by path and size.
  - Drive side: `rclone lsf -R --files-only --format sp --separator $'\t' gdrive:` (read-only token).
  - NAS side: list through the DSM File Station API, **not** the Mac's SMB mount. Over Tailscale
    from far away, SMB `stat` times out and silently drops thousands of files.
  - Names are compared after stripping punctuation, and a file counts as present if the same
    name+size exists anywhere on the NAS (Drive has many duplicate copies).
- `../takeout-browser/compose.yaml`: Firefox running on the NAS (jlesage/firefox, HTTPS on :5800).
  Downloads go straight to the NAS at its own line speed (~37 MB/s vs ~1.3 MB/s through the Mac).
- `../gapfill/compose.yaml`: one-off `rclone copy --files-from` of the skipped files. The list and
  `rclone.conf` live in `Antonios Drive/_gapfill-config/` on the NAS (not in git: private).

## Proposed NAS layout

Keep it to four shared folders. Moves *inside* a shared folder are instant; moves *between* shared
folders copy the data, so decide the top level once and reorganise inside it later.

```
Content/            active video production (owned by the content automation)
  Videos/YYYY-MM-DD - Ticket/{Raw Footage,Edits,Final}
  B-Roll/           clip library
  _Inbox/iPhone/    phone uploads waiting to be sorted
Archive/            today's "Antonios Drive": the frozen Drive copy + _gapfill merged in
Photos/             extracted Google Photos Takeout; point Immich (already running) at it
Business/           later, if wanted: Business Info and Systems, Real Estate, DFD, finances
```

Old finished footage (`Archive/Content & Business/Investarters/Videos`, `YouTube/Done`, …) can stay
in Archive. Only new work goes in `Content/`, so the automation and the archive never collide.

## Before cancelling Google storage

1. `gapfill` finished: `_gapfill-config/gapfill.log` ends with `Errors: 0`, or only the known
   ones (dead shortcuts, one download-blocked doc).
2. Re-run the comparison: nothing missing except the known items.
3. All Takeout zips downloaded, each zip's index readable, then extracted into `Photos/`.
4. **A second copy of the NAS exists** (Hyper Backup to a USB drive or a cloud bucket). Until
   then, Google is the only backup, so don't delete it.
5. Then delete from Drive, empty the trash, wait for the quota to drop, and downgrade.
