#!/usr/bin/env python3
"""Replace the Zapier "new Notion ticket -> Google Drive folder" Zap.

Runs ON the Synology (DSM Task Scheduler, every 5 minutes). For each new page in the
Investarters Videos database that has no NAS folder yet, it:
  1. creates /Content/Videos/<YYYY-MM-DD> - <ticket name>/{Raw Footage,Edits,Final}
  2. (optional) creates a Synology share link to the Raw Footage folder (gofile.me / QuickConnect)
  3. writes that link to the ticket's "NAS Folder" property in Notion

Zap step-by-step equivalent:
  1. Notion "New Data Source Item"     -> query for tickets with an empty link column
  2. Google Drive "Create Folder"      -> mkdir on the NAS (named after the ticket title)
  3. Notion "Find Data Source Items"   -> not needed, we already have the page id
  4. Notion "Update Data Source Item"  -> set the link column + Assigned To = Antonio

Nothing is exposed to the internet: the NAS polls Notion, Notion never calls the NAS.

  python3 notion_folder_sync.py            # normal run
  python3 notion_folder_sync.py --dry-run  # show what it would do
  python3 notion_folder_sync.py --backfill # also older tickets (ignores lookback window)
"""
import argparse, datetime as dt, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import AnyLinker, LocalSynology, Notion, Synology, load_config, load_state, safe_name, save_state, setup_logging


def title_of(page):
    for prop in page["properties"].values():
        if prop["type"] == "title":
            return "".join(t["plain_text"] for t in prop["title"])
    return "Untitled"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--backfill", action="store_true")
    args = ap.parse_args()

    cfg = load_config()
    log = setup_logging(cfg)
    state = load_state(cfg)
    folders = state.setdefault("ticket_folders", {})  # page_id -> folder path

    notion = Notion(os.environ[cfg["notion_token_env"]])
    prop = cfg.get("notion_link_property", "Raw Footage")  # the column editors click
    # Empty link, or an old smb:// placeholder that should be upgraded to a clickable share link.
    needs_link = {"or": [{"property": prop, "url": {"is_empty": True}}]}
    if cfg.get("synology_share_links"):
        needs_link["or"].append({"property": prop, "url": {"starts_with": "smb://"}})
    flt = {"and": [needs_link]}
    if not args.backfill:
        since = (dt.datetime.utcnow() - dt.timedelta(days=cfg["notion_lookback_days"])).isoformat() + "Z"
        flt["and"].append({"timestamp": "created_time", "created_time": {"on_or_after": since}})
    pages = notion.query(cfg["notion_database_id"], {"filter": flt})
    log.info("folder-sync: %d ticket(s) without a NAS folder", len(pages))
    if not pages:
        return

    videos_root = Path(cfg["content_root"]) / cfg["videos_dir"]
    syno = None
    if cfg.get("synology_share_links") and not args.dry_run:
        linkers = []
        try:
            linkers.append(LocalSynology(log))
        except Exception as e:
            log.warning("local share links unavailable: %s", e)
        if os.environ.get(cfg["synology_user_env"]) and os.environ.get(cfg["synology_pass_env"]):
            try:
                linkers.append(Synology(cfg["synology_url"], os.environ[cfg["synology_user_env"]],
                                        os.environ[cfg["synology_pass_env"]]))
            except Exception as e:
                log.warning("DSM login failed (password method skipped): %s", e)
        syno = AnyLinker(linkers, log) if linkers else None
        if not syno:
            log.warning("share links disabled this run")

    for page in pages:
        pid, title = page["id"], title_of(page).strip()
        if not title:
            continue  # still being typed; pick it up next run once it has a name
        try:
            sync_page(page, pid, title, cfg, args, folders, state, videos_root, syno, notion, prop, log)
        except Exception as e:  # one bad ticket must never stop the others
            log.error("ticket '%s' failed: %s", title, e)


def sync_page(page, pid, title, cfg, args, folders, state, videos_root, syno, notion, prop, log):
    folder = Path(folders[pid]) if pid in folders else None
    if folder is None:
        day = page["created_time"][:10]
        folder = videos_root / f"{day} - {safe_name(title)}"
        if folder.exists() and pid not in folders.values():
            folder = folder.with_name(folder.name + f" [{pid[:6]}]")
    raw = folder / cfg["ticket_subfolders"][0]
    log.info("%s ticket '%s' -> %s", "WOULD create" if args.dry_run else "create", title, folder)
    if args.dry_run:
        return

    for sub in cfg["ticket_subfolders"]:
        (folder / sub).mkdir(parents=True, exist_ok=True)
    (folder / ".ticket.json").write_text(json.dumps(
        {"notion_page_id": pid, "notion_url": page["url"], "title": title}, indent=2))
    folders[pid] = str(folder)
    save_state(cfg, state)

    link = None
    if syno:
        dsm_path = "/" + str(raw.relative_to(cfg["synology_volume_prefix"]))
        try:
            link = syno.share_link(dsm_path)
        except Exception as e:
            log.warning("share link failed for %s: %s", dsm_path, e)
    if not link:
        rel = raw.relative_to(cfg["content_root"]).as_posix()
        link = cfg["fallback_link_base"].rstrip("/") + "/" + rel.replace(" ", "%20")
    notion.set_url(pid, prop, link, cfg.get("notion_assign_to_user_id"))
    # Same link in the column editors already use (the Zap used to fill this with a Drive link).
    for extra in cfg.get("notion_extra_link_properties", []):
        if extra != prop:
            notion.set_url(pid, extra, link)
    log.info("  linked: %s", link)


if __name__ == "__main__":
    main()
