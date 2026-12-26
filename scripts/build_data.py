#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The Golden Gap — build the county analysis table from four public federal/academic sources.

Inputs (data/raw/, downloaded 2026-12-20 KST):
  1. cc-est2025-agesex-all.csv   U.S. Census Bureau, Vintage 2025 county population estimates
                                 by age and sex (July 1, 2020–2025; YEAR 1 = Apr 1 2020 base, YEAR 7 = Jul 1 2025)
  2. chr_analytic_data2025.csv   County Health Rankings & Roadmaps 2025 analytic data
                                 (Primary Care Physicians ratio, % rural, life expectancy, uninsured)
  3. hrsa_bcd_hpsa_fct_det_pc.xlsx  HRSA Data Warehouse, Health Professional Shortage Area
                                 Primary Care detail (as of the extract, designation dates to 2026-12-16)
  4. 2025_Gaz_counties_national.txt U.S. Census Bureau 2025 Gazetteer county internal points (lat/lon)

Outputs:
  data/golden_gap_counties.csv   one row per county (3,144 counties / county equivalents, 50 states + DC)
  data/golden_gap_summary.json   headline numbers used by the article and the interactive page
  data/golden_gap_map.json       compact rows embedded in site/index.html

Definitions
  aged            share of residents 65+ >= 20.0%  (Vintage 2025 estimate, July 1, 2025)
  pc_hpsa         county has >= 1 ACTIVE ("Designated") HRSA geographic primary care HPSA
                  (Designation Type: HPSA Geographic, HPSA Geographic High Needs, Geographic HPSA)
  hpsa_coverage   sum over the county's geographic HPSAs of (HPSA designation population /
                  number of counties the HPSA spans), divided by county population
  golden_gap      aged AND pc_hpsa AND hpsa_coverage >= 0.90   ("the whole county is short")
  aged_partial    aged AND pc_hpsa AND hpsa_coverage <  0.90
  aged_only       aged AND NOT pc_hpsa
  hpsa_only       NOT aged AND pc_hpsa
  neither         neither aged nor pc_hpsa
  pcp_per100k     County Health Rankings 2025 "Primary Care Physicians raw value" * 100,000
  gap_index       0–100; mean percentile rank of (share 65+) and (inverse pcp_per100k); null without PCP data
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data"

GEO_TYPES = {"HPSA Geographic", "HPSA Geographic High Needs", "Geographic HPSA"}
AGED_THRESHOLD = 20.0
COVERAGE_THRESHOLD = 0.90


def fips5(s: pd.Series) -> pd.Series:
    return s.astype(str).str.replace(r"\.0$", "", regex=True).str.zfill(5)


def load_pep() -> pd.DataFrame:
    pep = pd.read_csv(RAW / "cc-est2025-agesex-all.csv", encoding="latin-1", low_memory=False)
    pep = pep[pep["SUMLEV"] == 50].copy()
    pep["fips"] = pep["STATE"].astype(str).str.zfill(2) + pep["COUNTY"].astype(str).str.zfill(3)

    p7 = pep[pep["YEAR"] == 7].set_index("fips")   # July 1, 2025
    p1 = pep[pep["YEAR"] == 1].set_index("fips")   # April 1, 2020 (estimates base)
    out = pd.DataFrame({
        "fips": p7.index,
        "state": p7["STNAME"].values,
        "county": p7["CTYNAME"].values,
        "pop": p7["POPESTIMATE"].astype(int).values,
        "pop65": p7["AGE65PLUS_TOT"].astype(int).values,
        "pop20": p1["POPESTIMATE"].reindex(p7.index).astype(int).values,
        "pop65_2020": p1["AGE65PLUS_TOT"].reindex(p7.index).astype(int).values,
    })
    out["share65"] = (100 * out["pop65"] / out["pop"]).round(2)
    out["share65_2020"] = (100 * out["pop65_2020"] / out["pop20"]).round(2)
    out["d65_pp"] = (out["share65"] - out["share65_2020"]).round(2)
    return out


