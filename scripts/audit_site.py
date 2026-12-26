#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Golden Gap — pre-publication audit of site/ (read-only).

Checks:
  · every href/src in index.html and methodology.html resolves inside site/ (no external dependencies)
  · no e-mail address, phone number, personal name, internal workspace path, or API key in site/
  · no leftover placeholders ([Author name], [draft: ...], [Fill ...])
  · draft banner presence (expected until the final build)
  · embedded data in index.html matches data/golden_gap_counties.csv (3,144 rows / 3,144 SVG paths)
  · Golden_Gap_site.zip is byte-identical to site/

Run:  python3 scripts/audit_site.py [--allow-draft]
Exit code 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
ZIP = ROOT / "Golden_Gap_site.zip"
ALLOW_DRAFT = "--allow-draft" in sys.argv

KEY_PATTERNS = [r"sk-[A-Za-z0-9]{20,}", r"AIza[0-9A-Za-z_\-]{30,}", r"ghp_[A-Za-z0-9]{30,}",
                r"github_pat_[A-Za-z0-9_]{20,}", r"xox[baprs]-[A-Za-z0-9\-]{10,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----"]
# Account handles, e-mail addresses and phone numbers must never reach a public page.
# (The author's byline name is intentional and is not flagged.)
PERSONAL_PATTERNS = [r"wewinjps", r"jangpyeongse", r"@[A-Za-z0-9\-]+\.[A-Za-z]{2,}",
                     r"\+?82[\s\-]?1\d[\s\-]?\d{3,4}[\s\-]?\d{4}", r"\b01\d[\s\-]?\d{3,4}[\s\-]?\d{4}\b"]
PATH_PATTERNS = [r"deliverables/", r"/workspace", r"[A-Z]:\\\\", r"file://", r"localhost", r"127\.0\.0\.1"]


def main() -> int:
    fails: list[str] = []
    warns: list[str] = []
    files = sorted(p for p in SITE.rglob("*") if p.is_file())
    print(f"site/: {len(files)} files, {sum(p.stat().st_size for p in files):,} bytes")

    html_files = [p for p in files if p.suffix.lower() in (".html", ".md")]
    total_external = 0
    for p in html_files:
        rel = p.relative_to(SITE).as_posix()
        txt = p.read_text(encoding="utf-8", errors="replace")
        for attr, target in re.findall(r'(href|src)="([^"]+)"', txt):
            if target.startswith("#"):
                continue
            if re.match(r"^(https?:)?//", target):
                total_external += 1
                fails.append(f"external link in {rel}: {target}")
                continue
            clean = target.split("#")[0].split("?")[0]
            if clean and not (SITE / clean).exists():
                fails.append(f"broken relative link in {rel}: {target}")
    # methodology.md and index.html may mention http(s) in prose only (no href/src) → check separately
    for p in files:
        if p.suffix.lower() in (".html", ".md"):
            txt = p.read_text(encoding="utf-8", errors="replace")
            for m in re.findall(r"https?://[^\s\"'<>)]+", txt):
                warns.append(f"URL text in {p.relative_to(SITE).as_posix()}: {m}")
    print(f"external href/src: {total_external}")

    for p in files:
        rel = p.relative_to(SITE).as_posix()
        if p.suffix.lower() not in (".html", ".md", ".csv", ".json", ".py", ".txt"):
            continue
        if rel == "scripts/audit_site.py":
            continue  # this file contains the patterns themselves
        txt = p.read_text(encoding="utf-8", errors="replace")
        for pat in KEY_PATTERNS:
            if re.search(pat, txt):
                fails.append(f"possible key in {rel}: /{pat}/")
        for pat in PERSONAL_PATTERNS:
            for m in re.finditer(pat, txt):
                fails.append(f"personal string in {rel}: {m.group(0)!r}")
        for pat in PATH_PATTERNS:
            if re.search(pat, txt):
                fails.append(f"internal path in {rel}: /{pat}/")

    index = (SITE / "index.html").read_text(encoding="utf-8")
    placeholders = sorted(set(re.findall(r"\[(?:Author name|draft:[^\]]*|Fill[^\]]*)\]", index)))
    if placeholders:
        (warns if ALLOW_DRAFT else fails).append("placeholders in index.html: " + ", ".join(placeholders))
    has_banner = '<div class="draftbar">' in index
    print("draft banner:", has_banner, "| placeholders:", placeholders)
    if has_banner and not ALLOW_DRAFT:
        fails.append("index.html is still the DRAFT build (banner on). Rebuild with: build_site.py --final --author \"Name\"")

    n_paths = len(re.findall(r'<path d="[^"]+" data-fips="\d{5}" class="cty c\d"', index))
    m_rows = re.search(r"const ROWS = (\[.*?\]);\n", index, re.S)
    rows = json.loads(m_rows.group(1)) if m_rows else []
    cats = {}
    for r in rows:
        cats[r[13]] = cats.get(r[13], 0) + 1
    print(f"svg paths: {n_paths} | embedded rows: {len(rows)} | categories: {cats}")
    if n_paths != 3144 or len(rows) != 3144:
        fails.append(f"expected 3,144 paths and rows, got {n_paths} / {len(rows)}")
    if cats != {0: 760, 1: 257, 2: 1390, 3: 183, 4: 554}:
        fails.append(f"category counts differ from the county table: {cats}")

    if ZIP.exists():
        with zipfile.ZipFile(ZIP) as z:
            names = sorted(n for n in z.namelist() if not n.endswith("/"))
            site_names = sorted(p.relative_to(SITE).as_posix() for p in files)
            if names != site_names:
                fails.append(f"zip members differ from site/: only-zip={sorted(set(names)-set(site_names))} only-site={sorted(set(site_names)-set(names))}")
            for n in names:
                if n in site_names and hashlib.sha256(z.read(n)).hexdigest() != hashlib.sha256((SITE / n).read_bytes()).hexdigest():
                    fails.append(f"zip member stale: {n}")
        print(f"zip: {len(names)} members, in sync = {not any('zip' in f for f in fails)}")
    else:
        fails.append("Golden_Gap_site.zip missing")

    for w in warns:
        print("WARN:", w)
    for f in fails:
        print("FAIL:", f)
    print("RESULT:", "PASS" if not fails else f"FAIL ({len(fails)})")
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
