# VenusOverlayGuard

**Version:** v0.1.0  
**Ziel:** Venus OS auf einem Raspberry Pi mit mr-manuel/overlay-fs und SetupHelper (ursprünglich GUI v1).

## Warum dieses Projekt?

Nach einem Venus-OS-Firmwareupdate kann ein persistentes GUI-Overlay ältere QML-Dateien über die neue Firmware legen. Bei einer Anlage mit dbus-serialbattery, SetupHelper und BatteryGuardGui führte das beispielsweise zu:

```text
PageSettings.qml:198:25: PageSettingsPackageManager is not a type
loading QML files failed
```

Der Bildschirm der klassischen Remote Console blieb weiß. Nach dem Aushängen des GUI-Overlays konnte die originale GUI wieder geladen werden.

VenusOverlayGuard setzt deshalb **vor** dem Start von overlay-fs an und ist unabhängig von BatteryGuard, BatteryGuardGui und PackageManager. Es verändert keine Batterie-, BMS-, ESS- oder VRM-Einstellungen.

## Funktionsweise

1. Beim ersten Installieren wird der aktuelle Firmwarestand (vollständige Datei `/opt/victronenergy/version` und der Bootparameter `root=`) gespeichert.
2. Beim nächsten Start prüft der Guard die Identität.
3. Ohne Wechsel bleibt das alte Overlay unverändert.
4. Bei einem Wechsel prüft der Guard, dass das GUI-Overlay noch nicht eingebunden ist.
5. Nur das GUI-Overlay-Verzeichnis `/data/apps/overlay-fs/data/gui` wird dann als Ganzes nach `/data/gui-overlay-backup-<Zeit>-<PID>` verschoben. Es wird nichts gelöscht.
6. Das reguläre overlay-fs-Startscript kann daraufhin ein leeres GUI-Overlay anlegen. SetupHelper versucht wie sonst auch, seine Erweiterungen nach einem Firmwareupdate wiederherzustellen.
7. Der neue Firmwarestand wird erst nach erfolgreicher Sicherung gespeichert.

Andere Overlays, insbesondere `service-templates` und `venus`, bleiben unangetastet. Das Projekt mountet oder unmountet selbst nichts.

## Voraussetzungen

- SSH-Zugang als root auf Venus OS, idealerweise mit einem persistenten SSH-Schlüssel.
- overlay-fs bereits eingerichtet, mit dem direkten Startaufruf in `/data/rcS.local`.
- Unterstützt werden die Aufrufe `bash /data/apps/overlay-fs/enable.sh ...` oder `bash /data/etc/overlay-fs/enable.sh ...`, ebenso mit `sh`.
- Python 3.9 oder neuer für die sichere Bearbeitung der Startdatei (auf dem getesteten Anlagenstand war Python 3.12 vorhanden); Bash für den Startscript.
- **Vor dem ersten Installieren muss das GUI-Overlay mit der aktuell laufenden Firmware funktionieren.** Nicht auf einem bereits beschädigten Overlay initialisieren: sonst würde der falsche Ausgangszustand akzeptiert.

Die erste Installation und spätere Repository-Updates erfolgen bewusst per SSH, nicht über den PackageManager. Der Guard muss zeitlich *vor* overlay-fs und SetupHelper laufen. Es wird kein PackageManager-kompatibles `setup` vorgetäuscht.

## 1. Eigenes GitHub-Repository erstellen (Windows)

1. Die ZIP-Datei entpacken; der Ordner `VenusOverlayGuard` enthält die Repository-Dateien.
2. Auf GitHub ein **leeres** Repository mit Namen `VenusOverlayGuard` erstellen. Kein zusätzliches README, keine Gitignore und keine Lizenz durch GitHub erzeugen lassen, wenn du den folgenden Ablauf nutzt.
3. PowerShell im entpackten Ordner öffnen:

```powershell
git init -b main
git config user.name "Micha854"
git config user.email "DEINE_GITHUB_EMAIL"
git add .
git update-index --chmod=+x install.sh uninstall.sh gui-overlay-guard.sh
git commit -m "Initial release of VenusOverlayGuard v0.1.0"
git remote add origin https://github.com/Micha854/VenusOverlayGuard.git
git push -u origin main
```

Die E-Mail durch die eigene GitHub-E-Mail oder die für dein Konto bereitgestellte Noreply-Adresse ersetzen. Die Beispiele verwenden den vorgesehenen Repository-Namen und deinen bisherigen GitHub-Namespace `Micha854`; bei Abweichungen die URLs anpassen. Falls bereits ein lokales Repository besteht, nicht erneut initialisieren oder die Remote doppelt hinzufügen.

## 2. Installation auf Venus OS (öffentliches GitHub-Repo)

Sobald das Repository veröffentlicht ist, per SSH die folgenden Befehle ausführen. Die Befehle laden das Repository in ein frisches temporäres Verzeichnis und führen den lokalen Installer aus. Sie installieren nichts direkt aus einer Shell-Pipe.