def load_hpsa() -> pd.DataFrame:
    h = pd.read_excel(
        RAW / "hrsa_bcd_hpsa_fct_det_pc.xlsx",
        sheet_name="SHORTAGE_AREA_HP_DETAIL_VX",
        dtype=str,
    )
    h = h[h["HPSA Status"] == "Designated"].copy()
    h["fips"] = fips5(h["State and County Federal Information Processing Standard Code"])
    h["score"] = pd.to_numeric(h["HPSA Score"], errors="coerce")
    h["hpop"] = pd.to_numeric(h["HPSA Designation Population"], errors="coerce")
    h = h[h["Designation Type"].isin(GEO_TYPES)].copy()

    # one row per (HPSA, county). A multi-county HPSA's population is split evenly across its counties
    # so that a county's coverage is not overstated.
    u = h.drop_duplicates(["HPSA ID", "fips"]).copy()
    u["n_cty"] = u.groupby("HPSA ID")["fips"].transform("nunique")
    u["pop_alloc"] = u["hpop"] / u["n_cty"]
    u["days_since_update"] = (
        pd.Timestamp("2026-12-20") - pd.to_datetime(u["HPSA Designation Last Update Date"], errors="coerce")
    ).dt.days

    by = u.groupby("fips").agg(
        hpsa_n=("HPSA ID", "nunique"),
        hpsa_score=("score", "max"),
        hpsa_pop_alloc=("pop_alloc", "sum"),
        hpsa_pop_max=("hpop", "max"),
        hpsa_names=("HPSA Name", lambda s: "; ".join(sorted(set(s))[:4])),
        hpsa_last_update=("HPSA Designation Last Update Date", "max"),
    ).reset_index()
    return by


def load_chr() -> pd.DataFrame:
    chr_ = pd.read_csv(RAW / "chr_analytic_data2025.csv", skiprows=[1], dtype=str, low_memory=False)
    chr_ = chr_[chr_["5-digit FIPS Code"].astype(str).str.len() == 5].copy()
    chr_["fips"] = chr_["5-digit FIPS Code"].astype(str)
    num = lambda col: pd.to_numeric(chr_[col], errors="coerce")  # noqa: E731
    out = pd.DataFrame({
        "fips": chr_["fips"],
        "chr_state": chr_["State Abbreviation"],
        "chr_county": chr_["Name"],
        "pcp_raw": num("Primary Care Physicians raw value"),
        "pcp_n": num("Primary Care Physicians numerator"),
        "pop_per_pcp": num("Ratio of population to primary care physicians."),
        "rural": num("% Rural raw value"),
        "life_exp": num("Life Expectancy raw value"),
        "uninsured": num("Uninsured raw value"),
    })
    out["pcp_per100k"] = (out["pcp_raw"] * 100000).round(1)
    out.loc[out["pop_per_pcp"] < 0, "pop_per_pcp"] = np.nan   # CHR flags negative ratios as unreliable
    return out.drop(columns=["pcp_raw"])


def load_gaz() -> pd.DataFrame:
    gaz = pd.read_csv(RAW / "2025_Gaz_counties_national.txt", sep="|", dtype=str, encoding="latin-1")
    gaz.columns = [c.strip() for c in gaz.columns]
    return pd.DataFrame({
        "fips": gaz["GEOID"].str.zfill(5),
        "lat": pd.to_numeric(gaz["INTPTLAT"], errors="coerce"),
        "lon": pd.to_numeric(gaz["INTPTLONG"], errors="coerce"),
        "land_sqmi": pd.to_numeric(gaz["ALAND_SQMI"], errors="coerce"),
    })


