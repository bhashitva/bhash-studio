import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys
from threading import Event
import time
import unittest
from urllib.request import Request, urlopen

from bhash_studio.android import Toolchain
from bhash_studio.errors import StudioError
from bhash_studio.project import LAYOUT, SOURCE, WEB_FILES, Project
from bhash_studio.web import JAVA_ENCODING, WebTarget, server_arguments, validate_web


class WebProjectTests(unittest.TestCase):
    def test_web_project_opens_and_includes_nested_sources(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Project.create(Path(temporary) / "वेब-परीक्षण", "कार्य", "वेब")
            reopened = Project.open(project.root)
            project.add_folder("सेवा")
            project.add_file("नियम.bhash", folder="सेवा")
            snapshot = reopened.snapshot()
            self.assertEqual(set(snapshot), {*WEB_FILES, "सेवा/नियम.bhash"})
            self.assertTrue(project.file("assets/app.js").is_file())
            self.assertNotIn(LAYOUT, snapshot)
            self.assertEqual(validate_web(snapshot)[1]["dev"]["port"], 8080)

    def test_build_reuses_output_and_reacts_to_source_config_and_asset_edits(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            project = Project.create(root / "web", "Web", "वेब")
            compiler = root / "compiler.jar"
            compiler.write_bytes(b"test")
            calls = []

            def compile_web(command, cwd, env, log, cancel):
                calls.append(command)
                (cwd / command[-1]).write_bytes(b"fixture")

            target = WebTarget(Toolchain(str(compiler), sys.executable), compile_web)

            def build(**options):
                return target.build(project, project.snapshot(), "dev", Event(), lambda _: None, **options)

            original = build()
            self.assertEqual(build(), original)
            self.assertEqual(len(calls), 1)
            rebuilt = build(force=True)
            self.assertNotEqual(rebuilt, original)
            self.assertEqual(build(), rebuilt)
            native = build(debug=True)
            self.assertNotEqual(native.parent, rebuilt)
            self.assertEqual(build(debug=True), native)
            self.assertEqual(build(), rebuilt)

            changed = rebuilt
            for filename, contents in (("assets/app.js", "// updated"),
                                       (SOURCE, project.read(SOURCE) + "\n// updated"),
                                       ("bhash.project", "nullSafety=strict\n")):
                project.file(filename).write_text(contents, encoding="utf-8")
                output = build()
                self.assertNotEqual(output, changed)
                changed = output
            (changed / "index.html").unlink()
            self.assertNotEqual(build(), changed)

    def test_web_profile_rejects_invalid_port_before_creating_project(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "web"
            profiles = {"dev": {"port": True}, "staging": {"port": 8081}, "prod": {"port": 8080}}
            with self.assertRaises(StudioError):
                Project.create(root, "Web", "वेब", profiles)
            self.assertFalse(root.exists())


@unittest.skipUnless(os.environ.get("BHASH_STUDIO_WEB_TESTS") == "1", "Enable with Bhash and Java")
class WebIntegrationTests(unittest.TestCase):
    def test_build_reports_original_source_lines(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Project.create(Path(temporary) / "web", "Web", "वेब")
            source = 'फलन मुख्य() -> शून्य {\n मान नाम: पूर्णांक = "पाठ";\n लिखो(अघोषित);\n}\n'
            project.file(SOURCE).write_text(source, encoding="utf-8")
            target = WebTarget(Toolchain.discover())
            with self.assertRaises(StudioError) as context:
                target.build(project, project.snapshot(), "dev", Event(), lambda _: None)
            self.assertIn(f"{SOURCE} — पंक्ति 2, स्थान ", str(context.exception))
            self.assertIn(f"{SOURCE} — पंक्ति 3, स्थान ", str(context.exception))

    def test_generated_bundle_serves_html_and_persists_hindi_crud(self):
        with tempfile.TemporaryDirectory() as temporary:
            project = Project.create(Path(temporary) / "वेब-परीक्षण", "कार्य", "वेब")
            tools = Toolchain.discover()
            target = WebTarget(tools)
            snapshot = project.snapshot()
            bundle = target.build(project, snapshot, "staging", Event(), print)
            self.assertEqual(target.build(project, snapshot, "staging", Event(), print), bundle)
            self.assertIn("ENV BHASH_ENV=staging", (bundle / "Dockerfile").read_text())
            command = [tools.java, *JAVA_ENCODING, "-jar", "app.jar",
                       *server_arguments("127.0.0.1", 0, "test.db")]
            log = bundle.parent / "server.log"
            with log.open("wb") as output, subprocess.Popen(
                command, cwd=bundle, env={**tools.environment(), "BHASH_ENV": "staging"},
                stdout=output, stderr=subprocess.STDOUT,
            ) as server:
                try:
                    deadline = time.monotonic() + 20
                    while time.monotonic() < deadline and server.poll() is None:
                        match = re.search(r"READY ([0-9]+)", log.read_text(encoding="utf-8"))
                        if match:
                            break
                        time.sleep(0.1)
                    else:
                        self.fail(log.read_text(encoding="utf-8"))
                    url = f"http://127.0.0.1:{match[1]}"

                    def request(path, method="GET", payload=None):
                        headers = {"Content-Type": "application/json"} if payload is not None else {}
                        body = json.dumps(payload, ensure_ascii=False).encode() if headers else None
                        with urlopen(Request(url + path, body, headers, method=method), timeout=5) as response:
                            return response.read()

                    self.assertIn("मेरे कार्य", request("/").decode())
                    self.assertIn("fetch(", request("/assets/app.js").decode())
                    self.assertIn("font:", request("/assets/app.css").decode())
                    self.assertIn("ठीक", request("/health").decode())
                    request("/api/tasks", "POST", {"id": "yantra", "title": "परीक्षण"})
                    request("/api/tasks/yantra", "PUT", {"title": "परीक्षण", "done": True})
                    self.assertEqual(json.loads(request("/api/tasks")),
                                     [{"id": "yantra", "title": "परीक्षण", "done": True}])
                    request("/api/tasks/yantra", "DELETE")
                    self.assertEqual(json.loads(request("/api/tasks")), [])
                finally:
                    server.terminate()
                    try:
                        server.wait(timeout=15)
                    except subprocess.TimeoutExpired:
                        server.kill()
            self.assertTrue((bundle / "test.db").is_file())
            self.assertIn("server_started", log.read_text(encoding="utf-8"))
