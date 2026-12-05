#!/usr/bin/env python3
"""Enforce the case-sensitive Project-B tagging and Budget filter contract."""

from __future__ import annotations

from pathlib import Path


def require(path: Path, snippets: tuple[str, ...]) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [f"{path}: missing {snippet}" for snippet in snippets if snippet not in text]


def main() -> int:
    errors = [
        *require(
            Path("infra/locals.tf"),
            ('Project   = local.project', 'ManagedBy = "terraform"'),
        ),
        *require(
            Path("infra/bootstrap/main.tf"),
            ('Project   = "akl-bus-reliability"', 'ManagedBy = "terraform"'),
        ),
        *require(
            Path("infra/guardrail.tf"),
            ('format("user:Project$%s", local.project)',),
        ),
    ]
    forbidden = ("user:project$", "managed-by", "project    = local.project")
    for path in Path("infra").rglob("*.tf"):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            if token in text:
                errors.append(f"{path}: forbidden legacy tag token {token}")
    if errors:
        print("\n".join(errors))
        return 1
    print("terraform tag contract: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
