"""Reuse completed builds when their inputs still match."""

import hashlib
import json
from pathlib import Path

from . import __version__
from .project import BUILD_DIRECTORY, atomic_write


BUILD_ENV = {"PATH", "JAVA_TOOL_OPTIONS", "JDK_JAVA_OPTIONS", "GRADLE_OPTS", "GRADLE_USER_HOME"}


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def build_key(project, snapshot, tools, env, assets=None):
    java = Path(tools.java).resolve()
    stat = java.stat()
    sdk = env.get("ANDROID_HOME") or env.get("ANDROID_SDK_ROOT")
    packages = []
    if sdk:
        root = Path(sdk)
        for pattern in ("platform-tools/source.properties", "platforms/*/source.properties",
                        "build-tools/*/source.properties", "ndk/*/source.properties"):
            packages.extend((path.relative_to(root).as_posix(), file_hash(path))
                            for path in sorted(root.glob(pattern)))
    inputs = {
        "project": str(project.root),
        "studio": __version__,
        "snapshot": snapshot,
        "compiler": file_hash(Path(tools.compiler)),
        "java": (str(java), stat.st_size, stat.st_mtime_ns),
        "sdk": (sdk, packages),
        "environment": {name: value for name, value in env.items()
                        if name.startswith("BHASH_") or name in BUILD_ENV},
        "assets": {str(name): hashlib.sha256(data).hexdigest() for name, data in (assets or {}).items()},
    }
    return hashlib.sha256(json.dumps(inputs, sort_keys=True).encode("utf-8")).hexdigest()


def previous_build(project, mode, key, required):
    latest = None
    for name in project.previous_builds():
        job = project.file(BUILD_DIRECTORY) / name
        marker = job / "completed-build.json"
        try:
            if marker.resolve() != marker:
                continue
            record = json.loads(marker.read_text(encoding="utf-8"))
            if not isinstance(record, dict) or record.get("mode") != mode:
                continue
            time = marker.stat().st_mtime_ns
        except (OSError, ValueError):
            continue
        if latest is None or time > latest[0]:
            latest = time, job, record.get("key")
    if latest is not None:
        _, job, saved_key = latest
        if saved_key == key and all((job / path).is_file() and (job / path).resolve() == job / path for path in required):
            return job
    return None


def complete_build(job, mode, key, cancel):
    if not cancel.is_set():
        atomic_write(job / "completed-build.json", json.dumps({"mode": mode, "key": key}))
