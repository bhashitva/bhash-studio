import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event
import unittest

from bhash_studio.android import Toolchain
from bhash_studio.errors import StudioError
from bhash_studio.python_project import run_python_project


@unittest.skipUnless(os.environ.get("BHASH_COMPILER_JAR"), "Needs Bhash compiler 0.33.0")
class PythonProjectTests(unittest.TestCase):
    def test_managed_environment_and_python_targets(self):
        tools = Toolchain.discover()
        with TemporaryDirectory() as temp:
            root = Path(temp) / "पाइथन project"
            source = root / "src"
            source.mkdir(parents=True)
            python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
            (root / "bhash.project").write_text(
                f"name=yantra-python\nsources=src\npython.version={python_version}\n",
                encoding="utf-8",
            )
            (source / "main.bhash").write_text(
                'आयात मानक.पाइथन;\n'
                'फलन मुख्य() -> शून्य { लिखो(पाइथन.आह्वान("math", "factorial", "[5]")); }\n',
                encoding="utf-8",
            )
            cancel = Event()
            run_python_project(tools, root, "setup", "jvm", cancel, sys.executable)
            self.assertTrue((root / ".bhash" / "python").is_dir())
            for target in os.environ.get("BHASH_YANTRA_PYTHON_TARGETS", "jvm").split(","):
                with self.subTest(target=target):
                    if target == "wasm-browser":
                        run_python_project(tools, root, "setup", target, cancel)
                    run_python_project(tools, root, "doctor", target, cancel)
                    if target != "wasm-browser":
                        self.assertEqual(run_python_project(tools, root, "run", target, cancel).strip(), "120")
            cancel.set()
            with self.assertRaisesRegex(StudioError, "कार्य रोक"):
                run_python_project(tools, root, "doctor", "jvm", cancel)

    def test_reports_original_compiler_diagnostics(self):
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(StudioError, r"BH8201|bhash\.project"):
                run_python_project(Toolchain.discover(), temp, "doctor", "jvm", Event())
