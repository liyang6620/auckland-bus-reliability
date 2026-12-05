#!/usr/bin/env python3
"""Fail CI when cloud/runtime SDKs leak into the shared core."""

from __future__ import annotations

import ast
from pathlib import Path

FORBIDDEN = ("boto3", "botocore", "databricks", "dbutils", "pyspark")


def main() -> int:
    violations: list[str] = []
    for path in sorted(Path("src/aklbus/core").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if name.split(".")[0] in FORBIDDEN:
                    violations.append(f"{path}:{node.lineno}: {name}")
    if violations:
        print("\n".join(violations))
        return 1
    dockerignore = Path(".dockerignore").read_text(encoding="utf-8").splitlines()
    if ".env" not in dockerignore or ".env.*" not in dockerignore:
        print(".dockerignore must exclude .env and .env.*")
        return 1
    print("core dependency boundary: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
