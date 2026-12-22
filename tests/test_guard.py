import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HOOK = """#!/bin/bash

# SetupHelper reinstall
bash /data/apps/overlay-fs/enable.sh > /data/apps/overlay-fs/startup.log 2>&1
if [ -f /data/SetupHelper/reinstallMods ]; then
        nohup /data/SetupHelper/reinstallMods > /dev/null &
fi
"""
LEGACY = (
    "# GUI-Overlay bei Firmwarewechsel vorbereiten\n"
    "bash /data/scripts/gui-overlay-guard.sh >> /data/log/gui-overlay-guard.log 2>&1 || true\n\n"
)
OLD_CALL = "bash /data/scripts/gui-overlay-guard.sh"


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        self.env = {**os.environ, "VOG_TEST_ROOT": str(self.root)}
        self.write("opt/victronenergy/version", "v3.87\nVictron Energy\n20261221100000\n")
        self.write("proc/cmdline", "quiet root=/dev/mmcblk0p2 rw\n")
        self.write("proc/mounts", "/dev/root / ext4 rw 0 0\n")
        self.write("data/rcS.local", HOOK)
        self.path("data/rcS.local").chmod(0o755)
        self.write("data/apps/overlay-fs/data/gui/upper/qml/PageSettings.qml", "old QML")
        self.write("data/apps/overlay-fs/data/service-templates/upper/keep", "driver")
        self.write("data/apps/overlay-fs/data/venus/upper/keep", "web")
        self.write("data/conf/BatteryGuard/state.json", "do not touch")

    def path(self, rel):
        return self.root / rel

    def write(self, rel, content):
        path = self.path(rel)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def call(self, script, *args, expected=0):
        proc = subprocess.run(
            ["bash", str(REPO / script), *args],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=10,
        )
        self.assertEqual(proc.returncode, expected, proc.stdout)
        return proc.stdout

    def guard(self, *args, expected=0):
        return self.call("gui-overlay-guard.sh", *args, expected=expected)

    def state(self):
        return self.path("data/conf/GuiOverlayGuard/firmware.id").read_text()

    def overlay(self):
        return self.path("data/apps/overlay-fs/data/gui")

    def backups(self):
        return list(self.path("data").glob("gui-overlay-backup-*"))

    def change_version(self):
        self.write("opt/victronenergy/version", "v3.88\nVictron Energy\nnew build\n")

    def assert_other_storage_untouched(self):
        self.assertEqual(self.path("data/apps/overlay-fs/data/service-templates/upper/keep").read_text(), "driver")
        self.assertEqual(self.path("data/apps/overlay-fs/data/venus/upper/keep").read_text(), "web")
        self.assertEqual(self.path("data/conf/BatteryGuard/state.json").read_text(), "do not touch")

    def test_normal_boot_never_moves_overlay(self):
        self.guard("--init")
        old = self.state()
        self.assertIn("Firmware unverändert", self.guard())
        self.assertEqual(self.state(), old)
        self.assertTrue(self.overlay().exists())
        self.assertEqual(self.backups(), [])

    def test_new_firmware_archives_only_gui(self):
        self.guard("--init")
        self.change_version()
        self.assertIn("gesichert", self.guard())
        self.assertFalse(self.overlay().exists())
        self.assertEqual(len(self.backups()), 1)
        self.assertEqual((self.backups()[0] / "upper/qml/PageSettings.qml").read_text(), "old QML")
        self.assertIn("v3.88", self.state())
        self.assert_other_storage_untouched()
        self.guard()
        self.assertEqual(len(self.backups()), 1)

    def test_same_version_different_root_slot(self):
        self.guard("--init")
        self.write("proc/cmdline", "quiet root=/dev/mmcblk0p3 rw\n")
        self.guard()
        self.assertFalse(self.overlay().exists())
        self.assertIn("root=/dev/mmcblk0p3", self.state())

    def test_mounted_target_is_refused(self):
        self.guard("--init")
        before = self.state()
        self.change_version()
        self.write("proc/mounts", "OL_gui /opt/victronenergy/gui overlay rw 0 0\n")
        self.assertIn("eingebunden", self.guard(expected=1))
        self.assertTrue(self.overlay().exists())
        self.assertEqual(before, self.state())
        self.assertEqual(self.backups(), [])

    def test_mounted_merged_is_refused(self):
        self.guard("--init")
        self.change_version()
        self.write("proc/mounts", "OL_gui /data/apps/overlay-fs/data/gui/merged overlay rw 0 0\n")
        self.guard(expected=1)
        self.assertTrue(self.overlay().exists())

    def test_uninitialized_guard_refuses_to_guess(self):
        self.guard(expected=1)
        self.assertTrue(self.overlay().exists())

    def test_init_never_overwrites_existing_identity(self):
        self.guard("--init")
        previous = self.state()
        self.change_version()
        self.guard("--init")
        self.assertEqual(previous, self.state())
        self.guard("--status", expected=3)

    def test_status_is_read_only(self):
        self.guard("--init")
        old = self.state()
        self.change_version()
        self.guard("--status", expected=3)
        self.assertEqual(self.state(), old)
        self.assertTrue(self.overlay().exists())

    def test_install_idempotent(self):
        self.call("install.sh")
        hook = self.path("data/rcS.local").read_text()
        self.assertLess(hook.index(OLD_CALL), hook.index("bash /data/apps/overlay-fs/enable.sh"))
        self.assertIn("nohup /data/SetupHelper/reinstallMods", hook)
        self.assertEqual(hook.count(OLD_CALL), 1)
        self.assertEqual(self.path("data/rcS.local").stat().st_mode & 0o777, 0o755)
        self.call("install.sh")
        self.assertEqual(hook, self.path("data/rcS.local").read_text())
        self.assertTrue(self.overlay().exists())
        self.assert_other_storage_untouched()

    def test_legacy_migration_retains_identity(self):
        self.write("data/rcS.local", HOOK.replace("# SetupHelper reinstall\n", LEGACY + "# SetupHelper reinstall\n"))
        self.write("data/scripts/gui-overlay-guard.sh", "#!/bin/bash\n# original script\n")
        self.guard("--init")
        previous = self.state()
        self.call("install.sh")
        self.assertEqual(previous, self.state())
        hook = self.path("data/rcS.local").read_text()
        self.assertEqual(hook.count(OLD_CALL), 1)
        self.assertIn("# BEGIN VenusOverlayGuard", hook)
        self.assertNotIn("# GUI-Overlay bei Firmwarewechsel vorbereiten", hook)

    def test_uninstall_preserves_original_startup_and_data(self):
        self.call("install.sh")
        self.call("uninstall.sh")
        self.assertEqual(self.path("data/rcS.local").read_text(), HOOK)
        self.assertFalse(self.path("data/scripts/gui-overlay-guard.sh").exists())
        self.assertFalse(self.path("data/conf/GuiOverlayGuard/firmware.id").exists())
        self.assertTrue(self.overlay().exists())
        self.assert_other_storage_untouched()
        self.call("uninstall.sh")

    def test_install_abort_if_overlay_start_not_found(self):
        original = "#!/bin/bash\necho custom\n"
        self.write("data/rcS.local", original)
        self.call("install.sh", expected=1)
        self.assertEqual(self.path("data/rcS.local").read_text(), original)
        self.assertFalse(self.path("data/scripts/gui-overlay-guard.sh").exists())

    def test_install_abort_if_identity_changed(self):
        self.call("install.sh")
        old = self.state()
        hook = self.path("data/rcS.local").read_text()
        self.change_version()
        self.call("install.sh", expected=1)
        self.assertEqual(old, self.state())
        self.assertEqual(hook, self.path("data/rcS.local").read_text())

    def test_ambiguous_hooks_abort(self):
        original = HOOK + "bash /data/apps/overlay-fs/enable.sh\n"
        self.write("data/rcS.local", original)
        self.call("install.sh", expected=1)
        self.assertEqual(self.path("data/rcS.local").read_text(), original)

    def test_no_old_overlay_yet(self):
        self.guard("--init")
        # No GUI layer was installed on the new firmware.
        import shutil
        shutil.rmtree(self.overlay())
        self.change_version()
        self.guard()
        self.assertIn("v3.88", self.state())
        self.assertEqual(self.backups(), [])

    def test_alternate_overlay_path(self):
        self.write("data/rcS.local", HOOK.replace("/data/apps/overlay-fs/enable.sh", "/data/etc/overlay-fs/enable.sh"))
        self.call("install.sh")
        hook = self.path("data/rcS.local").read_text()
        self.assertLess(hook.index(OLD_CALL), hook.index("/data/etc/overlay-fs/enable.sh"))


if __name__ == "__main__":
    unittest.main()
