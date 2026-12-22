#!/bin/bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PREFIX=${VOG_TEST_ROOT:-}
HOOK="$PREFIX/data/rcS.local"
SCRIPT="$PREFIX/data/scripts/gui-overlay-guard.sh"
STATE="$PREFIX/data/conf/GuiOverlayGuard/firmware.id"

if [[ -z "$PREFIX" && "$(id -u)" != 0 ]]; then
    echo "Bitte als root auf Venus OS ausführen." >&2; exit 1
fi
[[ -f "$HOOK" && ! -L "$HOOK" ]] || {
    echo "ERROR: rcS.local fehlt oder ist ein Symlink. Manuell prüfen." >&2; exit 1;
}
TMP=$(mktemp "$PREFIX/data/.rcS.overlayguard.XXXXXX")
trap 'rm -f "$TMP"' EXIT
cp -p "$HOOK" "$TMP"
python3 "$HERE/lib/edit_hook.py" uninstall "$HOOK" "$TMP"
bash -n "$TMP"

STAMP="$(date +%Y%m%d-%H%M%S)-$$"
if ! cmp -s "$HOOK" "$TMP"; then
    cp -p "$HOOK" "$HOOK.backup-$STAMP"
    mv -f "$TMP" "$HOOK"
fi

# Archive the active script and identity; never alter any GUI overlay.
if [[ -e "$SCRIPT" || -L "$SCRIPT" || -e "$STATE" || -L "$STATE" ]]; then
    ARCHIVE="$PREFIX/data/conf/GuiOverlayGuard/uninstall-$STAMP"
    mkdir -p "$ARCHIVE"
    if [[ -e "$SCRIPT" || -L "$SCRIPT" ]]; then mv "$SCRIPT" "$ARCHIVE/"; fi
    if [[ -e "$STATE" || -L "$STATE" ]]; then mv "$STATE" "$ARCHIVE/"; fi
    echo "Script und Firmware-ID gesichert: ${ARCHIVE#"$PREFIX"}"
fi
echo "Autostart entfernt. GUI-Overlays, Sicherungen und Logs bleiben erhalten."
