"""PostToolUse hook: format and lint-fix a Python file right after Claude edits it.

Claude Code sends the tool call as JSON on stdin; tool_input.file_path is the edited file.
Runs `ruff check --fix` and then `ruff format` on that one file with the Python that started this
script (the project's venv when Claude Code was launched from it). Never blocks: if ruff is
missing or fails, the edit still stands and `ruff check .` in /check catches the rest.
"""

import json
import subprocess
import sys


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    path = (event.get("tool_input") or {}).get("file_path") or ""
    if not path.endswith(".py"):
        return 0
    for args in (["check", "--fix", "--quiet", path], ["format", path]):
        try:
            subprocess.run([sys.executable, "-m", "ruff", *args], capture_output=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
