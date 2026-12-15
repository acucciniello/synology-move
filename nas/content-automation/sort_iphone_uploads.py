#!/usr/bin/env python3
"""Auto-sort new iPhone videos from Synology Photos backup into the Content inbox.

Runs ON the Synology (Task Scheduler, every 15 minutes). Synology Photos keeps backing up the
whole camera roll as usual; this script only adds hard links (zero extra disk space) so the
Photos library is never moved or touched:

  _Inbox/iPhone/Videos/2026-12/IMG_1234.MOV
  _Inbox/iPhone/Screen Recordings/2026-12/RPReplay_Final123.MP4
  _Inbox/iPhone/Photos/2026-12/...            (only if include_photos = true)

Clips you send to a specific ticket with the "Send to Ticket" iPhone Shortcut skip the inbox
and land straight in that ticket's Raw Footage folder (see shortcuts/send-to-ticket.md).
"""
import argparse, datetime as dt, os, shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_config, load_state, save_state, setup_logging

VIDEO = {".mov", ".mp4", ".m4v", ".hevc", ".avi"}
PHOTO = {".heic", ".jpg", ".jpeg", ".png", ".dng", ".webp"}


def category(path, include_photos):
    name, ext = path.name.lower(), path.suffix.lower()
    if ext in VIDEO:
        if name.startswith(("rpreplay", "screenrecording", "screen recording")):
            return "Screen Recordings"
        return "Videos"
    if include_photos and ext in PHOTO:
        return "Photos"
    return None


def place(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    n = 1
    while dst.exists():
        if dst.stat().st_ino == src.stat().st_ino:
            return dst  # already linked
        dst = dst.with_name(f"{dst.stem}_{n}{dst.suffix}")
        n += 1
    try:
        os.link(src, dst)  # same volume -> no extra space
    except OSError:
        shutil.copy2(src, dst)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = load_config()
    log = setup_logging(cfg)
    state = load_state(cfg)
    last = state.get("iphone_last_scan", 0.0)
    started = dt.datetime.now().timestamp()

    src_root = Path(cfg["iphone_backup_dir"])
    inbox = Path(cfg["content_root"]) / cfg["iphone_inbox_dir"]
    moved = 0
    for dirpath, dirnames, files in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if not d.startswith(("@", "."))]  # skip @eaDir thumbnails
        for f in files:
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except FileNotFoundError:
                continue
            # ctime = when it arrived on the NAS, so old clips backed up late still get picked up
            if max(st.st_mtime, st.st_ctime) <= last:
                continue
            cat = category(p, cfg.get("include_photos", False))
            if not cat:
                continue
            month = dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m")
            dst = inbox / cat / month / p.name
            if args.dry_run:
                log.info("WOULD link %s -> %s", p, dst)
            else:
                log.info("link %s -> %s", p.name, place(p, dst))
            moved += 1

    if not args.dry_run:
        state["iphone_last_scan"] = started
        save_state(cfg, state)
    log.info("iphone-sort: %d new file(s)", moved)


if __name__ == "__main__":
    main()
