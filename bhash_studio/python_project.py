"""Run Bhash compiler Python project commands from the desktop IDE."""

from pathlib import Path
from tempfile import TemporaryDirectory

from .android import run_tool


def run_python_project(tools, root, operation, target, cancel, interpreter=""):
    tools.validate()
    root = Path(root).resolve()
    command = [str(Path(tools.java).resolve()), "-Dfile.encoding=UTF-8",
               "-Dstdout.encoding=UTF-8", "-Dstderr.encoding=UTF-8",
               "-jar", str(Path(tools.compiler).resolve())]
    if operation == "run":
        command += ["run", ".", "--target", target]
    else:
        command += ["python", operation, ".", "--target", target]
        if interpreter:
            command += ["--python", interpreter]
    with TemporaryDirectory(prefix="yantra-python-") as temp:
        return run_tool(command, root, tools.environment(), Path(temp) / "output.log",
                        cancel, raw_errors=True)
