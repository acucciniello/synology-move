#!/usr/bin/env python3
"""Copy every photo/video in Antonio's Immich "B-Roll" album into the NAS
B-Roll folder, so editors can reach it like a Google Drive folder.

Opt-in only: nothing leaves the private library unless it is in the album.
Runs as root from DSM Task Scheduler (every 15 min). Stdlib only.

Env:
  IMMICH_API_KEY   (required) API key from Immich > Account Settings > API Keys
  IMMICH_URL       default http://127.0.0.1:2283
  BROLL_ALBUM      default B-Roll
  BROLL_DEST       default /volume1/Content/B-Roll/From iPhone
  IMMICH_DATA_DIR  host path of the container's /data, default /volume1/docker/immich/library
  BROLL_LOG        default /volume1/Content/_automation/broll_sync.log
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

URL = os.environ.get("IMMICH_URL", "http://127.0.0.1:2283").rstrip("/")
KEY = os.environ.get("IMMICH_API_KEY", "")
ALBUM = os.environ.get("BROLL_ALBUM", "B-Roll")
DEST = Path(os.environ.get("BROLL_DEST", "/volume1/Content/B-Roll/From iPhone"))
DATA = os.environ.get("IMMICH_DATA_DIR", "/volume1/docker/immich/library").rstrip("/")
LOG = os.environ.get("BROLL_LOG", "/volume1/Content/_automation/broll_sync.log")


def log(msg):
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(URL + path, data=data, method=method)
    req.add_header("x-api-key", KEY)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode() or "null")


def album_assets(album_id, count):
    assets = []
    try:
        a = api("GET", f"/api/albums/{album_id}")
        assets = a.get("assets") or []
    except Exception as e:  # noqa: BLE001
        log(f"albums/{album_id} read failed ({e}); trying search")
    if len(assets) >= count:
        return assets
    assets, page = [], 1
    while page:
        res = api("POST", "/api/search/metadata", {"albumIds": [album_id], "page": page, "size": 250})
        block = (res or {}).get("assets", {})
        assets.extend(block.get("items", []))
        nxt = block.get("nextPage")
        page = int(nxt) if nxt else None
    return assets


def host_path(original_path):
    if original_path.startswith("/data/"):
        return DATA + original_path[len("/data"):]
    if original_path.startswith("/usr/src/app/upload/"):
        return DATA + original_path[len("/usr/src/app/upload"):]
    return None  # external-library file: already on the NAS, nothing to copy


def safe(name):
    bad = '<>:"/\\|?*'
    return "".join("_" if c in bad else c for c in name).strip() or "file"


def copy(src, dst):
    tmp = dst.with_name("." + dst.name + ".part")
    r = subprocess.run(["cp", "--reflink=auto", "-p", str(src), str(tmp)], capture_output=True)
    if r.returncode != 0:
        shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def main():
    if not KEY:
        log("ERROR: IMMICH_API_KEY not set")
        return 2
    albums = api("GET", "/api/albums") or []
    match = [a for a in albums if (a.get("albumName") or "").strip().lower() == ALBUM.lower()]
    if not match:
        log(f"ERROR: album '{ALBUM}' not found (saw {len(albums)} albums)")
        return 1
    alb = match[0]
    assets = album_assets(alb["id"], alb.get("assetCount", 0))
    copied = skipped = ext = missing = 0
    for a in assets:
        hp = host_path(a.get("originalPath") or "")
        if hp is None:
            ext += 1
            continue
        src = Path(hp)
        if not src.exists():
            missing += 1
            log(f"missing on disk: {hp}")
            continue
        when = (a.get("localDateTime") or a.get("fileCreatedAt") or "")[:10] or "unknown-date"
        sub = DEST / (when[:7] if len(when) >= 7 else "unknown")
        sub.mkdir(parents=True, exist_ok=True)
        dst = sub / safe(f"{when} {a.get('originalFileName') or src.name}")
        if dst.exists() and dst.stat().st_size == src.stat().st_size:
            skipped += 1
            continue
        copy(src, dst)
        copied += 1
        log(f"copied {dst.relative_to(DEST)}")
    log(f"album '{ALBUM}': {len(assets)} items, copied {copied}, already there {skipped}, "
        f"external {ext}, missing {missing}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e!r}")
        sys.exit(1)