```bash
(
set -e
WORK=$(mktemp -d /tmp/VenusOverlayGuard.XXXXXX)
wget -O "$WORK/repo.zip" \
    https://github.com/Micha854/VenusOverlayGuard/archive/refs/heads/main.zip
unzip -q "$WORK/repo.zip" -d "$WORK"
bash "$WORK/VenusOverlayGuard-main/install.sh"
)
```

Das temporäre Verzeichnis kann anschließend gelöscht werden. Die Installation benötigt danach keine Netzwerkverbindung.

**Privates Repository oder Offline-Installation:** Den entpackten Repository-Ordner per WinSCP auf den Raspberry Pi übertragen (z. B. nach `/tmp/VenusOverlayGuard`) und dort ausführen:

```bash
bash /tmp/VenusOverlayGuard/install.sh
```

Ein bereits manuell eingerichteter Guard mit dem bisherigen Pfad und der bekannten Aufrufzeile wird übernommen. Seine Firmware-ID bleibt erhalten; doppelte Aufrufe werden verhindert. Unbekannte oder mehrdeutige Startkonfigurationen führen zu einem Abbruch, nicht zu einem Überschreiben des Hooks.

Der Installer sichert die vorhandene Startdatei als `/data/rcS.local.backup-...`, wenn eine Änderung nötig ist. Die alte Guard-Datei wird bei einer Änderung ebenfalls gesichert. Nach der Installation ist **kein Neustart erforderlich**.

## 3. Installation überprüfen

```bash
/data/scripts/gui-overlay-guard.sh --status
cat /data/rcS.local
```

Erwartet: `Status: Firmware unverändert.`

In `rcS.local` muss der Guard-Block genau einmal vorkommen, und zwar vor dem Start von overlay-fs:

```bash
# BEGIN VenusOverlayGuard
bash /data/scripts/gui-overlay-guard.sh >> /data/log/gui-overlay-guard.log 2>&1 || true
# END VenusOverlayGuard
bash /data/apps/overlay-fs/enable.sh > /data/apps/overlay-fs/startup.log 2>&1
```

Die restliche Datei (insbesondere SetupHelper) bleibt unverändert. `|| true` sorgt dafür, dass ein Guard-Fehler nicht die anderen Startprozesse blockiert. Im Fehlerfall kann dadurch allerdings das bisherige GUI-Overlay wieder eingebunden werden; der Guard garantiert also nicht, dass die GUI unter allen Umständen startfähig bleibt.

Bei unverändertem Firmwarestand kann man außerdem den normalen Aufruf testen:

```bash
/data/scripts/gui-overlay-guard.sh
```

Erwartet: `Firmware unverändert - Overlay bleibt bestehen.` Dieser Aufruf verändert dann keine Dateien.

## 4. Firmwareupdate und Logdatei

Nach einem Neustart bzw. Firmwareupdate:

```bash
cat /data/log/gui-overlay-guard.log
/data/scripts/gui-overlay-guard.sh --status
ls -ld /data/gui-overlay-backup-* 2>/dev/null
```

Beispiel eines erfolgreichen Firmwarewechsels:

```text
Firmwarewechsel erkannt.
Altes GUI-Overlay gesichert: /data/gui-overlay-backup-20261222-123000-123
GUI-Overlay für neue Firmware vorbereitet.
```

Der Guard setzt voraus, dass er noch **vor** der Einbindung des Overlays startet. Falls `ERROR: GUI-Overlay bereits eingebunden` erscheint, verschiebt er nichts und ändert die Firmware-ID nicht. Nicht im laufenden Betrieb durch Löschen von Overlay-Dateien nachhelfen.

**Nach einem Update zusätzlich prüfen:**
- GUI v1 und PackageManager öffnen.
- Prüfen, ob BatteryGuardGui und die GUI-Erweiterungen von dbus-serialbattery wieder vorhanden sind.
- Falls die Wiederinstallation fehlschlägt, die betroffenen Erweiterungen einzeln prüfen. Den Batterietreiber dafür nicht pauschal deaktivieren.
- Wenn ein anderes Paket `rcS.local` umschreibt, mit `cat /data/rcS.local` überprüfen und den Installer bei Bedarf erneut ausführen.

Sicherungen werden bewusst nicht automatisch gelöscht. Bei Bedarf alte, nicht mehr benötigte Sicherungsordner erst nach erfolgreichem Funktionstest manuell entfernen. Speicherplatz auf `/data` im Auge behalten. Das Log enthält nur Meldungen pro Start und benötigt üblicherweise wenig Speicherplatz.

## 5. Komplette Neuinstallation/Wiederherstellung

Ein normales Firmwareupdate erhält die Dateien unter `/data`. Bei einem Neu-Flash der SD-Karte mit Verlust dieser Partition gehen sie verloren.

