#!/usr/bin/env bash
# Work around CEF 107's VirtualProtect assertion crash under Wine.
#
# Background:
#   CEF asserts that the old protection returned by VirtualProtect() is
#   PAGE_READWRITE (4). Wine returns PAGE_WRITECOPY (2) for image mappings,
#   so CEF hits its assertion (INT3) and loops/crashes.
#   We replace only that conditional jump (6 bytes) with NOPs, keeping the
#   VirtualProtect failure branch intact.
#
# Attribution: the byte-pattern idea is based on community work in
#   https://github.com/loveyu/WeComWine (scripts/patch-wecom-cef.sh).
#
# Usage:
#   scripts/patch_wecom_cef.sh [path/to/libcef.dll]
#   BOTTLE_DIR="/path/to/bottle" scripts/patch_wecom_cef.sh
#
# Tested with: WeCom 5.0.16.6016
#   libcef.dll sha256 d3b724b0f86bfbc47ae411ced0a60cfbd4177f6b19915d4dfab965857b51e241
# Any other version is allowed only if the scan finds exactly ONE match.
set -Eeuo pipefail

DEFAULT_BOTTLE="${BOTTLE_DIR:-$HOME/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信}"
CEF="${1:-}"

if [[ -z "$CEF" ]]; then
    # Find the newest compatible_web/libcef.dll inside the bottle.
    CEF="$(find "$DEFAULT_BOTTLE/drive_c/Program Files (x86)/WXWork" \
                "$DEFAULT_BOTTLE/drive_c/Program Files/WXWork" \
                -type f -name libcef.dll -path '*compatible_web*' 2>/dev/null \
          | sort | tail -n 1 || true)"
fi

if [[ -z "$CEF" || ! -f "$CEF" ]]; then
    echo "libcef.dll not found. Pass it explicitly or set BOTTLE_DIR/bottle name." >&2
    echo "Default bottle: $DEFAULT_BOTTLE" >&2
    exit 1
fi

# Stop wine before modifying files in the bottle.
if pgrep -f 'runners/.*wine' >/dev/null 2>&1; then
    echo "WARNING: a wine process is running; close WeCom/Bottles first." >&2
fi

STATUS="${XDG_STATE_HOME:-$HOME/.local/state}/wecom-bottles-fix/cef-patch.status"
mkdir -p "$(dirname "$STATUS")"

SHA="$(sha256sum "$CEF" | awk '{print $1}')"
echo "libcef.dll: $CEF"
echo "sha256: $SHA"

# Read-only scan; requires exactly one match.
OFFSET="$(LC_ALL=C python3 - "$CEF" <<'PY'
import mmap, re, sys
anchor = b"\x83\xbd\x2c\xff\xff\xff\x04"
pattern = re.compile(
    rb"\x68....\xff\x15....\x85\xc0\x0f\x84...."
    rb"\x83\xbd\x2c\xff\xff\xff\x04"
    rb"(?:\x0f\x85....|\x90{6})\xff\x15....",
    re.DOTALL,
)
hits = []
with open(sys.argv[1], "rb") as f:
    with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as data:
        pos = 0
        while True:
            i = data.find(anchor, pos)
            if i < 0:
                break
            pos = i + 1
            s, e = i - 19, i + 19
            if s < 0 or e > len(data):
                continue
            w = data[s:e]
            if pattern.fullmatch(w):
                hits.append((s + 26, w[26:32]))
if len(hits) != 1:
    print(f"unexpected match count: {len(hits)}; refusing to modify", file=sys.stderr)
    sys.exit(1)
off, br = hits[0]
if br == b"\x90" * 6:
    print("ALREADY_PATCHED")
else:
    print(off)
PY
)"

if [[ "$OFFSET" == "ALREADY_PATCHED" ]]; then
    echo "Already patched; nothing to do."
    exit 0
fi

if [[ ! "$OFFSET" =~ ^[0-9]+$ ]]; then
    echo "Scan failed: $OFFSET" >&2
    exit 1
fi

BACKUP="${CEF}.wecom-cef-backup-${SHA:0:16}"
if [[ ! -e "$BACKUP" ]]; then
    cp -p "$CEF" "$BACKUP"
    echo "Backup created: $BACKUP"
else
    echo "Backup already exists: $BACKUP"
fi

TMP="$(mktemp "${CEF}.patch.XXXXXX")"
cp -p "$CEF" "$TMP"
LC_ALL=C python3 - "$TMP" "$OFFSET" <<'PY'
import os, sys
p, off = sys.argv[1], int(sys.argv[2])
with open(p, "r+b") as f:
    f.seek(off)
    old = f.read(6)
    f.seek(off)
    f.write(b"\x90" * 6)
    f.flush()
    os.fsync(f.fileno())
    f.seek(off)
    new = f.read(6)
    assert new == b"\x90" * 6, f"write verification failed: {new.hex()}"
    print(f"offset 0x{off:x}: {old.hex()} -> {new.hex()}")
PY
mv -f "$TMP" "$CEF"

{
    printf 'updated_at=%s\n' "$(date --iso-8601=seconds)"
    printf 'stage=patched\n'
    printf 'sha256_before=%s\n' "$SHA"
    printf 'offset=0x%s\n' "$(printf '%x' "$OFFSET")"
    printf 'backup=%s\n' "$BACKUP"
} > "$STATUS"

echo "Patch applied. Status: $STATUS"
echo "Rollback: cp '$BACKUP' '$CEF'"
