import os
from pathlib import Path
import tempfile
import threading
import unittest

from bhash_studio.android import AndroidTarget, Toolchain
from bhash_studio.project import SOURCE, Project


@unittest.skipUnless(os.environ.get("BHASH_STUDIO_ANDROID_TESTS") == "1", "Enable with a real Bhash compiler and Android SDK")
class AndroidIntegrationTests(unittest.TestCase):
    def test_real_apk_build(self):
        # Keep artifacts when requested, so a failed Gradle build can be diagnosed.
        location = os.environ.get("BHASH_STUDIO_TEST_OUTPUT")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(location or temp)
            root.mkdir(parents=True, exist_ok=True)
            project = Project.create(root / "हिंदी-निर्माण", "भाष परीक्षण")
            helper = project.root / "सहायक"
            helper.mkdir()
            (helper / "नाम.bhash").write_text(
                'फलन सजाएँ(नाम: पाठ) -> पाठ { लौटाओ "नमस्ते, " + नाम + "!"; }\n',
                encoding="utf-8",
            )
            project.file(SOURCE).write_text(
                "फलन अभिवादन(नाम: पाठ) -> पाठ { लौटाओ सजाएँ(नाम); }\n",
                encoding="utf-8",
            )
            target = AndroidTarget(Toolchain.discover())
            snapshot = project.snapshot()

            def report(text):
                print(text, flush=True)

            output = target.execute(project, snapshot, "build", threading.Event(), report)
            self.assertEqual(target.execute(project, snapshot, "build", threading.Event(), report), output)
            apk = output / "app/build/outputs/apk/debug/app-debug.apk"
            self.assertTrue(apk.is_file())
            self.assertGreater(apk.stat().st_size, 100_000)
