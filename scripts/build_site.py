#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Golden Gap — build the self-contained story page (site/index.html).

The page embeds:
  · the county table (data/golden_gap_map.json → JS rows)
  · an SVG choropleth generated from the Census 2025 cartographic boundary file
  · the article (article/the-golden-gap-DRAFT.md → HTML)
  · static chart images copied to site/assets/

Run:  python3 scripts/build_site.py [--final]
      (default = draft banner ON; --final removes the draft banner)
"""
from __future__ import annotations

import html
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import numpy as np
import shapefile

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"
SITE = ROOT / "site"
CHARTS = ROOT / "charts"
ARTICLE = ROOT / "article" / "the-golden-gap-DRAFT.md"
FINAL = "--final" in sys.argv


def _arg(flag: str) -> str | None:
    if flag in sys.argv:
        i = sys.argv.index(flag)
        if i + 1 < len(sys.argv):
            return sys.argv[i + 1]
    return None


AUTHOR = _arg("--author")

VB_W, VB_H = 1000, 700
BOX = {
    "conus": (6, 6, 988, 548),
    "ak": (10, 566, 150, 122),
    "hi": (172, 594, 112, 96),
}


def albers(lon, lat, lat1, lat2, lat0, lon0):
    lon = np.radians(lon)
    lat = np.radians(lat)
    import math
    p1, p2, p0, l0 = map(math.radians, (lat1, lat2, lat0, lon0))
    n = (math.sin(p1) + math.sin(p2)) / 2
    C = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    rho = np.sqrt(np.maximum(C - 2 * n * np.sin(lat), 0)) / n
    rho0 = math.sqrt(C - 2 * n * math.sin(p0)) / n
    theta = n * (lon - l0)
    return rho * np.sin(theta), rho0 - rho * np.cos(theta)


def raw_proj(ring, region):
    a = np.asarray(ring, dtype=float)
    if region == "conus":
        return albers(a[:, 0], a[:, 1], 29.5, 45.5, 37.5, -96.0)
    if region == "ak":
        return albers(a[:, 0], a[:, 1], 55.0, 65.0, 60.0, -154.0)
    return albers(a[:, 0], a[:, 1], 8.0, 18.0, 13.0, -157.0)


def build_svg_paths():
    tmp = RAW / ".shp2025"
    tmp.mkdir(exist_ok=True)
    with zipfile.ZipFile(RAW / "cb_2025_us_county_20m.zip") as z:
        z.extractall(tmp)
    r = shapefile.Reader(str(tmp / "cb_2025_us_county_20m.shp"))

    by_region = {"conus": [], "ak": [], "hi": []}
    for sr in r.iterShapeRecords():
        fips = sr.record["GEOID"]
        st = fips[:2]
        region = "ak" if st == "02" else "hi" if st == "15" else ("conus" if st not in ("60", "66", "69", "72", "78") else None)
        if region is None:
            continue
        ring_pts = [sr.shape.points[a:b] for a, b in zip(list(sr.shape.parts) + [0], list(sr.shape.parts)[1:] + [len(sr.shape.points)]) if b > a]
        # simpler ring slicing
        parts = list(sr.shape.parts) + [len(sr.shape.points)]
        rings = [sr.shape.points[parts[i]:parts[i + 1]] for i in range(len(parts) - 1)]
        by_region[region].append((fips, rings))

    transforms = {}
    for region, items in by_region.items():
        xs, ys = [], []
        for _, rings in items:
            for ring in rings:
                x, y = raw_proj(ring, region)
                xs.append(x); ys.append(y)
        xs = np.concatenate(xs); ys = np.concatenate(ys)
        minx, maxx, miny, maxy = xs.min(), xs.max(), ys.min(), ys.max()
        bx, by, bw, bh = BOX[region]
        scale = min(bw / (maxx - minx), bh / (maxy - miny))
        cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
        transforms[region] = (scale, cx, cy, bx + bw / 2, by + bh / 2)

    paths = {}
    for region, items in by_region.items():
        scale, cx, cy, ox, oy = transforms[region]
        for fips, rings in items:
            d = []
            for ring in rings:
                x, y = raw_proj(ring, region)
                sx = np.round(ox + (x - cx) * scale, 1)
                sy = np.round(oy - (y - cy) * scale, 1)
                if len(sx) < 3:
                    continue
                d.append("M" + "L".join(f"{a},{b}" for a, b in zip(sx, sy)) + "Z")
            if d:
                paths[fips] = "".join(d)
    return paths


def md_to_html(md: str) -> str:
    """Small Markdown subset → HTML for the article draft."""
    # drop HTML comments
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    # drop the entrant-notes block at the bottom
    md = md.split("**Draft notes for the entrant")[0]
    lines = md.splitlines()
    out = []
    in_list = False
    in_ul = False

    def inline(t: str) -> str:
        t = html.escape(t)
        t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
        t = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", t)
        t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
        t = re.sub(r"\[(.+?)\]\((.+?)\)", r'<a href="\2">\1</a>', t)
        return t

    for raw in lines:
        line = raw.rstrip()
        if line.startswith("# "):
            out.append(f"<h1>{inline(line[2:])}</h1>")
        elif line.startswith("### "):
            out.append(f"<p class=\"dek\">{inline(line[4:])}</p>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:])}</h2>")
        elif line.strip() == "---":
            out.append("<hr>")
        elif line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{inline(line[2:])}</li>")
        elif line.strip() == "":
            if in_list:
                out.append("</ul>"); in_list = False
            continue
        else:
            if in_list:
                out.append("</ul>"); in_list = False
            if line.startswith("By "):
                out.append(f"<p class=\"byline\">{inline(line)}</p>")
            elif line.startswith("*AI disclosure"):
                out.append(f"<p class=\"disclosure\">{inline(line.strip('*'))}</p>")
            else:
                out.append(f"<p>{inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _md_inline(t: str) -> str:
    t = html.escape(t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def md_to_page(md: str, title: str) -> str:
    """Render the methodology note (headings, pipe tables, lists, code fence) as a standalone HTML page."""
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    in_list = False
    while i < len(lines):
        line = lines[i].rstrip()
        if line.startswith("```"):
            j = i + 1
            buf = []
            while j < len(lines) and not lines[j].startswith("```"):
                buf.append(html.escape(lines[j]))
                j += 1
            out.append("<pre><code>" + "\n".join(buf) + "</code></pre>")
            i = j + 1
            continue
        if line.startswith("|"):
            j = i
            rows = []
            while j < len(lines) and lines[j].strip().startswith("|"):
                cells = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                j += 1
            out.append("<table>")
            if rows:
                out.append("<thead><tr>" + "".join(f"<th>{_md_inline(c)}</th>" for c in rows[0]) + "</tr></thead>")
                out.append("<tbody>")
                for r in rows[1:]:
                    out.append("<tr>" + "".join(f"<td>{_md_inline(c)}</td>" for c in r) + "</tr>")
                out.append("</tbody>")
            out.append("</table>")
            i = j
            continue
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>"); in_list = True
            out.append(f"<li>{_md_inline(line[2:])}</li>")
            i += 1
            continue
        if in_list:
            out.append("</ul>"); in_list = False
        if line.startswith("# "):
            out.append(f"<h1>{_md_inline(line[2:])}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{_md_inline(line[3:])}</h2>")
        elif line.startswith("### "):
            out.append(f"<h3>{_md_inline(line[4:])}</h3>")
        elif line.strip() == "":
            pass
        else:
            out.append(f"<p>{_md_inline(line.strip())}</p>")
        i += 1
    if in_list:
        out.append("</ul>")
    body = "\n".join(out)
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        f"<title>{html.escape(title)}</title>\n<style>"
        "body{margin:0;background:#fbfaf7;color:#1c1c1c;font-family:Georgia,'Times New Roman',serif;line-height:1.62}"
        "main{max-width:820px;margin:0 auto;padding:34px 24px 60px}"
        "h1{font-size:34px;line-height:1.12;margin:.2em 0 .3em}h2{font-size:24px;margin:1.6em 0 .4em}"
        "p,li{font-size:16.5px}table{border-collapse:collapse;width:100%;margin:14px 0;font:14px/1.45 system-ui,sans-serif}"
        "th,td{border:1px solid #ddd6c5;padding:6px 8px;text-align:left;vertical-align:top}th{background:#f1eee5}"
        "code{font:0.85em ui-monospace,monospace;background:#f1eee5;padding:1px 4px;border-radius:3px}"
        "pre{background:#f1eee5;padding:12px 14px;border-radius:6px;overflow:auto}pre code{background:none;padding:0}"
        "a{color:#9a5b00}a.back{font:13px system-ui,sans-serif}"
        "</style>\n</head>\n<body>\n<main>\n<p class=\"back\"><a href=\"index.html\">← The Golden Gap</a></p>\n"
        + body
        + "\n</main>\n</body>\n</html>\n"
    )


def main() -> None:
    SITE.mkdir(exist_ok=True)
    (SITE / "assets").mkdir(exist_ok=True)
    for p in CHARTS.glob("*.png"):
        shutil.copy2(p, SITE / "assets" / p.name)

    # Supporting files published with the story (traceability: data, methodology, scripts)
    (SITE / "data" / "raw").mkdir(parents=True, exist_ok=True)
    (SITE / "scripts").mkdir(exist_ok=True)
    for name in ("golden_gap_counties.csv", "golden_gap_summary.json", "golden_gap_categories.csv",
                 "golden_gap_headlines.csv", "golden_gap_top_counties.csv"):
        shutil.copy2(DATA / name, SITE / "data" / name)
    shutil.copy2(DATA / "raw" / "SOURCES.md", SITE / "data" / "raw" / "SOURCES.md")
    for name in ("build_data.py", "make_charts.py", "build_site.py", "package_site.py", "audit_site.py"):
        shutil.copy2(ROOT / "scripts" / name, SITE / "scripts" / name)
    method_md = (ROOT / "article" / "methodology.md").read_text(encoding="utf-8")
    (SITE / "methodology.md").write_text(method_md, encoding="utf-8")
    (SITE / "methodology.html").write_text(md_to_page(method_md, "The Golden Gap — methodology note"), encoding="utf-8")

    rows = json.loads((DATA / "golden_gap_map.json").read_text(encoding="utf-8"))
    summary = json.loads((DATA / "golden_gap_summary.json").read_text(encoding="utf-8"))
    n = summary["national"]
    paths = build_svg_paths()
    cat_of = {r[0]: int(r[13]) for r in rows}

    svg_parts = []
    for fips, d in paths.items():
        c = cat_of.get(fips, 0)
        svg_parts.append(f'<path d="{d}" data-fips="{fips}" class="cty c{c}"><title>{fips}</title></path>')
    svg = f'<svg id="map" viewBox="0 0 {VB_W} {VB_H}" role="img" aria-label="County map of the United States colored by aging and primary care shortage category">' + "".join(svg_parts) + "</svg>"

    article_md = ARTICLE.read_text(encoding="utf-8")
    article_html = md_to_html(article_md)
    m_dek = re.search(r"^###\s+(.+)$", article_md, re.M)
    dek_html = html.escape(m_dek.group(1).strip()) if m_dek else ""
    row_js = json.dumps(rows, separators=(",", ":"))
    summary_js = json.dumps({
        "nat": n,
        "cats": {k: v for k, v in summary["categories"].items()},
    }, separators=(",", ":"))

    fmt = lambda v: f"{v:,}"  # noqa: E731
    banner = "" if FINAL else '<div class="draftbar"><strong>DRAFT</strong> — data and layout preview. Not for publication until the entrant rewrites the text and records AI use (NORC Fact Forward Awards rule §7).</div>'

    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Golden Gap — aging counties and the primary care shortage</title>
<meta name="description" content="A county-by-county analysis of where America is aging and federally designated primary care shortage areas overlap.">
<style>
:root {{
  --ink:#1c1c1c; --muted:#5c5c5c; --paper:#fbfaf7; --line:#e4e0d6; --gold:#9a5b00; --amber:#e0a02f; --sand:#efe3bd; --blue:#9ecae1; --grey:#d9dde0;
}}
* {{ box-sizing:border-box; }}
html {{ scroll-behavior:smooth; }}
body {{ margin:0; background:var(--paper); color:var(--ink); font-family: Georgia, 'Times New Roman', serif; line-height:1.62; }}
header, main, footer {{ max-width: 1080px; margin: 0 auto; padding: 0 28px; }}
.draftbar {{ background:#fff3cd; border-bottom:1px solid #e0c068; color:#5b4300; font: 13px/1.5 system-ui, sans-serif; padding:10px 18px; text-align:center; }}
.masthead {{ padding: 34px 0 8px; }}
.kicker {{ font: 700 12px/1.2 system-ui, sans-serif; letter-spacing:.14em; text-transform:uppercase; color:var(--gold); }}
h1 {{ font-size: clamp(38px, 6vw, 62px); line-height:1.04; margin:.18em 0 .18em; letter-spacing:-.01em; }}
.dek {{ font-size: clamp(19px, 2.3vw, 24px); color:#333; margin: 0 0 14px; }}
.byline {{ font: 14px/1.4 system-ui, sans-serif; color:var(--muted); margin: 10px 0 0; }}
.stats {{ display:grid; grid-template-columns: repeat(4, 1fr); gap:14px; margin: 26px 0 8px; }}
.stat {{ border-top: 3px solid var(--gold); padding: 10px 2px 4px; }}
.stat b {{ display:block; font-size: 34px; line-height:1.05; letter-spacing:-.01em; }}
.stat span {{ font: 13px/1.35 system-ui, sans-serif; color:var(--muted); }}
.mapwrap {{ position:relative; margin: 20px 0 6px; }}
svg#map {{ width:100%; height:auto; display:block; background:#f3f6f8; border:1px solid var(--line); border-radius:6px; }}
.cty {{ stroke:#f3f6f8; stroke-width:.35; cursor:pointer; transition: opacity .15s; }}
.c0 {{ fill:#d9dde0; }} .c1 {{ fill:#9ecae1; }} .c2 {{ fill:#efe3bd; }} .c3 {{ fill:#e0a02f; }} .c4 {{ fill:#9a5b00; }}
.cty:hover {{ stroke:#111; stroke-width:1.1; }}
.cty.sel {{ stroke:#111; stroke-width:1.6; }}
svg[data-filter="4"] .cty:not(.c4), svg[data-filter="3"] .cty:not(.c3), svg[data-filter="2"] .cty:not(.c2), svg[data-filter="1"] .cty:not(.c1), svg[data-filter="0"] .cty:not(.c0) {{ opacity:.12; }}
.tools {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin: 12px 0 6px; font-family: system-ui, sans-serif; }}
.tools button {{ border:1px solid #cfc8b8; background:#fff; padding:7px 11px; border-radius:999px; font-size:13px; cursor:pointer; color:#333; }}
.tools button[aria-pressed="true"] {{ background:#1c1c1c; color:#fff; border-color:#1c1c1c; }}
.tools .swatch {{ display:inline-block; width:10px; height:10px; border-radius:2px; margin-right:6px; vertical-align:1px; }}
.search {{ margin-left:auto; font-size:13px; }}
.search input {{ font: 13px system-ui, sans-serif; padding:7px 10px; border:1px solid #cfc8b8; border-radius:8px; width: 220px; background:#fff; }}
#suggest {{ position:absolute; background:#fff; border:1px solid #cfc8b8; border-radius:8px; box-shadow:0 6px 20px rgba(0,0,0,.08); z-index:10; font:13px/1.4 system-ui, sans-serif; display:none; max-height:260px; overflow:auto; width: 300px; }}
#suggest div {{ padding:7px 10px; cursor:pointer; }}
#suggest div:hover {{ background:#f2efe6; }}
.tip {{ position:fixed; pointer-events:none; background:#141414; color:#fff; padding:8px 10px; border-radius:6px; font:12.5px/1.45 system-ui, sans-serif; z-index:20; display:none; max-width: 300px; box-shadow: 0 4px 14px rgba(0,0,0,.25); }}
.panel {{ display:grid; grid-template-columns: 1.15fr .85fr; gap:18px; margin: 14px 0 26px; }}
.detail {{ border:1px solid var(--line); border-radius:8px; background:#fff; padding: 16px 18px; font-family: system-ui, sans-serif; }}
.detail h3 {{ margin:0 0 2px; font-size:20px; }}
.detail .tag {{ display:inline-block; font-size:12px; padding:2px 8px; border-radius:999px; color:#fff; margin-bottom:8px; }}
.detail table {{ width:100%; border-collapse:collapse; font-size:13.5px; }}
.detail td {{ padding:5px 0; border-bottom:1px solid #f0ece1; }}
.detail td:last-child {{ text-align:right; font-weight:600; }}
.rank {{ border:1px solid var(--line); border-radius:8px; background:#fff; padding: 14px 16px; font-family: system-ui, sans-serif; }}
.rank h3 {{ margin:0 0 6px; font-size:15px; }}
.rank ol {{ margin:0; padding-left: 20px; font-size: 13px; }}
.rank li {{ padding: 3px 0; cursor:pointer; }}
.rank li:hover {{ color: var(--gold); }}
.legend {{ font: 12.5px/1.5 system-ui, sans-serif; color:var(--muted); margin: 6px 0 0; }}
.legend span {{ display:inline-flex; align-items:center; margin-right:14px; white-space:nowrap; }}
figure {{ margin: 30px 0; }}
figure img {{ width:100%; height:auto; border:1px solid var(--line); border-radius:4px; display:block; }}
figcaption {{ font: 13px/1.45 system-ui, sans-serif; color:var(--muted); margin-top:6px; }}
article {{ max-width: 720px; margin: 0 auto; }}
article p {{ font-size: 19px; margin: 0 0 1.05em; }}
article h2 {{ font-size: 28px; margin: 1.5em 0 .5em; line-height:1.15; }}
article hr {{ border:0; border-top:1px solid var(--line); margin: 28px auto; max-width: 720px; }}
article code {{ font: 0.85em ui-monospace, monospace; background:#f1eee5; padding:1px 4px; border-radius:3px; }}
.disclosure {{ font: 14px/1.5 system-ui, sans-serif; color:#444; background:#f3f0e7; border-left:3px solid var(--gold); padding:10px 14px; }}
footer {{ padding: 34px 0 60px; font: 13px/1.5 system-ui, sans-serif; color:var(--muted); }}
footer a {{ color: var(--gold); }}
@media (max-width: 820px) {{
  .stats {{ grid-template-columns: repeat(2, 1fr); }}
  .panel {{ grid-template-columns: 1fr; }}
  .search {{ margin-left:0; }}
}}
</style>
</head>
<body>
{banner}
<header class="masthead">
  <div class="kicker">Data journalism · United States</div>
  <h1>The Golden Gap</h1>
  <p class="dek">{dek_html}</p>
  <p class="byline">By [Author name] · December 2026 · <a href="#method">Methodology</a></p>
  <div class="stats">
    <div class="stat"><b>{n['share65_pct']}%</b><span>of Americans are 65+ (64.6 million), up from {n['share65_2020_pct']}% in 2020</span></div>
    <div class="stat"><b>994</b><span>counties have an active federal geographic primary care shortage area — home to 25.1% of Americans 65+</span></div>
    <div class="stat"><b>554</b><span>Golden Gap counties: 65+ share ≥ 20% and a shortage area covering ≥ 90% of the county</span></div>
    <div class="stat"><b>31.9</b><span>primary care physicians per 100,000 residents in Golden Gap counties, vs 49.7 elsewhere (median)</span></div>
  </div>
</header>

<main>
  <section class="mapwrap" aria-label="Interactive county map">
    {svg}
    <div class="legend">
      <span><i class="swatch" style="background:var(--gold)"></i>Golden Gap (65+ ≥ 20% + HPSA ≥ 90% of county) — 554</span>
      <span><i class="swatch" style="background:var(--amber)"></i>Aged + partial HPSA — 183</span>
      <span><i class="swatch" style="background:var(--sand);border:1px solid #d8c88f"></i>Aged only — 1,390</span>
      <span><i class="swatch" style="background:var(--blue)"></i>Geographic HPSA only — 257</span>
      <span><i class="swatch" style="background:var(--grey)"></i>Neither — 760</span>
    </div>
    <div class="tools" role="group" aria-label="Filter by category">
      <button data-f="all" aria-pressed="true">All counties</button>
      <button data-f="4" aria-pressed="false"><i class="swatch" style="background:var(--gold)"></i>Golden Gap</button>
      <button data-f="3" aria-pressed="false"><i class="swatch" style="background:var(--amber)"></i>Aged + partial HPSA</button>
      <button data-f="2" aria-pressed="false"><i class="swatch" style="background:var(--sand)"></i>Aged only</button>
      <button data-f="1" aria-pressed="false"><i class="swatch" style="background:var(--blue)"></i>HPSA only</button>
      <button data-f="0" aria-pressed="false"><i class="swatch" style="background:var(--grey)"></i>Neither</button>
      <label class="search">Find a county <input id="q" type="search" placeholder="e.g. Mohave, Arizona" autocomplete="off">
        <div id="suggest" role="listbox"></div>
      </label>
    </div>
    <div class="panel">
      <div class="detail" id="detail" aria-live="polite">
        <h3>Click a county</h3>
        <p style="margin:0;color:var(--muted);font-size:13.5px">Hover for a quick look; click any county on the map (or pick from the list) to pin its numbers here. Gold counties are the 554 Golden Gap counties.</p>
      </div>
      <div class="rank">
        <h3>Golden Gap counties with the most residents 65+</h3>
        <ol id="rank"></ol>
      </div>
    </div>
    <p class="legend">Alaska and Hawaii are shown as insets. Puerto Rico and other territories are not shown. Map: Albers equal-area projection of the Census Bureau's 2025 1:20,000,000 county cartographic boundaries.</p>
  </section>

  <div class="tip" id="tip"></div>

  <article>
    {article_html}
  </article>

  <section id="figures">
    <figure><img src="assets/map_golden_gap.png" alt="County map showing Golden Gap counties"><figcaption><strong>Map.</strong> The 554 Golden Gap counties (gold) where 65+ share is at least 20% and an active HRSA geographic primary care HPSA covers at least 90% of residents.</figcaption></figure>
    <figure><img src="assets/scatter_aging_vs_pcp.png" alt="Scatter plot of share 65+ versus primary care physicians per 100,000"><figcaption><strong>Chart.</strong> Share of residents 65+ against primary care physicians per 100,000 residents; dot area scales with the 65+ population.</figcaption></figure>
    <figure><img src="assets/top_counties_pop65.png" alt="Bar chart of Golden Gap counties with the most residents 65+"><figcaption><strong>Chart.</strong> The Golden Gap counties with the most residents 65 and older.</figcaption></figure>
    <figure><img src="assets/fastest_aging.png" alt="Dumbbell chart of the fastest-aging counties, 2020 to 2025"><figcaption><strong>Chart.</strong> The 15 fastest-aging counties (population 10,000+) between the April 2020 estimates base and July 1, 2025.</figcaption></figure>
    <figure><img src="assets/categories_share.png" alt="Share of counties and share of residents 65+ by category"><figcaption><strong>Chart.</strong> How the 3,144 counties and their 64.6 million residents 65+ split across the five categories.</figcaption></figure>
  </section>

  <section id="method" style="max-width:720px;margin:34px auto 0;font-family:system-ui,sans-serif;font-size:14.5px;line-height:1.6;color:#333">
    <h2 style="font-family:Georgia,serif;font-size:26px">Methodology and sources</h2>
    <ul>
      <li><strong>Population and aging:</strong> U.S. Census Bureau, Vintage 2025 County Population Estimates by Age and Sex (<code>cc-est2025-agesex-all.csv</code>), July 1, 2025; the 2020 comparison uses the April 1, 2020 estimates base (YEAR 1). 3,144 counties and county equivalents in the 50 states and the District of Columbia.</li>
      <li><strong>Primary care physicians:</strong> County Health Rankings &amp; Roadmaps 2025 analytic data, "Primary Care Physicians" (NPPES-based), expressed per 100,000 residents. Rates are missing for 166 counties, including Connecticut's planning regions.</li>
      <li><strong>Shortage areas:</strong> HRSA Data Warehouse, Health Professional Shortage Area — Primary Care detail (<code>BCD_HPSA_FCT_DET_PC</code>), downloaded December 20, 2026; filtered to HPSA Status "Designated" and Designation Type HPSA Geographic or HPSA Geographic High Needs. Where one HPSA spans several counties, its designated population was divided evenly among them; a county is a "Golden Gap" county when 65+ share ≥ 20% and allocated HPSA population / county population ≥ 0.90.</li>
      <li><strong>Boundaries:</strong> U.S. Census Bureau 2025 cartographic boundary file, counties, 1:20,000,000.</li>
      <li><strong>Code and data:</strong> county table <a href="data/golden_gap_counties.csv"><code>golden_gap_counties.csv</code></a>; summary <a href="data/golden_gap_summary.json"><code>golden_gap_summary.json</code></a>; methodology note <a href="methodology.html">HTML</a> / <a href="methodology.md">Markdown</a>; scripts <a href="scripts/build_data.py"><code>build_data.py</code></a>, <a href="scripts/make_charts.py"><code>make_charts.py</code></a>, <a href="scripts/build_site.py"><code>build_site.py</code></a>.</li>
      <li><strong>Download everything behind this story:</strong> <a href="data/golden_gap_counties.csv">county table (CSV, 3,144 rows)</a> · <a href="data/golden_gap_summary.json">summary numbers (JSON)</a> · <a href="data/golden_gap_categories.csv">category summary (CSV)</a> · <a href="data/golden_gap_headlines.csv">headline numbers (CSV)</a> · <a href="data/golden_gap_top_counties.csv">top counties (CSV)</a> · <a href="methodology.html">methodology note</a></li>
    </ul>
    <p><em>Limitations:</em> physician counts describe practice addresses, not appointment capacity or travel time; HPSA designation is an administrative measure that uses provider ratios and poverty; the two measures are only weakly correlated across all counties (r ≈ −0.03). Read the full limitations section in the story.</p>
  </section>
</main>

<footer>
  <p><strong>The Golden Gap</strong> — data journalism entry prepared for the NORC Fact Forward Awards 2027 (Visualization Award category). Sources: U.S. Census Bureau · HRSA · County Health Rankings &amp; Roadmaps. This page is self-contained; no external scripts or trackers.</p>
</footer>

<script>
const ROWS = {row_js};
const SUMMARY = {summary_js};
const CAT = ["Neither","Geographic HPSA only","Aged only","Aged + partial HPSA","Golden Gap"];
const COLOR = ["#5c5c5c","#2b7ba3","#8a7a3e","#9a5b00","#9a5b00"];
const CATCOLOR = ["#5c5c5c","#2b7ba3","#a08c45","#b06a00","#7a4700"];
const F = {{
  fips:0, state:1, county:2, lat:3, lon:4, pop:5, pop65:6, share65:7, d65:8, pcp:9, score:10, cov:11, gap:12, cat:13, rural:14, le:15
}};
const idx = new Map();
const O = ROWS.map(r => {{
  const o = {{}}; for (const k in F) o[k] = r[F[k]]; idx.set(o.fips, o); return o;
}});
const fmt = n => n == null ? "—" : Number(n).toLocaleString("en-US");
const els = {{
  svg: document.getElementById("map"), tip: document.getElementById("tip"), detail: document.getElementById("detail"),
  q: document.getElementById("q"), sug: document.getElementById("suggest"), rank: document.getElementById("rank")
}};
let selected = null;
function pct(x) {{ return x == null ? "—" : Number(x).toFixed(1) + "%"; }}
function describe(o) {{
  return `<b>${{o.county}}, ${{o.state}}</b><br>${{CAT[o.cat]}} · 65+ ${{pct(o.share65)}} (${{fmt(o.pop65)}})<br>PCP per 100k: ${{o.pcp == null ? "no data" : o.pcp.toFixed(1)}} · HPSA score ${{o.score || "—"}}`;
}}
function showDetail(o) {{
  if (!o) return;
  const rows = [
    ["Category", CAT[o.cat]],
    ["Population", fmt(o.pop)],
    ["Residents 65+", `${{fmt(o.pop65)}} (${{pct(o.share65)}})`],
    ["Change in 65+ share, 2020→2025", (o.d65 >= 0 ? "+" : "") + o.d65.toFixed(1) + " pts"],
    ["Primary care physicians per 100,000", o.pcp == null ? "no data" : o.pcp.toFixed(1)],
    ["HRSA HPSA score (0–25, higher = greater shortage)", o.score || "—"],
    ["HPSA coverage of county population", o.cov == null ? "—" : Math.round(o.cov * 100) + "%"],
    ["Rural share", o.rural == null ? "—" : Math.round(o.rural) + "%"],
    ["Life expectancy", o.le == null ? "—" : o.le.toFixed(1) + " years"],
    ["Golden Gap Index (0–100)", o.gap == null ? "—" : o.gap.toFixed(1)]
  ];
  els.detail.innerHTML = `<h3>${{o.county}}, ${{o.state}}</h3><span class="tag" style="background:${{CATCOLOR[o.cat]}}">${{CAT[o.cat]}}</span>` +
    `<table>` + rows.map(r => `<tr><td>${{r[0]}}</td><td>${{r[1]}}</td></tr>`).join("") + `</table>`;
}}
function select(fips) {{
  if (selected) selected.classList.remove("sel");
  selected = els.svg.querySelector(`path[data-fips="${{fips}}"]`);
  if (selected) selected.classList.add("sel");
  showDetail(idx.get(fips));
}}
els.svg.addEventListener("pointermove", e => {{
  const t = e.target.closest("path.cty"); if (!t) return;
  const o = idx.get(t.dataset.fips); if (!o) return;
  els.tip.innerHTML = describe(o);
  els.tip.style.display = "block";
  const w = els.tip.offsetWidth, h = els.tip.offsetHeight;
  els.tip.style.left = Math.min(e.clientX + 14, window.innerWidth - w - 8) + "px";
  els.tip.style.top = Math.max(8, e.clientY - h - 12) + "px";
}});
els.svg.addEventListener("pointerleave", () => els.tip.style.display = "none");
els.svg.addEventListener("click", e => {{
  const t = e.target.closest("path.cty"); if (t) select(t.dataset.fips);
}});
document.querySelectorAll(".tools button[data-f]").forEach(b => b.addEventListener("click", () => {{
  document.querySelectorAll(".tools button[data-f]").forEach(x => x.setAttribute("aria-pressed", "false"));
  b.setAttribute("aria-pressed", "true");
  if (b.dataset.f === "all") els.svg.removeAttribute("data-filter"); else els.svg.dataset.filter = b.dataset.f;
}}));
els.q.addEventListener("input", () => {{
  const q = els.q.value.trim().toLowerCase();
  if (q.length < 2) {{ els.sug.style.display = "none"; return; }}
  const hits = O.filter(o => (o.county + ", " + o.state).toLowerCase().includes(q) || o.state.toLowerCase() === q).slice(0, 10);
  els.sug.innerHTML = hits.map(o => `<div role="option" data-fips="${{o.fips}}">${{o.county}}, ${{o.state}} <small style="color:#888">· ${{CAT[o.cat]}}</small></div>`).join("") || "<div>No match</div>";
  els.sug.style.display = "block";
}});
els.sug.addEventListener("click", e => {{
  const d = e.target.closest("div[data-fips]"); if (!d) return;
  select(d.dataset.fips); els.sug.style.display = "none"; els.q.value = "";
}});
document.addEventListener("click", e => {{ if (!e.target.closest(".search")) els.sug.style.display = "none"; }});
const topList = O.filter(o => o.cat === 4).sort((a, b) => b.pop65 - a.pop65).slice(0, 12);
els.rank.innerHTML = topList.map(o => `<li data-fips="${{o.fips}}">${{o.county}}, ${{o.state}} — ${{fmt(o.pop65)}} (pct ${{o.share65.toFixed(1)}}% 65+)</li>`).join("");
els.rank.addEventListener("click", e => {{ const li = e.target.closest("li[data-fips]"); if (li) {{ select(li.dataset.fips); els.detail.scrollIntoView({{behavior:"smooth", block:"nearest"}}); }} }});
</script>
</body>
</html>
"""
    if FINAL:
        if not AUTHOR:
            sys.exit('--final needs --author "Name" so the byline is not left as a placeholder.')
        page = page.replace("[Author name]", html.escape(AUTHOR))
        left = sorted(set(re.findall(r"\[(?:Author name|draft:[^\]]*|Fill[^\]]*)\]", page)))
        if left:
            sys.exit("Placeholders remain in the final page: " + ", ".join(left))
    (SITE / "index.html").write_text(page, encoding="utf-8")
    print("site written:", SITE / "index.html", len(page), "chars;", len(rows), "counties;", len(paths), "svg paths; final =", FINAL)


if __name__ == "__main__":
    main()
