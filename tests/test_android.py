import base64
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from bhash_studio.android import AndroidTarget, Toolchain, run_tool
from bhash_studio.config import dumps, loads
from bhash_studio.errors import StudioError
from bhash_studio.project import BUILD_DIRECTORY, CONFIG, SOURCE, Project


class AndroidTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.project = Project.create(self.root / "ऐप", "हिंदी ऐप")
        self.jar = self.root / "compiler.jar"
        self.jar.write_bytes(b"test compiler fixture")
        self.tools = Toolchain(str(self.jar), sys.executable)
        self.calls = []

    def fixture_runner(self, command, cwd, env, log, cancel):
        if Path(command[0]).stem == "adb":
            self.calls.append(command[1:])
            return "emulator-5554\tdevice\n" if command[1:] == ["devices"] else ""
        if "org.gradle.wrapper.GradleWrapperMain" in command:
            self.calls.append(command)
            apk = cwd / "app/build/outputs/apk/debug/app-debug.apk"
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"APK fixture")
            return ""
        self.assertTrue(all(value.isascii() for value in command[5:]))
        arguments = [base64.urlsafe_b64decode(value).decode("utf-8") for value in command[5:]]
        self.calls.append(arguments)
        if "init" in arguments:
            destination = Path(arguments[2])
            (destination / "src").mkdir(parents=True)
            (destination / "src/greeting.bhash").write_text("old", encoding="utf-8")
            (destination / "gradle.properties").write_text("", encoding="utf-8")
            (destination / "gradle").mkdir()
            (destination / "gradle/bhash-native.gradle").write_text("                commandLine(command)\n", encoding="utf-8")
            (destination / "app/src/main/java/org/bhashitva/androidstarter").mkdir(parents=True)
            manifest = destination / "app/src/main/AndroidManifest.xml"
            manifest.write_text('<manifest xmlns:android="http://schemas.android.com/apk/res/android"><application android:label="@string/app_name"/></manifest>', encoding="utf-8")
        elif arguments[1] in {"build", "run"}:
            apk = Path(arguments[2]) / "app/build/outputs/apk/debug/app-debug.apk"
            apk.parent.mkdir(parents=True)
            apk.write_bytes(b"APK fixture")
        return ""

    def execute(self, operation="export", snapshot=None, *, force=False):
        return AndroidTarget(self.tools, self.fixture_runner).execute(
            self.project, snapshot or self.project.snapshot(), operation, threading.Event(), lambda _: None, force=force)

    def test_export_preserves_authored_source_and_records_inputs(self):
        original = self.project.snapshot()
        output = self.execute()
        self.assertEqual(output.parent.parent, self.project.root / BUILD_DIRECTORY)
        self.assertEqual(self.project.snapshot(), original)
        self.assertEqual((output / "src" / SOURCE).read_text(encoding="utf-8"), original[SOURCE])
        self.assertFalse((output / "src/greeting.bhash").exists())
        self.assertIn("अभिवादन", (output / "bhash.exports").read_text(encoding="utf-8"))
        device_tests = (output / "app/src/androidTest/java/org/bhashitva/androidstarter/StarterTest.kt").read_text(encoding="utf-8")
        self.assertIn("StudioScreenTest", device_tests)
        self.assertNotIn("bhash_greeting", device_tests)
        self.assertEqual(json.loads((output.parent / "build-inputs.json").read_text())["schema"], 1)

    def test_repeated_export_has_isolated_output(self):
        self.assertNotEqual(self.execute(), self.execute())

    def test_run_reuses_apk_and_build_reacts_to_changed_inputs(self):
        self.tools = Toolchain(str(self.jar), sys.executable, str(self.root / "sdk"))
        original = self.execute("build")
        self.calls.clear()
        self.assertEqual(self.execute("run"), original)
        self.assertEqual([call[0] for call in self.calls], ["devices", "-s", "-s"])
        self.assertIn("install", self.calls[1])
        self.assertIn("start", self.calls[2])
        rebuilt = self.execute("build", force=True)
        self.assertNotEqual(rebuilt, original)
        self.assertEqual(self.execute("build"), rebuilt)

        (rebuilt / "app/build/outputs/apk/debug/app-debug.apk").unlink()
        recovered = self.execute("build")
        self.assertNotEqual(recovered, rebuilt)
        manifest = self.project.file("bhash.project")
        manifest.write_text("nullSafety=strict\n", encoding="utf-8")
        configured = self.execute("build")
        self.assertNotEqual(configured, recovered)
        self.jar.write_bytes(b"updated compiler")
        self.assertNotEqual(self.execute("build"), configured)

    def test_export_includes_nested_sources_and_finds_a_handler_in_them(self):
        folder = self.project.root / "सहायक"
        folder.mkdir()
        code = self.project.read(SOURCE)
        self.project.file(SOURCE).write_text("", encoding="utf-8")
        (folder / "स्वागत.bhash").write_text(code, encoding="utf-8")
        (folder / "notes.txt").write_text("not code", encoding="utf-8")
        for name in (BUILD_DIRECTORY, ".studio", ".git"):
            ignored = self.project.root / name
            ignored.mkdir()
            (ignored / "ignored.bhash").write_text("not code", encoding="utf-8")
        output = self.execute()
        self.assertEqual((output / "src/सहायक/स्वागत.bhash").read_text(encoding="utf-8"), code)
        self.assertEqual({file.name for file in (output / "src").rglob("*.bhash")}, {SOURCE, "स्वागत.bhash"})
        self.assertEqual((output.parent / "सहायक/स्वागत.bhash").read_text(encoding="utf-8"), code)
        record = json.loads((output.parent / "build-inputs.json").read_text(encoding="utf-8"))
        self.assertIn("सहायक/स्वागत.bhash", record["sources"])

    def test_network_permission_maps_to_manifest(self):
        snapshot = self.project.snapshot()
        config = loads(snapshot[CONFIG])
        config["संजाल_अनुमति"] = True
        snapshot[CONFIG] = dumps(config)
        output = self.execute(snapshot=snapshot)
        self.assertIn("android.permission.INTERNET", (output / "app/src/main/AndroidManifest.xml").read_text())
        self.assertIn('xmlns:android=', (output / "app/src/main/AndroidManifest.xml").read_text())
        self.assertNotIn('xmlns:ns0=', (output / "app/src/main/AndroidManifest.xml").read_text())

    def test_unimplemented_target_cannot_build(self):
        for target in ("वेब", "डेस्कटॉप"):
            snapshot = self.project.snapshot()
            config = loads(snapshot[CONFIG])
            config["लक्ष्य"] = target
            snapshot[CONFIG] = dumps(config)
            with self.assertRaises(StudioError):
                self.execute(snapshot=snapshot)
        self.assertEqual(self.calls, [])

    def test_missing_toolchain_has_hindi_error(self):
        with self.assertRaisesRegex(StudioError, "कंपाइलर"):
            Toolchain().validate()

    def test_java_home_has_priority_over_path(self):
        with patch.dict(os.environ, {"JAVA_HOME": str(self.root / "jdk")}), patch("shutil.which", return_value="other-java"):
            self.assertIn(str(self.root / "jdk"), Toolchain.discover().java)

    def test_build_calls_gradle_without_shell(self):
        output = self.execute("build")
        if os.name == "nt":
            self.assertEqual(self.calls[-1][-3:], ["gradle/wrapper/gradle-wrapper.jar",
                                                  "org.gradle.wrapper.GradleWrapperMain", ":app:assembleDebug"])
        else:
            self.assertEqual(self.calls[-1][-3:], ["android", "build", str(output)])

    def test_subprocess_success(self):
        text = run_tool([sys.executable, "-c", "print('ok')"], self.root, os.environ.copy(), self.root / "log", threading.Event(), timeout=5)
        self.assertIn("ok", text)

    def test_subprocess_failure_hides_raw_english(self):
        with self.assertRaisesRegex(StudioError, "निर्माण असफल"):
            run_tool([sys.executable, "-c", "raise SystemExit(3)"], self.root, os.environ.copy(), self.root / "log", threading.Event(), timeout=5)

    def test_subprocess_timeout_and_cancel(self):
        event = threading.Event()
        event.set()
        with self.assertRaisesRegex(StudioError, "रोक"):
            run_tool([sys.executable, "-c", "pass"], self.root, os.environ.copy(), self.root / "log", event)
        with self.assertRaisesRegex(StudioError, "अधिक समय"):
            run_tool([sys.executable, "-c", "import time; time.sleep(30)"], self.root, os.environ.copy(), self.root / "log", threading.Event(), timeout=0.3)

    def test_active_process_can_be_cancelled(self):
        event = threading.Event()
        timer = threading.Timer(0.3, event.set)
        timer.start()
        self.addCleanup(timer.cancel)
        with self.assertRaisesRegex(StudioError, "रोक"):
            run_tool([sys.executable, "-c", "import time; time.sleep(30)"], self.root, os.environ.copy(), self.root / "log", event, timeout=5)
