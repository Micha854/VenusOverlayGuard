#!/bin/bash
set -euo pipefail
HERE=$(cd -- "$(dirname -- "$0")" && pwd)
PREFIX=${VOG_TEST_ROOT:-}
HOOK="$PREFIX/data/rcS.local"
SCRIPT="$PREFIX/data/scripts/gui-overlay-guard.sh"
STATE="$PREFIX/data/conf/GuiOverlayGuard/firmware.id"

if [[ -z "$PREFIX" && "$(id -u)" != 0 ]]; then
    echo "Bitte als root auf Venus OS ausführen." >&2
    exit 1
fi
[[ -f "$HOOK" && ! -L "$HOOK" ]] || {
    echo "ERROR: rcS.local fehlt oder ist ein Symlink. Zuerst overlay-fs und SetupHelper einrichten." >&2
    exit 1
}
[[ -f "$PREFIX/opt/victronenergy/version" ]] || {
    echo "ERROR: Venus OS nicht erkannt." >&2
    exit 1
}
command -v python3 >/dev/null || { echo "ERROR: python3 fehlt." >&2; exit 1; }
bash -n "$HERE/gui-overlay-guard.sh"

# Prepare and validate the new hook before changing any installed component.
TMP=$(mktemp "$PREFIX/data/.rcS.overlayguard.XXXXXX")
STMP=""
trap 'rm -f "$TMP"; if [[ -n "$STMP" ]]; then rm -f "$STMP"; fi' EXIT
cp -p "$HOOK" "$TMP"
python3 "$HERE/lib/edit_hook.py" install "$HOOK" "$TMP"
bash -n "$TMP"

if [[ -e "$STATE" || -L "$STATE" ]]; then
    # Do NOT overwrite an old identity after an upgrade. Repair GUI first.
    if ! bash "$HERE/gui-overlay-guard.sh" --status; then
        echo "ERROR: Gespeicherter Firmware-Stand stimmt nicht. Installation abgebrochen." >&2
        echo "Zuerst GUI/Overlay prüfen; Firmware-ID nicht einfach überschreiben." >&2
        exit 1
    fi
fi

mkdir -p "$PREFIX/data/scripts" "$PREFIX/data/conf/GuiOverlayGuard" "$PREFIX/data/log"
STAMP="$(date +%Y%m%d-%H%M%S)-$$"
if ! cmp -s "$HOOK" "$TMP"; then
    cp -p "$HOOK" "$HOOK.backup-$STAMP"
fi
if [[ -e "$SCRIPT" || -L "$SCRIPT" ]]; then
    [[ -f "$SCRIPT" && ! -L "$SCRIPT" ]] || {
        echo "ERROR: Unerwarteter Script-Pfad." >&2; exit 1;
    }
    if ! cmp -s "$HERE/gui-overlay-guard.sh" "$SCRIPT"; then
        cp -p "$SCRIPT" "$PREFIX/data/conf/GuiOverlayGuard/guard-backup-$STAMP.sh"
    fi
fi

# Initialize only on first installation on a known-good GUI.
bash "$HERE/gui-overlay-guard.sh" --init
STMP=$(mktemp "$PREFIX/data/scripts/.gui-overlay-guard.XXXXXX")
cp "$HERE/gui-overlay-guard.sh" "$STMP"
chmod 755 "$STMP"
mv -f "$STMP" "$SCRIPT"
STMP=""
if ! cmp -s "$HOOK" "$TMP"; then
    mv -f "$TMP" "$HOOK"
fi

echo "VenusOverlayGuard installiert. Kein Dienst wurde neu gestartet."
echo "Test: /data/scripts/gui-overlay-guard.sh --status"
