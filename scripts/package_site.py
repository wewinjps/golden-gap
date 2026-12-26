#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Golden Gap — zip everything in site/ into Golden_Gap_site.zip.

The zip has index.html at its root (drop the zip's contents straight into a web root
or a GitHub Pages repository). Run it after every build:

    python3 scripts/build_site.py [--final --author "Name"]
    python3 scripts/package_site.py
"""
from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
OUT = ROOT / "Golden_Gap_site.zip"


def main() -> None:
    files = sorted(p for p in SITE.rglob("*") if p.is_file())
    with zipfile.ZipFile(OUT, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, p.relative_to(SITE).as_posix())
    # verify every file round-trips byte-for-byte
    with zipfile.ZipFile(OUT) as z:
        names = z.namelist()
        for p in files:
            rel = p.relative_to(SITE).as_posix()
            assert hashlib.sha256(z.read(rel)).hexdigest() == hashlib.sha256(p.read_bytes()).hexdigest(), rel
    print(f"{OUT.name}: {len(files)} files, {OUT.stat().st_size:,} bytes")
    for n in names:
        print("  ", n)


if __name__ == "__main__":
    main()
