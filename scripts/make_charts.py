#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Golden Gap — static charts (PNG) from data/golden_gap_counties.csv.

Outputs (charts/):
  map_golden_gap.png          county map, 5 categories
  scatter_aging_vs_pcp.png    aging share vs primary care physicians per 100k
  top_counties_pop65.png      Golden Gap counties with the most residents 65+
  fastest_aging.png           fastest-aging counties, 2020 → 2025 (dumbbell)
  categories_share.png        share of counties vs share of residents 65+ by category
"""
from __future__ import annotations

import json
import math
import zipfile
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shapefile  # pyshp
from matplotlib.collections import PolyCollection
from matplotlib.patches import Patch

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "charts"
RAW = DATA / "raw"
OUT.mkdir(exist_ok=True)

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "axes.edgecolor": "#3b3b3b",
    "axes.linewidth": 0.8,
    "text.color": "#1c1c1c",
    "axes.labelcolor": "#1c1c1c",
    "xtick.color": "#3b3b3b",
    "ytick.color": "#3b3b3b",
    "figure.facecolor": "#fbfaf7",
    "axes.facecolor": "#fbfaf7",
    "savefig.facecolor": "#fbfaf7",
})

COLORS = {
    "golden_gap": "#9a5b00",
    "aged_partial": "#e0a02f",
    "aged_only": "#efe3bd",
    "hpsa_only": "#9ecae1",
    "neither": "#d9dde0",
}
LABELS = {
    "golden_gap": "Golden Gap  (65+ ≥ 20% + HPSA covers ≥ 90% of county)",
    "aged_partial": "Aged + partial HPSA",
    "aged_only": "Aged only (65+ ≥ 20%, no geographic HPSA)",
    "hpsa_only": "Geographic HPSA only (65+ < 20%)",
    "neither": "Neither",
}
SHORT_LABELS = {
    "golden_gap": "Golden Gap",
    "aged_partial": "Aged + partial HPSA",
    "aged_only": "Aged only",
    "hpsa_only": "HPSA only",
    "neither": "Neither",
}
INK = "#1c1c1c"
MUTED = "#5c5c5c"
ACCENT = "#9a5b00"


# --------------------------------------------------------------------------- Albers
def albers(lon, lat, lat1, lat2, lat0, lon0):
    lon = np.radians(lon)
    lat = np.radians(lat)
    p1, p2, p0, l0 = map(math.radians, (lat1, lat2, lat0, lon0))
    n = (math.sin(p1) + math.sin(p2)) / 2
    C = math.cos(p1) ** 2 + 2 * n * math.sin(p1)
    rho = np.sqrt(np.maximum(C - 2 * n * np.sin(lat), 0)) / n
    rho0 = math.sqrt(C - 2 * n * math.sin(p0)) / n
    theta = n * (lon - l0)
    x = rho * np.sin(theta)
    y = rho0 - rho * np.cos(theta)
    return x, y


def project(ring, region):
    """region: 'conus' | 'ak' | 'hi' -> x, y in a shared figure coordinate space."""
    arr = np.asarray(ring, dtype=float)
    lon, lat = arr[:, 0], arr[:, 1]
    if region == "conus":
        return albers(lon, lat, 29.5, 45.5, 37.5, -96.0)
    # raw regional projection first; fit to inset box below with fit_inset()
    if region == "ak":
        return albers(lon, lat, 55.0, 65.0, 60.0, -154.0)
    return albers(lon, lat, 8.0, 18.0, 13.0, -157.0)


INSET_BOX = {
    "ak": (-0.500, -0.365, 0.175, 0.150),   # x0, y0, w, h
    "hi": (-0.310, -0.365, 0.120, 0.095),
}


def fit_insets(geoms: dict) -> dict:
    """Scale/translate the raw AK and HI projections to sit inside their inset boxes."""
    for region, (x0, y0, w, h) in INSET_BOX.items():
        allx, ally = [], []
        for fips, polys in geoms.items():
            st = fips[:2]
            if (region == "ak" and st != "02") or (region == "hi" and st != "15"):
                continue
            for p in polys:
                # polys are already raw projection for non-conus; identifed by fips prefix
                allx.append(p[:, 0]); ally.append(p[:, 1])
        if not allx:
            continue
        xs = np.concatenate(allx); ys = np.concatenate(ally)
        minx, maxx, miny, maxy = xs.min(), xs.max(), ys.min(), ys.max()
        scale = min((w - 0.012) / (maxx - minx), (h - 0.012) / (maxy - miny))
        cx = (minx + maxx) / 2; cy = (miny + maxy) / 2
        bx = x0 + w / 2; by = y0 + h / 2
        for fips, polys in geoms.items():
            st = fips[:2]
            if (region == "ak" and st != "02") or (region == "hi" and st != "15"):
                continue
            geoms[fips] = [np.column_stack([(p[:, 0] - cx) * scale + bx, (p[:, 1] - cy) * scale + by]) for p in polys]
    return geoms


def load_geoms():
    z = zipfile.ZipFile(RAW / "cb_2025_us_county_20m.zip")
    tmp = RAW / ".shp2025"
    tmp.mkdir(exist_ok=True)
    z.extractall(tmp)
    r = shapefile.Reader(str(tmp / "cb_2025_us_county_20m.shp"))
    geoms = {}
    for sr in r.iterShapeRecords():
        fips = sr.record["GEOID"]
        st = fips[:2]
        region = "ak" if st == "02" else "hi" if st == "15" else "conus" if st not in ("60", "66", "69", "72", "78") else "other"
        if region == "other":
            continue
        polys = []
        parts = list(sr.shape.parts) + [len(sr.shape.points)]
        for a, b in zip(parts[:-1], parts[1:]):
            ring = sr.shape.points[a:b]
            x, y = project(ring, region)
            polys.append(np.column_stack([x, y]))
        geoms[fips] = polys
    return geoms


def draw_map(df: pd.DataFrame, geoms: dict) -> None:
    fig, ax = plt.subplots(figsize=(13.6, 8.6), dpi=200)
    ax.set_facecolor("#f3f6f8")
    fig.patch.set_facecolor("#f3f6f8")
    polys, cols = [], []
    for rec in df.itertuples(index=False):
        for p in geoms.get(rec.fips, []):
            polys.append(p)
            cols.append(COLORS[rec.category])
    pc = PolyCollection(polys, facecolors=cols, edgecolors="#f3f6f8", linewidths=0.25)
    ax.add_collection(pc)
    ax.set_xlim(-0.505, 0.45)
    ax.set_ylim(-0.37, 0.30)
    ax.set_aspect("equal")
    ax.axis("off")

    # insets frames
    for region, (x0, y0, w, h) in INSET_BOX.items():
        ax.add_patch(plt.Rectangle((x0, y0), w, h, fill=False, ec="#b9c2c8", lw=0.8))
        ax.text(x0 + 0.004, y0 + h - 0.004, "Alaska" if region == "ak" else "Hawaii", fontsize=7.5, color=MUTED, va="top")

    # annotations (Albers CONUS coords)
    notes = [
        ("35003", "Catron County, NM\n45.7% are 65+", -0.01, -0.075),
        ("04015", "Mohave County, AZ\n34.4% are 65+", -0.135, -0.005),
        ("53031", "Jefferson County, WA\n44.2% are 65+", 0.052, -0.040),
        ("45065", "McCormick County, SC\nfastest aging: +7.4 pts", 0.065, -0.075),
    ]
    for fips, text, dx, dy in notes:
        row = df[df["fips"] == fips].iloc[0]
        xa, ya = albers(np.array([row["lon"]]), np.array([row["lat"]]), 29.5, 45.5, 37.5, -96.0)
        x, y = float(xa[0]), float(ya[0])
        ax.scatter([x], [y], s=22, color=INK, zorder=5, edgecolor="white", linewidth=0.8)
        ax.annotate(text, xy=(x, y), xytext=(x + dx, y + dy), fontsize=7.2, color=INK,
                    arrowprops=dict(arrowstyle="-", color=MUTED, lw=0.6), ha="left", va="center")
    ax.plot([-0.51, -0.51], [-0.02, -0.02], alpha=0)

    # legend
    order = ["golden_gap", "aged_partial", "aged_only", "hpsa_only", "neither"]
    counts = df["category"].value_counts()
    handles = [Patch(facecolor=COLORS[k], edgecolor="#b0b0b0", linewidth=0.4,
                     label=f"{LABELS[k]} — {counts.get(k, 0):,} counties") for k in order]
    leg = ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(1.0, 0.005), fontsize=7.8,
                    frameon=True, facecolor="#ffffff", edgecolor="#cccccc")
    leg.get_frame().set_alpha(0.95)

    ax.set_title("", fontsize=1)
    fig.text(0.012, 0.962, "The Golden Gap: counties where America is aging and primary care is officially short",
             fontsize=15.0, fontweight="bold", color=INK)
    fig.text(0.012, 0.922,
             "3,144 counties (50 states + DC). Gold = 65+ share ≥ 20% and an active HRSA geographic primary care HPSA covering ≥ 90% of residents. "
             "Pale gold = aged but only a partial-county HPSA. Blue = shortage area only.",
             fontsize=8.6, color=MUTED)
    fig.text(0.012, 0.018, "Sources: U.S. Census Bureau Vintage 2025 county population estimates · HRSA Data Warehouse HPSA Primary Care detail (Dec 2026) · County Health Rankings 2025 · Census 2025 cartographic boundaries.",
             fontsize=7, color=MUTED)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.895, bottom=0.045)
    fig.savefig(OUT / "map_golden_gap.png")
    plt.close(fig)


def draw_scatter(df: pd.DataFrame, summary: dict) -> None:
    fig, ax = plt.subplots(figsize=(11.2, 7.0), dpi=200)
    d = df.copy()
    d["pcp_plot"] = d["pcp_per100k"].fillna(0)
    order = ["neither", "hpsa_only", "aged_only", "aged_partial", "golden_gap"]
    for k in order:
        sub = d[d["category"] == k]
        s = np.sqrt(sub["pop65"]) * 0.9 + 4
        ax.scatter(sub["share65"], sub["pcp_plot"].clip(upper=170), s=s, c=COLORS[k],
                   alpha=0.85 if k == "golden_gap" else 0.55, edgecolors="none", label=f"{SHORT_LABELS[k]} ({len(sub):,})",
                   zorder=4 if k == "golden_gap" else (3 if k == "aged_partial" else 2))
    ax.axvline(20, color=ACCENT, lw=1.1, ls="--")
    ax.axvline(summary["national"]["share65_pct"], color=MUTED, lw=0.8, ls=":")
    ax.axhline(summary["national"]["pcp_per100k_median"], color=MUTED, lw=0.8, ls=":")
    ax.text(20.4, 166, "aged threshold: 1 in 5 residents is 65+", color=ACCENT, fontsize=8.3)
    ax.text(summary["national"]["share65_pct"] - 0.4, 166, f"U.S. 65+ share {summary['national']['share65_pct']}%",
            color=MUTED, fontsize=8, ha="right")
    ax.text(58, summary["national"]["pcp_per100k_median"] + 2.5,
            f"U.S. county median: {summary['national']['pcp_per100k_median']} primary care physicians per 100k", color=MUTED, fontsize=8, ha="right")

    ann = [("04015", "Mohave, AZ"), ("35003", "Catron, NM"), ("53031", "Jefferson, WA"), ("45065", "McCormick, SC"),
           ("53055", "San Juan, WA"), ("04012", "La Paz, AZ"), ("13239", "Quitman, GA"), ("47111", "Macon, TN")]
    offs = {"04015": (1.2, 6), "35003": (1.2, 4), "53031": (1.0, 7), "45065": (-1.0, 8), "53055": (1.0, -10),
            "04012": (1.0, 4), "13239": (1.0, 4), "47111": (1.0, -9)}
    for fips, name in ann:
        rows = d[d["fips"] == fips]
        if rows.empty:
            continue
        r = rows.iloc[0]
        y = min(r["pcp_plot"], 170)
        ax.annotate(name, xy=(r["share65"], y), xytext=(r["share65"] + offs[fips][0], y + offs[fips][1]),
                    fontsize=7.4, color=INK, arrowprops=dict(arrowstyle="-", color="#777", lw=0.6))
    ax.set_xlim(5, 60)
    ax.set_ylim(-4, 180)
    ax.set_xlabel("Share of county residents who are 65 or older (%, July 1, 2025)", fontsize=9.5)
    ax.set_ylabel("Primary care physicians per 100,000 residents (2025)", fontsize=9.5)
    fig.text(0.012, 0.965, "Older counties do not always have fewer doctors — but the shortage areas are disproportionately old",
             fontsize=13, fontweight="bold", color=INK)
    fig.text(0.012, 0.922, "Each dot is a county. Dot area scales with its 65+ population. 2,978 counties with primary care physician data.",
             fontsize=8.2, color=MUTED)
    leg = ax.legend(loc="upper right", fontsize=8, frameon=True, facecolor="#ffffff", edgecolor="#cccccc", markerscale=0.7)
    for h in leg.legend_handles:
        try:
            h.set_sizes([28]); h.set_alpha(0.9)
        except Exception:
            pass
    ax.grid(alpha=0.18)
    fig.text(0.012, 0.018, "Sources: Census Bureau Vintage 2025 county estimates · County Health Rankings 2025 (NPPES-based PCP counts) · HRSA HPSA Primary Care detail.",
             fontsize=7, color=MUTED)
    fig.subplots_adjust(left=0.065, right=0.985, top=0.885, bottom=0.10)
    fig.savefig(OUT / "scatter_aging_vs_pcp.png")
    plt.close(fig)


def draw_top(df: pd.DataFrame, summary: dict) -> None:
    top = pd.DataFrame(summary["top_golden_gap_by_pop65"]).iloc[::-1]
    fig, ax = plt.subplots(figsize=(11.0, 7.2), dpi=200)
    y = np.arange(len(top))
    ax.barh(y, top["pop65"] / 1000, color=ACCENT, alpha=0.9, height=0.72)
    ax.set_yticks(y, [f"{r.county}, {r.state}" for r in top.itertuples()], fontsize=8.3)
    for i, r in enumerate(top.itertuples()):
        ax.text(r.pop65 / 1000 + 1.2, i, f"{r.share65:.0f}% 65+  ·  {int(r.hpsa_score)} HPSA score", va="center", fontsize=7.6, color=MUTED)
    ax.set_xlim(0, top["pop65"].max() / 1000 * 1.42)
    ax.set_xlabel("Residents aged 65+ (thousands)", fontsize=9.5)
    fig.text(0.012, 0.962, "The Golden Gap counties with the most older residents", fontsize=13.5, fontweight="bold", color=INK)
    fig.text(0.012, 0.922, "554 counties meet both tests: 65+ share ≥ 20% and an active geographic primary care HPSA covering ≥ 90% of the county.",
             fontsize=8.2, color=MUTED)
    ax.grid(axis="x", alpha=0.2)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.subplots_adjust(left=0.285, right=0.985, top=0.865, bottom=0.10)
    fig.savefig(OUT / "top_counties_pop65.png")
    plt.close(fig)


def draw_fastest(summary: dict) -> None:
    fast = pd.DataFrame(summary["fastest_aging_counties_pop10k_plus"]).sort_values("d65_pp").reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(10.6, 7.2), dpi=200)
    y = np.arange(len(fast))
    for i, r in fast.iterrows():
        c = ACCENT if r["golden_gap"] else ("#e0a02f" if r["pc_hpsa"] else "#8aa7b8")
        ax.plot([r["share65_2020"], r["share65"]], [i, i], color=c, lw=2.4, alpha=0.75, zorder=2)
        ax.scatter(r["share65_2020"], i, s=30, facecolor="white", edgecolor=c, zorder=3, linewidth=1.4)
        ax.scatter(r["share65"], i, s=42, color=c, zorder=4)
        ax.text(r["share65"] + 0.6, i, f"{r['share65']:.1f}%  (+{r['d65_pp']:.1f})", va="center", fontsize=7.5, color=INK)
    ax.set_yticks(y, [f"{r.county}, {r.state}" for r in fast.itertuples()], fontsize=8)
    ax.set_xlim(18, 51)
    ax.set_xlabel("Share of residents 65+ (%, 2020 base → July 1, 2025)", fontsize=9.5)
    fig.text(0.012, 0.962, "The fastest-aging counties, 2020 → 2025 (population 10,000+)", fontsize=13.5, fontweight="bold", color=INK)
    fig.text(0.012, 0.922, "Hollow dot: April 2020 estimates base. Filled dot: July 1, 2025. Gold = Golden Gap county; amber = aged + partial HPSA; blue = HPSA only.",
             fontsize=8, color=MUTED)
    ax.grid(axis="x", alpha=0.2)
    for s in ["top", "right"]:
        ax.spines[s].set_visible(False)
    fig.subplots_adjust(left=0.215, right=0.975, top=0.855, bottom=0.10)
    fig.savefig(OUT / "fastest_aging.png")
    plt.close(fig)


def draw_categories(summary: dict) -> None:
    order = ["golden_gap", "aged_partial", "aged_only", "hpsa_only", "neither"]
    cats = summary["categories"]
    total_c = summary["national"]["counties"]
    total_p = summary["national"]["pop65"]
    fig, axes = plt.subplots(1, 2, figsize=(11.0, 4.4), dpi=200)
    for ax, metric, title, tot in [
        (axes[0], "counties", "Share of counties", total_c),
        (axes[1], "pop65", "Share of U.S. residents aged 65+", total_p),
    ]:
        vals = [cats[k][metric] / tot * 100 for k in order]
        ax.bar(range(len(order)), vals, color=[COLORS[k] for k in order], width=0.72)
        for i, v in enumerate(vals):
            ax.text(i, v + 1.0, f"{v:.1f}%", ha="center", fontsize=8, color=INK)
        ticks = []
        for k in order:
            n_raw = cats[k][metric]
            unit = "M 65+" if metric == "pop65" else "counties"
            cnt = (f"{n_raw/1e6:,.1f}M" if metric == "pop65" else f"{n_raw:,}")
            ticks.append(SHORT_LABELS[k].replace(" + ", "\n+ ") + f"\n{cnt} {unit}")
        ax.set_xticks(range(len(order)), ticks, fontsize=7.6)
        ax.set_ylim(0, max(vals) * 1.22)
        ax.set_title(title, fontsize=10.5, loc="left")
        ax.grid(axis="y", alpha=0.2)
        for s in ["top", "right"]:
            ax.spines[s].set_visible(False)
    fig.suptitle("How the 3,144 counties and their 64.6 million older residents split by category", fontsize=12.5, fontweight="bold", x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.02, 1, 0.94))
    fig.savefig(OUT / "categories_share.png")
    plt.close(fig)


def main() -> None:
    df = pd.read_csv(DATA / "golden_gap_counties.csv", dtype={"fips": str})
    summary = json.loads((DATA / "golden_gap_summary.json").read_text(encoding="utf-8"))
    geoms = load_geoms()
    geoms = fit_insets(geoms)
    draw_map(df, geoms)
    draw_scatter(df, summary)
    draw_top(df, summary)
    draw_fastest(summary)
    draw_categories(summary)
    print("charts written to", OUT)
    for p in sorted(OUT.glob("*.png")):
        print(" ", p.name, p.stat().st_size)


if __name__ == "__main__":
    main()