1. Venus OS neu installieren und SSH aktivieren.
2. SetupHelper, overlay-fs/dbus-serialbattery und ggf. weitere erforderliche Treiber installieren.
3. BatteryAggregator, BatteryGuard und BatteryGuardGui nach deren eigener Anleitung installieren und konfigurieren, falls verwendet.
4. Sicherstellen, dass die GUI mit der neuen Firmware funktioniert.
5. VenusOverlayGuard erneut gemäß Abschnitt 2 installieren.

Der Installer erstellt das Firmware-Kennzeichen und den Autostart selbständig. **Die alte `firmware.id`, die früheren `rcS.local`-Sicherungen und alte GUI-Overlays nicht auf eine frisch installierte Firmware zurückkopieren.** Das Repository genügt zur Wiederherstellung des Guards. BatteryGuard-Einstellungen, SSH-Schlüssel und andere Anlagendaten sind davon unabhängig und müssen separat gesichert werden.

## 6. Repository-/Script-Update

Die neuen Dateien in das GitHub-Repo pushen und Abschnitt 2 erneut ausführen. Der Installer ist wiederholbar; der bestehende Firmwarestand wird nicht zurückgesetzt.

Wenn eine Firmware-ID nicht zur aktuell laufenden Firmware passt, bricht der Installer absichtlich ab. Erst das Overlay und die GUI reparieren. Nicht die Firmware-ID blind neu setzen.

## 7. Deinstallation

Mit den Repository-Dateien auf dem Raspberry Pi:

```bash
bash /tmp/VenusOverlayGuard/uninstall.sh
```

Falls ein anderes Verzeichnis verwendet wurde, den Pfad entsprechend anpassen.

Der Deinstaller entfernt nur die bekannte Guard-Autostart-Einbindung, archiviert das installierte Script und die Firmware-ID und lässt Overlays, Logs und sonstige Konfigurationen bestehen. Er startet keine Dienste neu. Die automatische Overlay-Bereinigung findet danach nicht mehr statt.

## Dateistruktur

```text
VenusOverlayGuard/
├── install.sh
├── uninstall.sh
├── gui-overlay-guard.sh
├── version
├── README.md
├── .gitattributes
├── .gitignore
├── lib/
│   └── edit_hook.py
└── tests/
    └── test_guard.py
```

Installierte Dateien:

| Pfad | Inhalt |
| --- | --- |
| `/data/scripts/gui-overlay-guard.sh` | Guard, läuft vor overlay-fs |
| `/data/conf/GuiOverlayGuard/firmware.id` | Aktuelle Firmware-Identität |
| `/data/rcS.local` | Markierter Startblock |
| `/data/log/gui-overlay-guard.log` | Startmeldungen |
| `/data/gui-overlay-backup-...` | Alte GUI-Overlays |

## Tests und Grenzen

Lokal testen (Python 3 und Bash):

```bash
python3 -m unittest discover -s tests -v
```

Die Tests verwenden ein temporäres, simuliertes Venus-Dateisystem über `VOG_TEST_ROOT`; sie greifen nicht auf reale Geräte, Mounts oder Systemdateien zu. 16 Tests bestanden bei Erstellung von v0.1.0. Dazu gehören Firmwarewechsel, Root-Slot-Wechsel, Schreibschutz bei eingebundenem Overlay, Migration der manuellen Version, wiederholbare Installation und Deinstallation.

**Nicht auf einem realen Raspberry Pi mit einem tatsächlichen Firmwarewechsel getestet.** Das manuelle Aushängen des problematischen Overlays wurde in der ursprünglichen Anlage erfolgreich erprobt, nicht der hier verpackte automatische Firmwarewechsel.

- Das Projekt ist speziell für den beobachteten GUI-Overlay-Pfad ausgelegt. Andere Installationen können andere Pfade oder Boot-Reihenfolgen verwenden.
- Firmware-Reinstallation mit identischer Versionsdatei *und* identischem `root=`-Parameter wird nicht erkannt; auch ein fehlender `root=`-Parameter schränkt die Erkennung von Root-Slot-Wechseln ein.
- Der Guard macht veraltete QML-Erweiterungen nicht automatisch kompatibel zu neuen Firmwareversionen.
- Auf eine erfolgreiche Neuinstallation aller GUI-Erweiterungen durch SetupHelper besteht keine Garantie.
- Keine automatische Sicherung von BMS-/ESS-/BatteryGuard-Einstellungen.
- Die Repository-Erstellung bei GitHub, Veröffentlichung und der eigentliche Anlagen-Praxistest erfolgen durch den Betreiber.

Hintergrund zu den persistenten Startdateien: [Victron Energy – Venus OS: Root Access](https://www.victronenergy.com/live/ccgx:root_access). Overlay-Mechanismus: [mr-manuel/venus-os_overlay-fs](https://github.com/mr-manuel/venus-os_overlay-fs).
