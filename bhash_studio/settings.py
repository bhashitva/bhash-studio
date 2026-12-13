"""Per-user tool settings for Bhash Yantra."""

from dataclasses import asdict
import json
import os
from pathlib import Path
import re
import sys

from .android import Toolchain
from .config import MAX_SOURCE
from .errors import StudioError
from .project import BUILD_DIRECTORY, SCRATCH_DIRECTORY, atomic_write


def settings_path():
    home = Path.home()
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        configured = Path(os.environ.get("XDG_CONFIG_HOME", ""))
        base = configured if configured.is_absolute() else home / ".config"
    return base / "bhash-yantra" / "settings.json"


def load_settings(path, defaults, *, installed=False):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults, ""
    except (OSError, ValueError) as error:
        raise StudioError("सहेजी गई औज़ार सेटिंग नहीं पढ़ी जा सकी। डिफ़ॉल्ट सेटिंग उपयोग में हैं।") from error
    fields = asdict(defaults)
    if not isinstance(saved, dict) or any(
        key in saved and not isinstance(saved[key], str) for key in (*fields, "device")
    ):
        raise StudioError("सहेजी गई औज़ार सेटिंग का रूप गलत है। डिफ़ॉल्ट सेटिंग उपयोग में हैं।")
    selected = {key: saved.get(key, value) for key, value in fields.items()}
    if installed:
        compiler = Path(selected["compiler"])
        if (saved.get("compiler_override") is not True
                or compiler.suffix.lower() != ".jar" or not compiler.is_file()):
            selected["compiler"] = defaults.compiler
        for key in ("java", "sdk", "debugger"):
            if not selected[key] or not Path(selected[key]).exists():
                selected[key] = fields[key]
    return Toolchain(**selected), saved.get("device", "")


def save_settings(path, tools, device, *, compiler_override=None):
    saved = {**asdict(tools), "device": device}
    if compiler_override is not None:
        saved["compiler_override"] = compiler_override
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        atomic_write(path, json.dumps(saved, ensure_ascii=False, indent=2) + "\n")
    except OSError as error:
        raise StudioError(f"औज़ार सेटिंग सहेजी नहीं जा सकी — {path}") from error


def load_session(path):
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise StudioError("पिछली परियोजना की जानकारी नहीं पढ़ी जा सकी।") from error
    if not isinstance(saved, dict):
        raise StudioError("पिछली परियोजना की जानकारी का रूप गलत है।")
    project, tabs, active = saved.get("project"), saved.get("tabs"), saved.get("active")
    if (not isinstance(project, str) or not Path(project).is_absolute()
            or not isinstance(tabs, list) or any(not isinstance(name, str) or not name for name in tabs)
            or (active is not None and not isinstance(active, str))):
        raise StudioError("पिछली परियोजना की जानकारी का रूप गलत है।")
    return project, tabs, active


def save_session(path, project, tabs, active):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        saved = {"project": str(project), "tabs": list(tabs), "active": active}
        atomic_write(path, json.dumps(saved, ensure_ascii=False, indent=2) + "\n")
    except OSError as error:
        raise StudioError(f"पिछली परियोजना और उसके टैब सहेजे नहीं जा सके — {path}") from error


def load_breakpoints(project):
    path = project.file(f"{SCRATCH_DIRECTORY}/breakpoints.json")
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise StudioError(f"सहेजे गए विराम बिंदु नहीं पढ़े जा सके — {path}") from error
    if not isinstance(saved, dict):
        raise StudioError(f"सहेजे गए विराम बिंदुओं का रूप गलत है — {path}")
    breakpoints = {}
    for name, lines in saved.items():
        if not name.endswith(".bhash") or name.startswith(BUILD_DIRECTORY + "/") or not isinstance(lines, list):
            continue
        try:
            if not project.file(name).is_file():
                continue
        except (OSError, ValueError, RuntimeError, StudioError):
            continue
        valid = {line for line in lines if type(line) is int and 1 <= line <= MAX_SOURCE + 1}
        if valid:
            breakpoints[name] = valid
    return breakpoints


def save_breakpoints(project, breakpoints):
    path = project.file(f"{SCRATCH_DIRECTORY}/breakpoints.json")
    try:
        path.parent.mkdir(exist_ok=True)
        saved = {name: sorted(lines) for name, lines in breakpoints.items() if lines}
        atomic_write(path, json.dumps(saved, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
    except OSError as error:
        raise StudioError(f"विराम बिंदु सहेजे नहीं जा सके — {path}") from error


def load_project_session(project):
    path = project.file(f"{SCRATCH_DIRECTORY}/session.json")
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise StudioError(f"परियोजना की अस्थायी लिखावट नहीं पढ़ी जा सकी — {path}") from error
    if not isinstance(saved, dict):
        raise StudioError("परियोजना की अस्थायी लिखावट का रूप गलत है।")
    tabs, active, files = saved.get("tabs"), saved.get("active"), saved.get("files")
    if (not isinstance(tabs, list) or any(not isinstance(name, str) for name in tabs)
            or (active is not None and not isinstance(active, str)) or not isinstance(files, dict)):
        raise StudioError("परियोजना की अस्थायी लिखावट का रूप गलत है।")
    valid = {}
    for name, state in files.items():
        if not isinstance(state, dict):
            continue
        text, baseline = state.get("text"), state.get("hash")
        if "text" in state and (not isinstance(text, str) or not isinstance(baseline, str)
                                or not re.fullmatch("[0-9a-f]{64}", baseline)):
            continue
        cursor = state.get("cursor")
        if not isinstance(cursor, str) or not re.fullmatch(r"[1-9][0-9]{0,8}\.[0-9]{1,9}", cursor):
            state.pop("cursor", None)
        valid[name] = state
    return tabs, active, valid


def save_project_session(project, tabs, active, files):
    path = project.file(f"{SCRATCH_DIRECTORY}/session.json")
    try:
        path.parent.mkdir(exist_ok=True)
        atomic_write(path, json.dumps({"tabs": tabs, "active": active, "files": files}, ensure_ascii=False))
    except OSError as error:
        raise StudioError(f"परियोजना की अस्थायी लिखावट सहेजी नहीं जा सकी — {path}") from error
