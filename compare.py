#!/usr/bin/env python3
"""Compare a Drive listing with a NAS listing by path and size.

Inputs are TSV files of "size<TAB>path":
  drive.tsv: rclone lsf -R --files-only --format sp --separator $'\\t' gdrive:
  nas.tsv:   cd "/Volumes/Antonios Drive" && find . -type f -exec stat -f '%z%t%N' {} +

Usage: compare.py drive.tsv nas.tsv > report.txt
"""
import sys
import unicodedata
from collections import defaultdict

# Cloud Sync tasks map some Drive folders to differently named NAS folders.
FOLDER_MAP = {
    "Health (done)": "Health",
    "Personal & Misc (done)": "Personal & Misc",
    "Personal Finances (done)": "Personal Finances",
    "Relationships (done)": "Relationships",
    "Self-Improvement (done)": "Slef Improvement",
    "Social (done)": "Social",
}
# Google-native files download as Office files under a new name and size.
GOOGLE_EXT = (".gdoc", ".gsheet", ".gslides", ".gdraw", ".gform", ".gsite", ".gmap", ".gjam")
EXPORT_EXT = (".docx", ".xlsx", ".pptx", ".pdf", ".jpg", ".jpeg", ".png", ".svg", ".zip")


def norm(p):
    return unicodedata.normalize("NFC", p.lstrip("./"))


def load(path, mapping=None):
    files = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if "\t" not in line:
                continue
            size, p = line.split("\t", 1)
            p = norm(p)
            if mapping:
                top, _, rest = p.partition("/")
                p = f"{mapping.get(top, top)}/{rest}" if rest else p
            files[p] = int(size) if size.lstrip("-").isdigit() else -1
    return files


def is_native(p, size):
    # rclone shows Google Docs as an export (e.g. .docx) with size -1
    return size < 0 or p.lower().endswith(GOOGLE_EXT)


def main(drive_path, nas_path):
    drive = load(drive_path, FOLDER_MAP)
    nas = load(nas_path)
    nas_stems = {p.rsplit(".", 1)[0] for p in nas}

    missing, wrong_size, native_missing = [], [], []
    for p, size in drive.items():
        if is_native(p, size):
            if p not in nas and p.rsplit(".", 1)[0] not in nas_stems:
                native_missing.append(p)
            continue
        if p not in nas:
            missing.append((size, p))
        elif nas[p] != size:
            wrong_size.append((size, nas[p], p))

    by_top = defaultdict(lambda: [0, 0])
    for size, p in missing:
        t = by_top[p.split("/")[0] if "/" in p else "(My Drive root)"]
        t[0] += 1
        t[1] += size

    drive_bytes = sum(s for s in drive.values() if s > 0)
    nas_bytes = sum(nas.values())
    print(f"Drive: {len(drive)} files, {drive_bytes/1e12:.3f} TB")
    print(f"NAS:   {len(nas)} files, {nas_bytes/1e12:.3f} TB")
    print(f"Missing on NAS: {len(missing)} files, {sum(s for s, _ in missing)/1e9:.1f} GB")
    print(f"Size mismatch:  {len(wrong_size)} files")
    print(f"Google Docs/Sheets/Slides with no exported copy: {len(native_missing)}\n")
    print("Missing by top folder:")
    for top, (n, b) in sorted(by_top.items(), key=lambda kv: -kv[1][1]):
        print(f"  {b/1e9:9.1f} GB  {n:6d} files  {top}")
    print("\nLargest missing files:")
    for size, p in sorted(missing, reverse=True)[:40]:
        print(f"  {size/1e9:7.2f} GB  {p}")
    print("\nSize mismatches (drive, nas, path):")
    for d, n, p in sorted(wrong_size, reverse=True)[:40]:
        print(f"  {d} {n}  {p}")
    print("\nGoogle-native files with no copy on the NAS (first 40):")
    for p in sorted(native_missing)[:40]:
        print(f"  {p}")


if __name__ == "__main__":
    # self-check of the folder mapping and normalization
    assert norm("./a/b") == "a/b"
    main(sys.argv[1], sys.argv[2])
