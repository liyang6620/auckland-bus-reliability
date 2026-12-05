#!/usr/bin/env python3
"""Assemble the Linux Lambda publisher package from shared core sources."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True,
                        help="D-drive directory containing versioned GTFS lookup JSON")
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    target = (repo / "infra" / ".build" / "publisher-package").resolve()
    if not target.is_relative_to(repo):
        raise RuntimeError("publisher build path is outside the project")
    if not str(args.config.resolve()).upper().startswith("D:\\"):
        raise ValueError("GTFS config must remain on the D drive")
    for name in ("trip_metadata.json", "display_names.json"):
        if not (args.config / name).is_file():
            raise FileNotFoundError(f"missing {name}")
    if target.exists():
        shutil.rmtree(target)
    target.mkdir(parents=True)
    shutil.copy2(repo / "publisher" / "publisher.py", target / "publisher.py")
    shutil.copytree(repo / "src" / "aklbus" / "core", target / "aklbus" / "core",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    adapters = target / "aklbus" / "adapters"
    adapters.mkdir(parents=True)
    (target / "aklbus" / "__init__.py").write_text("", encoding="utf-8")
    (adapters / "__init__.py").write_text("", encoding="utf-8")
    shutil.copy2(repo / "src" / "aklbus" / "adapters" / "hourly_events.py",
                 adapters / "hourly_events.py")
    config = target / "config"
    config.mkdir()
    for name in ("trip_metadata.json", "display_names.json"):
        shutil.copy2(args.config / name, config / name)
    subprocess.run([
        sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
        "--quiet", "--target", str(target), "--platform", "manylinux2014_x86_64",
        "--python-version", "3.12", "--implementation", "cp", "--only-binary=:all:",
        "--no-deps", "protobuf==5.29.5", "gtfs-realtime-bindings==1.0.0",
    ], check=True)
    total = sum(path.stat().st_size for path in target.rglob("*") if path.is_file())
    print(f"publisher_package_files={sum(path.is_file() for path in target.rglob('*'))}")
    print(f"publisher_package_uncompressed_bytes={total}")


if __name__ == "__main__":
    main()
