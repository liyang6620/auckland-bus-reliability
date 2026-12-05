"""Rebuild the M3 board's latin WOFF2 fonts from pinned google/fonts sources."""

from __future__ import annotations

import hashlib
from pathlib import Path

import requests
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

REVISION = "ea38d571f5afd617cab890d5e86377c75ced3e99"
BASE = f"https://raw.githubusercontent.com/google/fonts/{REVISION}/ofl"
ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "site" / "vendor"
SOURCES = {
    "doto-900": ("doto", "Doto[ROND,wght].ttf", {"ROND": 0, "wght": 900}),
    "barlow-400": ("barlow", "Barlow-Regular.ttf", None),
    "barlow-500": ("barlow", "Barlow-Medium.ttf", None),
    "barlow-600": ("barlow", "Barlow-SemiBold.ttf", None),
    "barlow-condensed-500": ("barlowcondensed", "BarlowCondensed-Medium.ttf", None),
    "barlow-condensed-600": ("barlowcondensed", "BarlowCondensed-SemiBold.ttf", None),
    "barlow-condensed-700": ("barlowcondensed", "BarlowCondensed-Bold.ttf", None),
}
LATIN = [(0x0000, 0x00FF), (0x0100, 0x024F), (0x0300, 0x036F),
         (0x2000, 0x206F), (0x20A0, 0x20CF), (0x2100, 0x214F),
         (0x2190, 0x21FF), (0x2200, 0x22FF), (0xFEFF, 0xFEFF)]


def download(url: str) -> bytes:
    reply = requests.get(url, timeout=30)
    reply.raise_for_status()
    return reply.content


def main() -> None:
    scratch = ROOT / "work" / "m3-board-fonts"
    scratch.mkdir(parents=True, exist_ok=True)
    for key, (family, source, axes) in SOURCES.items():
        folder = DEST / family
        folder.mkdir(parents=True, exist_ok=True)
        raw = scratch / source
        raw.write_bytes(download(f"{BASE}/{family}/{source}"))
        font = TTFont(raw)
        if axes:
            font = instantiateVariableFont(font, axes, inplace=True)
        options = subset.Options()
        options.flavor = "woff2"
        options.layout_features = ["*"]
        sub = subset.Subsetter(options=options)
        sub.populate(unicodes={code for start, end in LATIN
                               for code in range(start, end + 1)})
        sub.subset(font)
        font.flavor = "woff2"
        output = folder / f"{key}-latin.woff2"
        font.save(output)
        print(key, len(output.read_bytes()), hashlib.sha256(output.read_bytes()).hexdigest())
    for family in ("doto", "barlow", "barlowcondensed"):
        (DEST / family / "OFL.txt").write_bytes(download(f"{BASE}/{family}/OFL.txt"))


if __name__ == "__main__":
    main()
