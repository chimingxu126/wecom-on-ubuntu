#!/usr/bin/env python3
"""Register fonts in Wine's DirectWrite font registry so Wine 11 DWrite can see them.

Wine 11's DWrite font collection reads ONLY:
  HKLM\\Software\\Microsoft\\Windows NT\\CurrentVersion\\Fonts
inside system.reg. Files merely copied into drive_c/windows/Fonts are visible
to GDI but invisible to DWrite until registered here.

This script:
  - optionally copies Noto Sans CJK / Noto Sans Symbols 2 from the host (if installed)
    into the bottle's Fonts directory;
  - backs up system.reg and user.reg to ~/.wecom-fix/backup/regs/;
  - registers every known font file that actually exists in the bottle Fonts dir
    (Microsoft YaHei, Segoe UI, Noto CJK, Noto Emoji, Noto Symbols 2, Droid Sans Fallback);
  - removes stale "Segoe UI" -> "Times New Roman" entries from
    HKCU\\Software\\Wine\\Fonts\\Replacements in user.reg.

Run only while WeCom/Bottles is NOT running (Wine overwrites registry on exit).

Usage:
  python3 scripts/register_fonts.py [--bottle-dir DIR] [--no-copy-host]
"""
import argparse
import os
import re
import shutil
import sys
import time

DEFAULT_BOTTLE = os.path.expanduser(
    "~/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信"
)
BACKUP_ROOT = os.path.expanduser("~/.wecom-fix/backup/regs")

HOST_FONT_CANDIDATES = [
    ("NotoSansCJK-Regular.ttc", [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ]),
    ("NotoSansCJK-Bold.ttc", [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    ]),
    ("NotoSansSymbols2.ttf", [
        "/usr/share/fonts/truetype/noto/NotoSansSymbols2-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSymbols2.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSymbols2-Bold.ttf",
    ]),
]

# (registry value name under ...\CurrentVersion\Fonts, candidate filenames, replace existing)
FONT_ENTRIES = [
    ("Microsoft YaHei (TrueType)", ["msyh.ttc"], True),
    ("Microsoft YaHei Bold (TrueType)", ["msyhbd.ttc"], True),
    ("Segoe UI (TrueType)", ["segoeui.ttf"], False),
    ("Segoe UI Bold (TrueType)", ["segoeuib.ttf"], False),
    ("Segoe UI Italic (TrueType)", ["segoeuii.ttf"], False),
    ("Segoe UI Bold Italic (TrueType)", ["segoeuiz.ttf"], False),
    ("Segoe UI Semibold (TrueType)", ["seguisb.ttf"], False),
    ("Segoe UI Semilight (TrueType)", ["segoeuisl.ttf"], False),
    ("Segoe UI Symbol (TrueType)", ["seguisym.ttf"], False),
    ("Noto Sans CJK Regular (TrueType)", ["NotoSansCJK-Regular.ttc"], False),
    ("Noto Sans CJK Bold (TrueType)", ["NotoSansCJK-Bold.ttc"], False),
    ("Noto Emoji (TrueType)", ["NotoEmoji.ttf", "NotoEmoji-VF.ttf"], False),
    ("Noto Sans Symbols 2 (TrueType)", ["NotoSansSymbols2.ttf"], False),
    ("Droid Sans Fallback (TrueType)", ["DroidSansFallbackFull.ttf"], False),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bottle-dir", default=os.environ.get("BOTTLE_DIR", DEFAULT_BOTTLE))
    ap.add_argument("--no-copy-host", action="store_true",
                    help="Do not copy system Noto fonts into the bottle.")
    args = ap.parse_args()

    bottle = os.path.abspath(os.path.expanduser(args.bottle_dir))
    sys_reg = os.path.join(bottle, "system.reg")
    user_reg = os.path.join(bottle, "user.reg")
    fonts_dir = os.path.join(bottle, "drive_c", "windows", "Fonts")
    if not (os.path.isfile(sys_reg) and os.path.isfile(user_reg) and os.path.isdir(fonts_dir)):
        print("Bottle not found or not initialized: %s" % bottle, file=sys.stderr)
        raise SystemExit(1)

    if not args.no_copy_host:
        for dst_name, cands in HOST_FONT_CANDIDATES:
            dst = os.path.join(fonts_dir, dst_name)
            if os.path.exists(dst):
                continue
            src = next((p for p in cands if os.path.isfile(p)), None)
            if src:
                shutil.copy2(src, dst)
                os.chmod(dst, 0o644)
                print("copied host font: %s -> %s" % (src, dst))

    os.makedirs(BACKUP_ROOT, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    for p in (sys_reg, user_reg):
        dst = os.path.join(BACKUP_ROOT, os.path.basename(p) + "." + ts + ".bak")
        shutil.copy2(p, dst)
        print("backup:", dst)

    # ---- system.reg Fonts key ----
    sys_txt = open(sys_reg, "r", encoding="utf-8", errors="surrogateescape").read()
    lines = sys_txt.splitlines(True)
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("[Software\\\\Microsoft\\\\Windows NT\\\\CurrentVersion\\\\Fonts]"):
            start = i
            break
    if start is None:
        print("Fonts registry section not found in system.reg", file=sys.stderr)
        raise SystemExit(1)
    end = start + 1
    while end < len(lines) and not lines[end].startswith("["):
        end += 1

    body = lines[start + 1:end]
    existing = {}
    for idx, ln in enumerate(body):
        if ln.startswith('"'):
            name = ln[1:ln.index('"', 1)]
            existing[name] = idx

    changed = []
    for name, cands, replace in FONT_ENTRIES:
        fname = next((f for f in cands if os.path.isfile(os.path.join(fonts_dir, f))), None)
        if not fname:
            continue
        want = '"%s"="%s"\n' % (name, fname)
        if name in existing:
            idx = existing[name]
            if body[idx] != want:
                if replace:
                    old = body[idx].rstrip("\n")
                    body[idx] = want
                    changed.append(("REPLACE", old, want.rstrip("\n")))
                else:
                    changed.append(("KEEP", body[idx].rstrip("\n"), "(custom mapping kept)"))
        else:
            body.append(want)
            changed.append(("ADD", "", want.rstrip("\n")))

    lines[start + 1:end] = body
    open(sys_reg, "w", encoding="utf-8", errors="surrogateescape").writelines(lines)
    print("system.reg changes:")
    if not changed:
        print("  (none)")
    for k, o, n in changed:
        if k == "KEEP":
            print("  KEEP   %s %s" % (o, n))
        else:
            print("  %-6s %s -> %s" % (k, o, n))

    # ---- user.reg: drop stale Segoe UI replacements ----
    u = open(user_reg, "r", encoding="utf-8", errors="surrogateescape").readlines()
    out, removed = [], []
    in_replacements = False
    for ln in u:
        s = ln.strip()
        if s.startswith("["):
            in_replacements = s.startswith("[Software\\\\Wine\\\\Fonts\\\\Replacements]")
            out.append(ln)
            continue
        if in_replacements and s in ('"Segoe UI"="Times New Roman"',
                                     '"Segoe UI Semibold"="Times New Roman"'):
            removed.append(s)
            continue
        out.append(ln)
    if removed:
        open(user_reg, "w", encoding="utf-8", errors="surrogateescape").writelines(out)
    print("user.reg removed replacements:", removed or "(none)")
    print("done; restart Bottles/WeCom to pick up registry changes.")


if __name__ == "__main__":
    main()
