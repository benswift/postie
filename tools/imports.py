#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# ///
"""Name the imports that a module doesn't use, because the compiler says nothing of them.

It passes over types. A module can need one in scope without writing its name, to read or
change the fields of a record.
"""

import re
import sys
from pathlib import Path

SOURCES = Path(__file__).parent.parent / "src"
IMPORT = re.compile(r"import +(?P<module>[^\s(]+)(?: +as +(?P<alias>\S+))?(?: *\((?P<names>.*)\))?")
LITERALS_AND_COMMENTS = re.compile(
    r"""'(?:\\u\{\w+\}|\\.|[^'\\])'|\"{3}.*?\"{3}|"(?:\\.|[^"\\])*"|--[^\n]*""", re.DOTALL
)


def unused(source: str) -> list[str]:
    lines = LITERALS_AND_COMMENTS.sub("", source).splitlines()
    code = "\n".join(line for line in lines if not line.startswith("import "))
    words = set(re.findall(r"[\w!?'-]+/?", code))
    found = []
    for line in lines:
        if not (made := IMPORT.match(line)):
            continue
        if made["names"]:
            names = [name.strip() for name in made["names"].split(",")]
            found += [name for name in names if name[0].islower() and name not in words]
        elif made["alias"] and f"{made['alias']}/" not in words:
            found.append(made["module"])
    return found


def main() -> int:
    complaints = [
        f"{path.relative_to(SOURCES.parent)}: nothing uses {name}"
        for path in sorted(SOURCES.rglob("*.cinch"))
        for name in unused(path.read_text())
    ]
    print(*complaints, sep="\n", end="\n" if complaints else "")
    return 1 if complaints else 0


if __name__ == "__main__":
    sys.exit(main())
