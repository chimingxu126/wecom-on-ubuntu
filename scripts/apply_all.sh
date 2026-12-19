#!/usr/bin/env bash
# Apply the full post-install fix set to an existing Bottles bottle.
# Close Bottles completely before running this script.
#
# Usage:
#   BOTTLE_DIR="/path/to/bottle" scripts/apply_all.sh
set -Eeuo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
export BOTTLE_DIR="${BOTTLE_DIR:-$HOME/.var/app/com.usebottles.bottles/data/bottles/bottles/企业微信}"

if [[ ! -d "$BOTTLE_DIR" ]]; then
    echo "Bottle directory not found: $BOTTLE_DIR" >&2
    exit 1
fi

echo "==> [1/4] Replace Tahoma with a broad-coverage local face"
python3 "$HERE/fix_tahoma_font.py" --bottle-dir "$BOTTLE_DIR" "$@"

echo "==> [2/4] Patch libcef.dll (VirtualProtect assertion workaround)"
"$HERE/patch_wecom_cef.sh"

echo "==> [3/4] Register fonts for Wine DirectWrite"
python3 "$HERE/register_fonts.py" --bottle-dir "$BOTTLE_DIR"

echo "==> [4/4] Configure WeCom launch arguments"
python3 "$HERE/configure_launch_args.py" --bottle-dir "$BOTTLE_DIR"

echo
echo "All done. Reopen Bottles and start WXWork from the GUI."
