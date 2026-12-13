"""Build and run Bhash web applications without Android tooling."""

import json
import os
from pathlib import Path
import re
import shutil
import uuid

from .android import run_tool
from .build_cache import build_key, complete_build, previous_build
from .config import loads, validate_config
from .errors import StudioError
from .compiler_options import profile as parse_language_profile, with_profile
from .project import BUILD_DIRECTORY, CONFIG, SCRATCH_DIRECTORY, SOURCE, WEB_ASSETS, WEB_PAGE, WEB_PROFILES, atomic_write


DEFAULT_PROFILES = {
    "dev": {"port": 8080},
    "staging": {"port": 8081},
    "prod": {"port": 8080},
}
JAVA_ENCODING = ("-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8")


def validate_profiles(profiles):
    if not isinstance(profiles, dict) or not DEFAULT_PROFILES.keys() <= profiles.keys():
        raise StudioError("परिवेश में dev, staging और prod रखें।")
    for name, profile in profiles.items():
        if not re.fullmatch(r"[a-z][a-z0-9-]{0,31}", name):
            raise StudioError(f"परिवेश का नाम अमान्य है — {name}")
        if (not isinstance(profile, dict) or profile.keys() != {"port"}
                or type(profile["port"]) is not int or not 1 <= profile["port"] <= 65535):
            raise StudioError(f"परिवेश ‘{name}’ में केवल port रखें, जिसका मान 1 से 65535 हो।")
    return profiles


def validate_web(snapshot):
    config = validate_config(loads(snapshot[CONFIG]))
    if config["लक्ष्य"] != "वेब":
        raise StudioError("वेब निर्माण के लिए वेब परियोजना खोलें।")
    if not snapshot[WEB_PAGE].strip() or not snapshot[SOURCE].strip():
        raise StudioError("वेब परियोजना के मुख्य भाष स्रोत और index.html में कोड लिखें।")
    return config, validate_profiles(loads(snapshot[WEB_PROFILES]))


def server_arguments(host, port, database):
    return [f"--host={host}", f"--port={port}", f"--db={database}", "--page=index.html"]


def read_assets(source):
    assets = {}

    def visit(folder):
        for path in folder.iterdir():
            if path.name.startswith(".") or path.is_symlink() or path.resolve() != path:
                continue
            if path.is_dir():
                visit(path)
            elif path.is_file() and path.suffix != ".bhash":
                assets[path.relative_to(source)] = path.read_bytes()

    if source.is_dir():
        visit(source)
    return assets

