"""Start Yantra using the paths selected by Windows setup."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import site
import sys


def main():
    directory = Path(__file__).resolve().parent
    site.addsitedir(str(directory))
    config = json.loads((directory / "installed-tools.json").read_text(encoding="utf-8"))
    if config["clangBin"]:
        os.environ["PATH"] = config["clangBin"] + os.pathsep + os.environ.get("PATH", "")

    from bhash_studio.android import Toolchain
    from bhash_studio.app import Studio
    from bhash_studio.errors import StudioError
    from bhash_studio.project import Project
    from bhash_studio.settings import load_settings, save_settings, settings_path
    import tkinter as tk

    defaults = Toolchain(**{key: config[key] for key in ("compiler", "java", "sdk", "debugger")})
    path = settings_path()
    checking = sys.argv[1:] == ["--check"]
    if path.is_file() and not checking:
        # Keep working user overrides and fill paths that were never configured.
        try:
            saved, device = load_settings(path, defaults)
            previous_settings = saved
            previous_compiler = Path(saved.compiler)
            bundled = Path(defaults.compiler)
            previous_bundles = {
                "bhash-compiler-0.30.1.jar": "e9796f6694a32b3b2ebbacd52e991c315d415b02279ad76809601ec207ed0b43",
                "bhash-compiler-0.25.0.jar": "9e353b85365c50367ec008486d8ef83eeeb550a1dd9dbcc9d889f79dab904162",
                "bhash-compiler-0.25.2.jar": "e95e721cc4b30b28f6566374d98fa7f75c7818906b11c8437140f986825bce36",
                "bhash-compiler-0.30.0.jar": "89a1e00a29a5a1345b526fa50352e8807a36e743ef96d2bf2bc86c30e59a9866",
                "bhash-compiler-0.28.0.jar": "8fbcef3abb5a56f0a13d41c0d66cdcae00dfc2656f481f578d97d82cd0863fd0",
            }
            expected = previous_bundles.get(previous_compiler.name)
            if (expected and previous_compiler.parent == bundled.parent
                    and previous_compiler.is_file()):
                with previous_compiler.open("rb") as stream:
                    actual = hashlib.file_digest(stream, "sha256").hexdigest()
                if actual == expected:
                    saved = replace(saved, compiler=defaults.compiler)
            tools = Toolchain(**{
                name: value if value and Path(value).exists() else getattr(defaults, name)
                for name, value in vars(saved).items()
            })
            if tools != previous_settings:
                save_settings(path, tools, device)
        except (OSError, ValueError, StudioError):
            pass
    if checking:
        defaults.validate()
        from send2trash.win.modern import send2trash
        assert callable(send2trash)
        root = tk.Tk()
        try:
            studio = Studio(root, tools=defaults)
            root.update_idletasks()
            assert studio.root is root
        finally:
            root.destroy()
        print("Yantra, Tk, Bhash compiler, Java and Windows trash imports are ready.")
        return
    root = tk.Tk()
    studio = Studio(root, tools=defaults)
    if len(sys.argv) == 3 and sys.argv[1] == "--project":
        studio.guard(lambda: studio.load(Project.open(sys.argv[2])))
    else:
        studio.restore_session()
    root.mainloop()


if __name__ == "__main__":
    main()