def main() -> None:
    df = load_pep()
    hpsa = load_hpsa()
    chr_ = load_chr()
    gaz = load_gaz()

    df = df.merge(hpsa, on="fips", how="left").merge(chr_.drop(columns=["chr_state", "chr_county"]), on="fips", how="left").merge(gaz, on="fips", how="left")

    df["pc_hpsa"] = df["hpsa_n"].notna()
    df["hpsa_cov"] = (df["hpsa_pop_alloc"] / df["pop"]).round(3)
    df["aged"] = df["share65"] >= AGED_THRESHOLD
    df["golden_gap"] = df["aged"] & df["pc_hpsa"] & (df["hpsa_cov"] >= COVERAGE_THRESHOLD)
    df["aged_partial"] = df["aged"] & df["pc_hpsa"] & ~df["golden_gap"]
    df["aged_only"] = df["aged"] & ~df["pc_hpsa"]
    df["hpsa_only"] = ~df["aged"] & df["pc_hpsa"]

    def category(r) -> str:
        if r["golden_gap"]:
            return "golden_gap"
        if r["aged_partial"]:
            return "aged_partial"
        if r["aged_only"]:
            return "aged_only"
        if r["hpsa_only"]:
            return "hpsa_only"
        return "neither"

    df["category"] = df.apply(category, axis=1)

    # Golden Gap Index (0–100): percentile rank of share 65+ and of inverse PCP supply
    has_pcp = df["pcp_per100k"].notna()
    r65 = df["share65"].rank(pct=True)
    rpcp = (-df["pcp_per100k"]).rank(pct=True)
    df["gap_index"] = np.where(has_pcp, (100 * (r65 + rpcp) / 2).round(1), np.nan)

    df = df.sort_values("fips").reset_index(drop=True)
    cols = [
        "fips", "state", "county", "pop", "pop65", "share65", "pop20", "pop65_2020", "share65_2020", "d65_pp",
        "pcp_n", "pcp_per100k", "pop_per_pcp", "rural", "life_exp", "uninsured", "gap_index",
        "pc_hpsa", "hpsa_n", "hpsa_score", "hpsa_cov", "hpsa_pop_alloc", "hpsa_names", "hpsa_last_update",
        "aged", "golden_gap", "aged_partial", "aged_only", "hpsa_only", "category", "lat", "lon", "land_sqmi",
    ]
    df[cols].to_csv(OUT / "golden_gap_counties.csv", index=False, float_format="%.3f")

    # ---------------- summary ----------------
    us_pop = int(df["pop"].sum())
    us_pop65 = int(df["pop65"].sum())
    us_pop65_2020 = int(df["pop65_2020"].sum())
    us_pop20 = int(df["pop20"].sum())
    cat_order = ["golden_gap", "aged_partial", "aged_only", "hpsa_only", "neither"]

    def block(mask: pd.Series) -> dict:
        sub = df[mask]
        return {
            "counties": int(len(sub)),
            "pop": int(sub["pop"].sum()),
            "pop65": int(sub["pop65"].sum()),
            "share65_median": round(float(sub["share65"].median()), 1) if len(sub) else None,
            "pcp_per100k_median": round(float(sub["pcp_per100k"].median()), 1) if sub["pcp_per100k"].notna().any() else None,
            "rural_median": round(float(sub["rural"].median()) * 100, 1) if sub["rural"].notna().any() else None,
            "hpsa_score_median": round(float(sub["hpsa_score"].median()), 1) if sub["hpsa_score"].notna().any() else None,
            "d65_pp_median": round(float(sub["d65_pp"].median()), 2) if len(sub) else None,
            "life_exp_median": round(float(sub["life_exp"].median()), 1) if sub["life_exp"].notna().any() else None,
        }

    def records(sub: pd.DataFrame, n: int | None = None, cols_: list[str] | None = None) -> list[dict]:
        cols_ = cols_ or ["fips", "state", "county", "pop", "pop65", "share65", "d65_pp", "pcp_per100k", "hpsa_score", "hpsa_cov", "gap_index"]
        out = sub.head(n) if n else sub
        recs = []
        for r in out[cols_].itertuples(index=False):
            d = {}
            for k, v in zip(cols_, r):
                if isinstance(v, (np.floating, float)):
                    if math.isnan(float(v)):
                        v = None
                    else:
                        v = round(float(v), 2)
                elif isinstance(v, (np.integer,)):
                    v = int(v)
                elif isinstance(v, (np.bool_, bool)):
                    v = bool(v)
                d[k] = v
            recs.append(d)
        return recs

    gg = df[df["golden_gap"]]
    broad = df[df["aged"] & df["pc_hpsa"]]
    hpsa_all = df[df["pc_hpsa"]]

    top_gg_pop = gg.sort_values("pop65", ascending=False)
    top_gg_share = gg[gg["pop"] >= 1000].sort_values("share65", ascending=False)
    fastest = df[df["pop"] >= 10000].sort_values("d65_pp", ascending=False)

    state_gg = (
        gg.groupby("state").agg(counties=("county", "size"), pop65=("pop65", "sum"))
        .sort_values("counties", ascending=False).reset_index().to_dict(orient="records")
    )

    summary = {
        "generated_at": "2026-12-20 KST",
        "title": "The Golden Gap",
        "definitions": {
            "aged": "share of residents 65+ >= 20.0% (Census Vintage 2025, July 1, 2025)",
            "pc_hpsa": "county contains >= 1 active HRSA geographic primary care HPSA (HPSA Status = Designated)",
            "hpsa_coverage": "allocated HPSA designation population / county population",
            "golden_gap": "aged AND pc_hpsa AND hpsa_coverage >= 0.90",
            "aged_partial": "aged AND pc_hpsa AND hpsa_coverage < 0.90",
            "aged_only": "aged AND NOT pc_hpsa",
            "hpsa_only": "NOT aged AND pc_hpsa",
            "neither": "neither aged nor pc_hpsa",
            "gap_index": "0-100 mean percentile rank of share 65+ and inverse PCP per 100k (2,978 counties with PCP data)",
        },
        "sources": {
            "population": "U.S. Census Bureau, Vintage 2025 County Population Estimates by Age and Sex (cc-est2025-agesex-all.csv)",
            "physicians": "County Health Rankings & Roadmaps 2025 analytic data (Primary Care Physicians; NPPES-based)",
            "hpsa": "HRSA Data Warehouse, HPSA Primary Care detail (BCD_HPSA_FCT_DET_PC; extract downloaded 2026-12-20 KST; designation last update 2026-12-16)",
            "geometry": "U.S. Census Bureau 2025 Gazetteer county internal points",
        },
        "national": {
            "counties": int(len(df)),
            "pop": us_pop,
            "pop65": us_pop65,
            "share65_pct": round(100 * us_pop65 / us_pop, 2),
            "pop65_2020": us_pop65_2020,
            "share65_2020_pct": round(100 * us_pop65_2020 / us_pop20, 2),
            "pop65_growth": us_pop65 - us_pop65_2020,
            "share65_growth_pp": round(100 * us_pop65 / us_pop - 100 * us_pop65_2020 / us_pop20, 2),
            "share65_median_county": round(float(df["share65"].median()), 1),
            "pcp_per100k_median": round(float(df["pcp_per100k"].median()), 1),
            "aged_counties": int(df["aged"].sum()),
            "pc_hpsa_counties": int(df["pc_hpsa"].sum()),
            "golden_gap_counties": int(df["golden_gap"].sum()),
            "aged_partial_counties": int(df["aged_partial"].sum()),
            "aged_and_any_hpsa_counties": int(len(broad)),
            "aged_and_any_hpsa_pop65": int(broad["pop65"].sum()),
            "golden_gap_pop65": int(gg["pop65"].sum()),
            "golden_gap_pop": int(gg["pop"].sum()),
            "golden_gap_share_of_us_pop65_pct": round(100 * gg["pop65"].sum() / us_pop65, 1),
            "pc_hpsa_share_of_us_pop65_pct": round(100 * hpsa_all["pop65"].sum() / us_pop65, 1),
            "pc_hpsa_pop65": int(hpsa_all["pop65"].sum()),
            "hpsa_coverage90_counties": int(df["pc_hpsa"].sum() and (df["hpsa_cov"] >= COVERAGE_THRESHOLD).sum()),
            "hpsa_among_aged_share_pct": round(100 * len(broad) / int(df["aged"].sum()), 1),
            "aged_share_of_hpsa_counties_pct": round(100 * len(broad) / int(df["pc_hpsa"].sum()), 1),
            "zero_pcp_counties": int((df["pcp_n"] == 0).sum()),
            "zero_pcp_pop65": int(df.loc[df["pcp_n"] == 0, "pop65"].sum()),
            "pop65_growth_in_hpsa_counties_pct": round(
                100 * (hpsa_all["pop65"].sum() - hpsa_all["pop65_2020"].sum()) / (us_pop65 - us_pop65_2020), 1
            ),
            "pop65_growth_in_hpsa_counties": int(hpsa_all["pop65"].sum() - hpsa_all["pop65_2020"].sum()),
        },
        "categories": {c: block(df["category"] == c) for c in cat_order},
        "golden_gap_stats": block(df["golden_gap"]),
        "rest_stats": block(~df["golden_gap"]),
        "top_golden_gap_by_pop65": records(top_gg_pop, 15),
        "top_golden_gap_by_share65": records(top_gg_share, 15),
        "fastest_aging_counties_pop10k_plus": records(
            fastest, 15, ["fips", "state", "county", "pop", "share65_2020", "share65", "d65_pp", "pcp_per100k", "pc_hpsa", "golden_gap"]
        ),
        "states_golden_gap": [
            {"state": r["state"], "counties": int(r["counties"]), "pop65": int(r["pop65"])} for r in state_gg
        ],
    }
    (OUT / "golden_gap_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------------- compact map rows for the web page ----------------
    cat_code = {"neither": 0, "hpsa_only": 1, "aged_only": 2, "aged_partial": 3, "golden_gap": 4}
    rows = []
    for r in df.itertuples(index=False):
        rows.append([
            r.fips, r.state, r.county, round(float(r.lat), 3) if pd.notna(r.lat) else None,
            round(float(r.lon), 3) if pd.notna(r.lon) else None,
            int(r.pop), int(r.pop65), round(float(r.share65), 1), round(float(r.d65_pp), 1),
            None if pd.isna(r.pcp_per100k) else round(float(r.pcp_per100k), 1),
            0 if pd.isna(r.hpsa_score) else int(r.hpsa_score),
            None if pd.isna(r.hpsa_cov) else round(float(r.hpsa_cov), 2),
            None if pd.isna(r.gap_index) else round(float(r.gap_index), 1),
            cat_code[r.category],
            None if pd.isna(r.rural) else round(float(r.rural) * 100),
            None if pd.isna(r.life_exp) else round(float(r.life_exp), 1),
        ])
    (OUT / "golden_gap_map.json").write_text(json.dumps(rows, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    n = summary["national"]
    print("Wrote", OUT / "golden_gap_counties.csv", len(df), "rows")
    for k in ["counties", "pop65", "share65_pct", "share65_2020_pct", "pop65_growth", "aged_counties", "pc_hpsa_counties",
              "golden_gap_counties", "aged_partial_counties", "golden_gap_pop65", "pc_hpsa_pop65",
              "hpsa_coverage90_counties", "zero_pcp_counties", "zero_pcp_pop65", "aged_share_of_hpsa_counties_pct"]:
        print(f"  {k}: {n[k]:,}" if isinstance(n[k], int) else f"  {k}: {n[k]}")
    for c in cat_order:
        b = summary["categories"][c]
        print(f"  {c:13s} counties={b['counties']:5d} pop65={b['pop65']:10,} median share65={b['share65_median']} pcp={b['pcp_per100k_median']} rural={b['rural_median']}")
    print("  golden_gap stats:", summary["golden_gap_stats"])
    print("  rest stats:", summary["rest_stats"])


if __name__ == "__main__":
    main()
