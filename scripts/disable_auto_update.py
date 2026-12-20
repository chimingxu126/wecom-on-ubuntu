#!/usr/bin/env python3
"""Disable WeCom's in-app auto-updater and crash reporters inside a Bottles bottle.

Why this is needed
------------------
Under Wine, WeCom's updater (WXWorkUpgrader.exe) does not cleanly terminate the
old version: it unpacks the new build into a new directory and starts a second
set of CEF processes while the old ones are still alive. Two version trees
logging side by side (e.g. 5.0.16 and 5.0.76) is the tell-tale sign. The doubled
process set drives memory up until systemd-oomd kills the whole Bottles scope.

The crash reporters (crashpad_handler.exe / WeWorkCrashHandler.exe) are a
second, independent problem: each stall writes a tens-of-MB .dmp into
Log/caton_dump3, and that disk I/O makes the stall worse (a feedback loop).

This script renames those executables to *.disabled so Windows cannot launch
them. Nothing is deleted; pass --restore to undo. Chat data is never touched.

Usage:
  python3 scripts/disable_auto_update.py [--bottle-dir DIR] [--dry-run]
  python3 scripts/disable_auto_update.py --restore [--bottle-dir DIR]
"""
import argparse
import os
import sys

DEFAULT_BOTTLE = os.path.expanduser(
    "~/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"
)

# Executables to disable. Paths are relative to the WXWork install root and
# matched case-insensitively on the basename, so version-folder changes are OK.
TARGET_NAMES = {
    "wxworkupgrader.exe",      # in-app updater (root + version folder)
    "crashpad_handler.exe",    # Bugly crash reporter (several subfolders)
    "weworkcrashhandler.exe",  # meeting crash reporter
}


def find_install_root(bottle):
    base = os.path.join(bottle, "drive_c", "Program Files (x86)", "WXWork")
    if os.path.isdir(base):
        return base
    alt = os.path.join(bottle, "drive_c", "Program Files", "WXWork")
    return alt if os.path.isdir(alt) else base


def collect(root):
    found = []
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            low = name.lower()
            if low in TARGET_NAMES and not low.endswith(".disabled"):
                found.append(os.path.join(dirpath, name))
    return sorted(found)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bottle-dir", default=os.environ.get("BOTTLE_DIR", DEFAULT_BOTTLE))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--restore", action="store_true",
                    help="rename *.disabled files back to their original names")
    args = ap.parse_args()

    bottle = os.path.abspath(os.path.expanduser(args.bottle_dir))
    root = find_install_root(bottle)
    if not os.path.isdir(root):
        print("WXWork install directory not found: %s" % root, file=sys.stderr)
        sys.exit(1)

    if args.restore:
        targets = []
        for dirpath, _dirs, files in os.walk(root):
            for name in files:
                if not name.lower().endswith(".disabled"):
                    continue
                original = name[:-len(".disabled")]
                if original.lower() in TARGET_NAMES:
                    targets.append(os.path.join(dirpath, name))
        for path in sorted(targets):
            dst = path[:-len(".disabled")]
            if args.dry_run:
                print("would restore %s -> %s" % (os.path.basename(path), os.path.basename(dst)))
                continue
            os.rename(path, dst)
            print("restored %s" % os.path.basename(dst))
        print("done. %d file(s)." % len(targets))
        return

    targets = collect(root)
    if not targets:
        print("No active updater/crash-reporter executables found (already disabled).")
        return
    for path in targets:
        rel = os.path.relpath(path, root)
        if args.dry_run:
            print("would disable %s" % rel)
            continue
        dst = path + ".disabled"
        if os.path.exists(dst):
            print("skip (already disabled) %s" % rel)
            continue
        os.rename(path, dst)
        print("disabled %s" % rel)
    print("done. %d file(s). Use --restore to undo." % len(targets))


if __name__ == "__main__":
    main()
