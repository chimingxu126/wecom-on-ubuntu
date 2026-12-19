#!/usr/bin/env python3
"""Set WeCom launch arguments in a Bottles bottle.yml (with backup).

Adds / updates the WXWork.exe entry under External_Programs with:
  --disable-gpu --disable-gpu-sandbox --no-sandbox

If no WXWork entry exists yet, one is added (tested layout from Bottles 67.x).
Close Bottles before editing, then reopen it.

Usage:
  python3 scripts/configure_launch_args.py [--bottle-dir DIR]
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
ARGS = "--disable-gpu --disable-gpu-sandbox --no-sandbox"
PROG_ID = "7e5b3c1a-2f4d-4a6e-9b8c-1d2e3f4a5b6c"
BACKUP_ROOT = os.path.expanduser("~/.wecom-fix/backup/bottle")


def new_entry_block(bottle):
    folder = os.path.join(bottle, "drive_c", "Program Files (x86)", "WXWork")
    return (
        "    %s:\n"
        "        arguments: %s\n"
        "        arguments_enabled: true\n"
        "        auto_discovered: false\n"
        "        autostart: false\n"
        "        executable: WXWork.exe\n"
        "        folder: \"%s\"\n"
        "        hide_console: true\n"
        "        icon: \"\"\n"
        "        id: %s\n"
        "        name: WXWork\n"
        "        path: C:\\Program Files (x86)\\WXWork\\WXWork.exe\n"
        "        post_script_args: null\n"
        "        pre_script_args: null\n"
    ) % (PROG_ID, ARGS, folder, PROG_ID)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bottle-dir", default=os.environ.get("BOTTLE_DIR", DEFAULT_BOTTLE))
    args = ap.parse_args()
    bottle = os.path.abspath(os.path.expanduser(args.bottle_dir))
    yml = os.path.join(bottle, "bottle.yml")
    if not os.path.isfile(yml):
        print("bottle.yml not found: %s" % yml, file=sys.stderr)
        raise SystemExit(1)

    os.makedirs(BACKUP_ROOT, exist_ok=True)
    bak = os.path.join(BACKUP_ROOT, "bottle.yml." + time.strftime("%Y%m%d-%H%M%S") + ".bak")
    shutil.copy2(yml, bak)

    txt = open(yml, "r", encoding="utf-8").read()
    lines = txt.splitlines(True)

    # Locate External_Programs section.
    ep_start = None
    for i, ln in enumerate(lines):
        if ln.startswith("External_Programs:"):
            ep_start = i
            break
    if ep_start is None:
        print("External_Programs key not found in bottle.yml", file=sys.stderr)
        raise SystemExit(1)

    if lines[ep_start].strip() == "External_Programs: {}":
        lines[ep_start] = "External_Programs:\n"
        lines.insert(ep_start + 1, new_entry_block(bottle))
        changed = True
    else:
        ep_end = ep_start + 1
        while ep_end < len(lines) and (lines[ep_end].startswith(" ") or lines[ep_end].strip() == ""):
            ep_end += 1
        block = lines[ep_start + 1:ep_end]
        # Split into entries at 4-space indent keys.
        entries = []
        cur = []
        for ln in block:
            if re.match(r"^    \S", ln) and cur:
                entries.append(cur)
                cur = []
            cur.append(ln)
        if cur:
            entries.append(cur)

        target = None
        for e in entries:
            joined = "".join(e)
            if re.search(r"(?m)^        executable:\s*WXWork\.exe\b", joined) or \
               re.search(r"(?m)^        path:.*WXWork\.exe\b", joined):
                target = e
                break

        if target is None:
            if block and not block[-1].endswith("\n"):
                block[-1] += "\n"
            block.extend(new_entry_block(bottle).splitlines(True))
            changed = True
        else:
            joined = "".join(target)
            if re.search(r"(?m)^        arguments:.*$", joined):
                joined2 = re.sub(r"(?m)^        arguments:.*$",
                                 "        arguments: " + ARGS, joined, count=1)
            else:
                # insert after the entry's first line (the uuid line)
                first_nl = joined.find("\n") + 1
                joined2 = joined[:first_nl] + "        arguments: " + ARGS + "\n" + joined[first_nl:]
            if re.search(r"(?m)^        arguments_enabled:.*$", joined2):
                joined2 = re.sub(r"(?m)^        arguments_enabled:.*$",
                                 "        arguments_enabled: true", joined2, count=1)
            else:
                nl = joined2.find("\n") + 1
                joined2 = joined2[:nl] + "        arguments_enabled: true\n" + joined2[nl:]
            changed = (joined2 != joined)
            target[:] = joined2.splitlines(True)
        lines[ep_start + 1:ep_end] = block

    if changed:
        open(yml + ".tmp", "w", encoding="utf-8").write("".join(lines))
        os.replace(yml + ".tmp", yml)
        print("updated launch arguments in", yml)
    else:
        print("launch arguments already configured:", ARGS)
    print("backup:", bak)


if __name__ == "__main__":
    main()
