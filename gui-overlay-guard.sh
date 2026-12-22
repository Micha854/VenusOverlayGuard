#!/bin/bash
# VenusOverlayGuard - runs BEFORE overlay-fs/enable.sh.
set -euo pipefail

# Only used to simulate a Venus OS filesystem in tests.
PREFIX=${VOG_TEST_ROOT:-}
GUI=/opt/victronenergy/gui
BASE=/data/apps/overlay-fs/data/gui
STATE="$PREFIX/data/conf/GuiOverlayGuard/firmware.id"

FIRMWARE=$(cat "$PREFIX/opt/victronenergy/version")
[[ -n "$FIRMWARE" ]] || { echo "ERROR: Firmwareversion fehlt." >&2; exit 1; }
ROOT_SLOT=$(tr ' ' '\n' < "$PREFIX/proc/cmdline" | sed -n '/^root=/p')
# Keep the identity format compatible with the original manually installed guard.
IDENTITY=$(printf '%s\n%s\n' "$FIRMWARE" "$ROOT_SLOT")

save_identity() {
    local tmp
    mkdir -p "$(dirname "$STATE")"
    umask 077
    tmp=$(mktemp "${STATE}.XXXXXX")
    if ! printf '%s\n' "$IDENTITY" > "$tmp" || ! mv -f "$tmp" "$STATE"; then
        rm -f "$tmp"
        return 1
    fi
}

case "${1:-}" in
    --init)
        if [[ ! -e "$STATE" ]]; then
            save_identity
            echo "Firmware-Stand gespeichert."
        else
            echo "Bereits initialisiert (vorhandener Stand bleibt erhalten)."
        fi
        exit 0
        ;;
    --status)
        printf 'Aktuell:\n%s\n\nGespeichert:\n' "$IDENTITY"
        if [[ ! -s "$STATE" ]]; then
            echo "(nicht initialisiert)"
            exit 1
        fi
        cat "$STATE"
        if [[ "$(cat "$STATE")" == "$IDENTITY" ]]; then
            echo "Status: Firmware unverändert."
            exit 0
        fi
        echo "Status: Firmwarewechsel erkannt."
        exit 3
        ;;
    "") ;;
    *)
        echo "Verwendung: $0 [--init|--status]" >&2
        exit 2
        ;;
esac

if [[ ! -s "$STATE" ]]; then
    echo "ERROR: Firmware-Stand fehlt; erst auf funktionierendem System initialisieren." >&2
    exit 1
fi

if [[ "$(cat "$STATE")" == "$IDENTITY" ]]; then
    echo "Firmware unverändert - Overlay bleibt bestehen."
    exit 0
fi

echo "Firmwarewechsel erkannt."

# Never move a mounted overlay. Check the target AND all mounts below its
# backing directory, including merged, upper and work if separately mounted.
if [[ ! -r "$PREFIX/proc/mounts" ]]; then
    echo "ERROR: Mount-Tabelle nicht lesbar." >&2
    exit 1
fi
if ! mounted=$(awk -v gui="$GUI" -v base="$BASE" '
    $2 == gui || index($2,gui "/") == 1 ||
    $2 == base || index($2,base "/") == 1 { print $2 }
' "$PREFIX/proc/mounts"); then
    echo "ERROR: Mount-Tabelle konnte nicht ausgewertet werden." >&2
    exit 1
fi
if [[ -n "$mounted" ]]; then
    printf 'ERROR: GUI-Overlay bereits eingebunden:\n%s\n' "$mounted" >&2
    exit 1
fi

if [[ -L "$PREFIX$BASE" || ( -e "$PREFIX$BASE" && ! -d "$PREFIX$BASE" ) ]]; then
    echo "ERROR: Unerwarteter Typ des GUI-Overlay-Pfads." >&2
    exit 1
fi

if [[ -d "$PREFIX$BASE" ]]; then
    BACKUP="/data/gui-overlay-backup-$(date +%Y%m%d-%H%M%S)-$$"
    if [[ -e "$PREFIX$BACKUP" || -L "$PREFIX$BACKUP" ]]; then
        echo "ERROR: Sicherungsziel existiert bereits." >&2
        exit 1
    fi
    mv "$PREFIX$BASE" "$PREFIX$BACKUP"
    echo "Altes GUI-Overlay gesichert: $BACKUP"
fi

# overlay-fs/enable.sh will create a fresh upper/work/merged directory.
# Update identity only after the old overlay was successfully moved.
save_identity
echo "GUI-Overlay für neue Firmware vorbereitet."