class WebTarget:
    def __init__(self, tools, runner=run_tool):
        self.tools = tools
        self.runner = runner

    def build(self, project, snapshot, profile, cancel, report, *, debug=False, force=False):
        _, profiles = validate_web(snapshot)
        if profile not in profiles:
            raise StudioError(f"परिवेश नहीं मिला — {profile}")
        self.tools.validate()
        if cancel.is_set():
            raise StudioError("कार्य रोक दिया गया।")
        snapshot = dict(snapshot)
        manifest = project.file("bhash.project")
        if "bhash.project" not in snapshot and manifest.is_file():
            snapshot["bhash.project"] = project.read("bhash.project")
        language_profile = parse_language_profile(snapshot.get("bhash.project", ""))
        assets = read_assets(project.file(WEB_ASSETS))
        env = self.tools.environment()
        key = build_key(project, snapshot, self.tools, env, assets)
        mode = f"web-debug:{profile}" if debug else f"web:{profile}"
        executable = ("server.exe" if os.name == "nt" else "server") if debug else "app.jar"
        base = Path(profile)
        required = [base / executable, base / WEB_PAGE, *(base / WEB_ASSETS / name for name in assets)]
        if not debug:
            required.append(base / "Dockerfile")
        cached = None if force else previous_build(project, mode, key, required)
        if cached is not None:
            report(f"पूर्व निर्माण उपयोग में है — {cached}")
            return cached / base / executable if debug else cached / base
        job = project.file(Path(BUILD_DIRECTORY) / uuid.uuid4().hex[:16])
        job.mkdir(parents=True)
        log = job / "tool-output.log"
        log.touch()
        bundle = job / profile
        source_root = job / "src"
        bundle.mkdir()
        for filename, text in snapshot.items():
            if filename.endswith(".bhash"):
                path = source_root / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                atomic_write(path, text)
        atomic_write(job / "bhash.project", with_profile("name=yantra-web\nsources=src\n", language_profile))
        shutil.copyfile(self.tools.compiler, job / "compiler.jar")
        report(f"वेब निर्माण — {profile}\nकंपाइलर लॉग — {log}")
        target = ["--target", "native", "--debug"] if debug else ["--target", "jvm"]
        try:
            self.runner([self.tools.java, *JAVA_ENCODING, "-jar", "compiler.jar", "compile",
                         "bhash.project", *target, "-o", f"{profile}/{executable}"],
                        job, env, log, cancel)
        except StudioError as error:
            if debug and not cancel.is_set():
                raise StudioError(f"मूल-मशीन डिबग निर्माण असफल हुआ। कंपाइलर लॉग — {log}\n{error}") from error
            raise
        if not (bundle / executable).is_file():
            raise StudioError(f"कंपाइलर ने {executable} नहीं बनाया। लॉग देखें — {log}")
        atomic_write(bundle / WEB_PAGE, snapshot[WEB_PAGE])
        (bundle / WEB_ASSETS).mkdir()
        for name, data in assets.items():
            path = bundle / WEB_ASSETS / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if debug:
            complete_build(job, mode, key, cancel)
            return bundle / executable
        port = profiles[profile]["port"]
        command = ["java", *JAVA_ENCODING, "-jar", "app.jar",
                   *server_arguments("0.0.0.0", port, "/data/tasks.db")]
        atomic_write(bundle / "Dockerfile",
                     "FROM eclipse-temurin:21-jre\nWORKDIR /app\n"
                     "RUN mkdir /data && chown 10001:10001 /data\n"
                     "COPY app.jar index.html ./\nCOPY assets/ assets/\nUSER 10001:10001\n"
                     f"ENV BHASH_ENV={profile}\nEXPOSE {port}\nVOLUME [\"/data\"]\n"
                     f"ENTRYPOINT {json.dumps(command)}\n")
        complete_build(job, mode, key, cancel)
        return bundle

    def serve(self, project, snapshot, cancel, report, ready, *, force=False):
        bundle = self.build(project, snapshot, "dev", cancel, report, force=force)
        _, profiles = validate_web(snapshot)
        port = profiles["dev"]["port"]
        arguments = self.local_arguments(project, port)
        log = bundle.parent / "server.log"
        report(f"स्थानीय वेब सर्वर शुरू हो रहा है। सर्वर लॉग — {log}")
        env = self.tools.environment()
        env["BHASH_ENV"] = "dev"
        announced = False
        log_start = log.stat().st_size if log.is_file() else 0

        def check_ready():
            nonlocal announced
            if not announced:
                with log.open("rb") as stream:
                    stream.seek(log_start)
                    if f"READY {port}".encode() not in stream.read(65536).splitlines():
                        return
                announced = True
                ready(port)
                report(f"स्थानीय वेब सर्वर तैयार है — http://127.0.0.1:{port}/")

        self.runner([self.tools.java, *JAVA_ENCODING, "-jar", "app.jar",
                     *arguments],
                    bundle, env, log, cancel, timeout=float("inf"), on_wait=check_ready)

    @staticmethod
    def local_arguments(project, port, environment="dev"):
        data = Path(SCRATCH_DIRECTORY) / "web-data" / environment / "tasks.db"
        project.file(data).parent.mkdir(parents=True, exist_ok=True)
        database = Path("..", "..", "..") / data
        return server_arguments("127.0.0.1", port, database.as_posix())
