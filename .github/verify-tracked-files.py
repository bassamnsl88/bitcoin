#!/usr/bin/env python3
"""Verify that every Git-tracked file can be opened and fully read."""

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        check=True,
        stdout=subprocess.PIPE,
    )
    paths = [
        Path(os.fsdecode(path))
        for path in result.stdout.split(b"\0")
        if path
    ]
    failures = []

    for path in paths:
        try:
            with path.open("rb") as file:
                while file.read(1024 * 1024):
                    pass
        except OSError as error:
            failures.append(f"{path}: {error}")

    if failures:
        print("Tracked-file read failures:", file=sys.stderr)
        print("\n".join(failures), file=sys.stderr)
        return 1

    print(f"Successfully opened and read {len(paths)} tracked files.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
