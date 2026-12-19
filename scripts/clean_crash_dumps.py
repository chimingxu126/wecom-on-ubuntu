#!/usr/bin/env python3
"""Delete Bugly crash dumps produced by WeCom/WXWorkWeb inside a Bottles bottle.

A crashing WXWorkWeb can emit ~230 MB .dmp files every few seconds and fill
the disk. Large files are truncated before removal so file managers / safe
delete wrappers do not choke on them.

Usage:
  python3 scripts/clean_crash_dumps.py [--bottle-dir DIR] [--dry-run]
"""
import argparse
import glob
import os
import sys

DEFAULT_BOTTLE = os.path.expanduser(
    "~/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bottle-dir", default=os.environ.get("BOTTLE_DIR", DEFAULT_BOTTLE))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    bottle = os.path.abspath(os.path.expanduser(args.bottle_dir))
    users = os.path.join(bottle, "drive_c", "users")
    patterns = [
        os.path.join(users, "*", "AppData", "Local", "Temp", "Tencent", "WXWork", "Bugly", "reports", "*"),
        os.path.join(users, "*", "AppData", "Local", "Temp", "Tencent", "WXWork", "Bugly", "*"),
    ]
    files = []
    for pat in patterns:
        files.extend(glob.glob(pat))
    files = sorted({p for p in files if os.path.isfile(p)})
    total = 0
    removed = 0
    for p in files:
        try:
            sz = os.path.getsize(p)
        except OSError:
            continue
        total += sz
        if args.dry_run:
            print("would remove %s (%.1f MB)" % (p, sz / 1048576))
            continue
        try:
            if sz > 1048576:
                with open(p, "r+b") as f:
                    f.truncate(0)
            os.remove(p)
            removed += 1
        except Exception as e:
            print("failed to remove %s: %r" % (p, e), file=sys.stderr)
    if args.dry_run:
        print("total: %.1f MB in %d files" % (total / 1048576, len(files)))
    else:
        print("removed %d files, freed %.1f MB" % (removed, total / 1048576))


if __name__ == "__main__":
    main()
