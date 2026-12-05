#!/usr/bin/env python3
"""Reject identifiers and common credential forms from repository content."""

from __future__ import annotations

import json
import re
from pathlib import Path

SKIP_PARTS = {
    ".coverage",
    ".databricks",
    ".git",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    ".build",
    "tmp",
    "work",
    "outputs",
    "__pycache__",
}
TEXT_SUFFIXES = {
    "",
    ".html",
    ".js",
    ".css",
    ".hcl",
    ".json",
    ".md",
    ".ps1",
    ".py",
    ".toml",
    ".txt",
    ".tf",
    ".yaml",
    ".yml",
}
PATTERNS = {
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "aws_account_id": re.compile(r"(?<![A-Za-z0-9])\d{12}(?![A-Za-z0-9])"),
    "aws_arn": re.compile(r"arn:aws(?:-[a-z]+)?:"),
    "aws_access_key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    "databricks_pat": re.compile(r"\bdapi[a-fA-F0-9]{20,}\b"),
}


def candidates() -> list[Path]:
    output: list[Path] = []
    for path in Path(".").rglob("*"):
        if not path.is_file() or path.parts[0] == "data" or any(
            part in SKIP_PARTS for part in path.parts
        ):
            continue
        if path.name.startswith(".env") and path.name != ".env.example":
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            output.append(path)
    return output


def main() -> int:
    findings: list[str] = []
    for path in candidates():
        text = path.read_text(encoding="utf-8", errors="ignore")
        for label, pattern in PATTERNS.items():
            if label == "aws_account_id" and path.suffix.lower() == ".json":
                try:
                    values = list(json_strings(json.loads(text)))
                except json.JSONDecodeError:
                    values = [text]
                matched = any(pattern.search(value) for value in values)
            else:
                matched = bool(pattern.search(text))
            if matched:
                findings.append(f"{path}: contains {label}")
    if findings:
        print("\n".join(findings))
        return 1
    print("sensitive literal scan: PASS")
    return 0


def json_strings(value):  # noqa: ANN201
    """Ignore numeric measurements when checking JSON for 12-digit IDs."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from json_strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from json_strings(child)


if __name__ == "__main__":
    raise SystemExit(main())
