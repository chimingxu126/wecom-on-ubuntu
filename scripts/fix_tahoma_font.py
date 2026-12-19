#!/usr/bin/env python3
"""Fix Wine DirectWrite's missing Tahoma family in a Flatpak Bottles bottle.

Why:
  Wine's DirectWrite builds its system font collection from
  HKLM\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts. The Tahoma
  entries there use relative file names ("tahoma.ttf"/"tahomabd.ttf"), which
  DirectWrite resolves inside the bottle's drive_c/windows/Fonts directory.
  A fresh Bottles bottle only ships Arial/Times/Courier there, so Tahoma is
  missing from DWrite's collection. Chromium's fallback then fails forever
  (Tahoma <-> sans) and exhausts the 8 MB renderer stack.

What this script does:
  1. Backs up existing bottle/runner tahoma*.ttf files to
     ~/.wecom-fix/backup/tahoma/.
  2. Writes a usable family-named "Tahoma" (regular + bold) into the bottle's
     drive_c/windows/Fonts directory (and, unless --no-runner, into the
     runner's share/wine/fonts directory too).
  3. Font source preference:
     - If you legally own Windows fonts, pass --tahoma-source / --tahoma-bold-source
       and the genuine files are copied as-is (recommended if available).
     - Otherwise the script derives a local Tahoma-named face from the system
       DejaVu Sans fonts (fonts-dejavu-core / python3-fonttools). No font file
       is redistributed by this repository.

Usage:
  python3 scripts/fix_tahoma_font.py [--bottle-dir DIR] [--runner-dir DIR]
                                     [--tahoma-source FILE] [--tahoma-bold-source FILE]
                                     [--no-runner]
"""
import argparse
import glob
import os
import shutil
import sys
import time

DEFAULT_BOTTLE = os.path.expanduser(
    "~/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"
)
DEFAULT_RUNNERS_ROOT = os.path.expanduser(
    "~/.var/app/com.usebottles.bottles/data/bottles/runners"
)
BACKUP_ROOT = os.path.expanduser("~/.wecom-fix/backup/tahoma")


def find_first(paths):
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


def backup(dst, tag):
    if not os.path.isfile(dst):
        return
    os.makedirs(BACKUP_ROOT, exist_ok=True)
    b = os.path.join(BACKUP_ROOT, tag + "." + os.path.basename(dst) + ".bak")
    if not os.path.exists(b):
        shutil.copy2(dst, b)
        print("backed up:", b)


def make_tahoma_from_dejavu(dst, bold):
    try:
        from fontTools.ttLib import TTFont
    except Exception:
        print(
            "fontTools is required. Install it with: sudo apt install python3-fonttools "
            "(or pip install --user fonttools)",
            file=sys.stderr,
        )
        raise SystemExit(1)

    candidates = (
        [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans.ttf",
        ]
    )
    src = find_first(candidates)
    if not src:
        print(
            "DejaVuSans font not found. Install fonts-dejavu-core or pass "
            "--tahoma-source/--tahoma-bold-source.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    sub = "Bold" if bold else "Regular"
    font = TTFont(src)
    name = font["name"]
    newvals = {
        1: "Tahoma",
        2: sub,
        3: "LocalTahomaWorkaround;1.0",
        4: "Tahoma Bold" if bold else "Tahoma",
        6: "Tahoma-Bold" if bold else "Tahoma",
        16: "Tahoma",
        17: sub,
        18: "Tahoma Bold" if bold else "Tahoma",
        21: "Tahoma",
        22: sub,
    }
    for rec in list(name.names):
        if rec.nameID in newvals:
            try:
                name.setName(
                    newvals[rec.nameID],
                    rec.nameID,
                    rec.platformID,
                    rec.platEncID,
                    rec.langID,
                )
            except Exception:
                pass
    tmp = dst + ".tmp"
    font.save(tmp)
    font.close()
    os.chmod(tmp, 0o644)
    os.replace(tmp, dst)
    print("generated %s from %s" % (dst, src))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bottle-dir", default=os.environ.get("BOTTLE_DIR", DEFAULT_BOTTLE))
    ap.add_argument("--runner-dir", default=None,
                    help="Specific runner share/wine/fonts dir (default: auto-detect).")
    ap.add_argument("--tahoma-source", default=None,
                    help="Genuine Windows tahoma.ttf to copy (skips DejaVu rename).")
    ap.add_argument("--tahoma-bold-source", default=None,
                    help="Genuine Windows tahomabd.ttf to copy.")
    ap.add_argument("--no-runner", action="store_true",
                    help="Only modify the bottle Fonts dir, not runner fonts.")
    args = ap.parse_args()

    bottle = os.path.abspath(os.path.expanduser(args.bottle_dir))
    bottle_fonts = os.path.join(bottle, "drive_c", "windows", "Fonts")
    if not os.path.isdir(bottle_fonts):
        print("Bottle Fonts dir not found: %s" % bottle_fonts, file=sys.stderr)
        print("Create the bottle first (see README) or pass --bottle-dir.", file=sys.stderr)
        raise SystemExit(1)

    targets = []
    targets.append((bottle_fonts, "bottle"))
    if not args.no_runner:
        if args.runner_dir:
            runners = [os.path.expanduser(args.runner_dir)]
        else:
            runners = sorted(glob.glob(os.path.join(DEFAULT_RUNNERS_ROOT, "*", "share", "wine", "fonts")))
        for r in runners:
            if os.path.isdir(r):
                targets.append((r, "runner"))

    for fonts_dir, tag in targets:
        for fname, bold, genuine in (
            ("tahoma.ttf", False, args.tahoma_source),
            ("tahomabd.ttf", True, args.tahoma_bold_source),
        ):
            dst = os.path.join(fonts_dir, fname)
            backup(dst, tag)
            if genuine:
                src = os.path.expanduser(genuine)
                if not os.path.isfile(src):
                    print("source font not found: %s" % src, file=sys.stderr)
                    raise SystemExit(1)
                shutil.copy2(src, dst)
                os.chmod(dst, 0o644)
                print("copied genuine font to", dst)
            else:
                make_tahoma_from_dejavu(dst, bold)

    print()
    print("Done. Make sure the bottle is fully closed before next launch;")
    print("Wine rebuilds its DWrite system font collection on startup.")
    print("Backups: %s" % BACKUP_ROOT)
    print("Rollback example: cp '%s/bottle.tahoma.ttf.bak' '%s/tahoma.ttf'"
          % (BACKUP_ROOT, bottle_fonts))


if __name__ == "__main__":
    main()
