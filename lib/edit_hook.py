#!/usr/bin/env python3
"""Edit only the known VenusOverlayGuard lines in rcS.local."""

import re
import sys
from pathlib import Path

START = "# BEGIN VenusOverlayGuard"
END = "# END VenusOverlayGuard"
CALL = (
    "bash /data/scripts/gui-overlay-guard.sh "
    ">> /data/log/gui-overlay-guard.log 2>&1 || true"
)
LEGACY_COMMENT = "# GUI-Overlay bei Firmwarewechsel vorbereiten"
# The earlier manually installed command is exactly CALL (possibly indented).
LEGACY = re.compile(
    r"^\s*(?:/bin/)?bash\s+/data/scripts/gui-overlay-guard\.sh\s+"
    r">>\s*/data/log/gui-overlay-guard\.log\s+2>&1\s*\|\|\s*true\s*$"
)
OVERLAY = re.compile(
    r"^(?P<indent>[ \t]*)(?:/bin/)?(?:bash|sh)\s+"
    r"/data/(?:apps|etc)/overlay-fs/enable\.sh(?:\s|$)"
)


def edit(raw: str, action: str) -> str:
    lines = raw.splitlines(keepends=True)
    if not lines or not lines[0].startswith("#!"):
        raise ValueError("rcS.local besitzt keinen erwarteten Shebang.")
    result: list[str] = []
    in_block = False
    blocks = 0
    legacy = 0
    block_body: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped == START:
            if in_block or blocks:
                raise ValueError("Mehrdeutige VenusOverlayGuard-Markierungen.")
            in_block = True
            blocks += 1
            block_body = []
            continue
        if stripped == END:
            if not in_block:
                raise ValueError("Unerwartete VenusOverlayGuard-Endmarkierung.")
            if block_body != [CALL]:
                raise ValueError("Unbekannter Inhalt im Guard-Block; manuell prüfen.")
            in_block = False
            continue
        if in_block:
            block_body.append(stripped)
            continue
        if LEGACY.fullmatch(line.rstrip("\r\n")):
            legacy += 1
            if result and result[-1].strip() == LEGACY_COMMENT:
                result.pop()
            continue
        if not stripped.startswith("#") and "/data/scripts/gui-overlay-guard.sh" in line:
            raise ValueError("Unbekannter Guard-Aufruf; manuell prüfen.")
        result.append(line)
    if in_block or legacy > 1 or (blocks and legacy):
        raise ValueError("Unvollständige oder doppelte Guard-Einbindung.")
    if action == "uninstall":
        return "".join(result)
    matches = [(i, OVERLAY.match(line)) for i, line in enumerate(result)]
    matches = [(i, m) for i, m in matches if m is not None]
    if len(matches) != 1:
        raise ValueError("Genau ein direkter overlay-fs/enable.sh-Aufruf erforderlich.")
    i, match = matches[0]
    indent = match.group("indent")
    result[i:i] = [indent + s + "\n" for s in (START, CALL, END)]
    return "".join(result)


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] not in ("install", "uninstall"):
        print("Usage: edit_hook.py install|uninstall INPUT OUTPUT", file=sys.stderr)
        return 2
    try:
        # Preserve unrelated original bytes/line endings. Reject CRLF boot
        # files rather than silently transforming them.
        raw = Path(sys.argv[2]).read_bytes().decode("utf-8")
        if "\r" in raw:
            raise ValueError("rcS.local hat CRLF-Zeilenenden; manuell prüfen.")
        output = edit(raw, sys.argv[1])
        Path(sys.argv[3]).write_bytes(output.encode("utf-8"))
        return 0
    except (OSError, UnicodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
