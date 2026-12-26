# The Golden Gap — methodology note

*Prepared 2026-12-20 KST; checked and updated 2026-12-27 KST. Companion to the story page (`index.html`), the county table (`data/golden_gap_counties.csv`) and the summary numbers (`data/golden_gap_summary.json`).*

## 1. Question

Where do America's oldest counties and its federally designated primary care shortage areas overlap — and how large is that overlap in people, not just places?

## 2. Data sources (all public, downloaded 2026-12-20 KST)

| Source | What it provides | Vintage / extract | File (data/raw/) |
| --- | --- | --- | --- |
| U.S. Census Bureau, County Population Estimates by Age and Sex | County population, residents 65+ | Vintage 2025; YEAR 7 = July 1, 2025; YEAR 1 = April 1, 2020 estimates base | `cc-est2025-agesex-all.csv` |
| County Health Rankings & Roadmaps (University of Wisconsin Population Health Institute) | Primary care physicians per resident (NPPES provider registry), % rural, life expectancy, uninsured | 2025 analytic data | `chr_analytic_data2025.csv` |
| HRSA Data Warehouse, Health Professional Shortage Area — Primary Care detail | Active HPSA designations, type, score, designation population | Extract downloaded 2026-12-20; designation records last updated 2025-04-30 → 2026-12-16 in 992 of the 994 HPSA counties (Clay County, FL 2021-09-10 and Uintah County, UT 2019-07-01 are older) | `hrsa_bcd_hpsa_fct_det_pc.xlsx` |
| U.S. Census Bureau 2025 Gazetteer | County internal points (lat/lon) | 2025 | `2025_Gaz_counties_national.txt` |
| U.S. Census Bureau cartographic boundary file | County polygons for the map and site SVG | 2025, 1:20,000,000 | `cb_2025_us_county_20m.zip` |

Source URLs and SHA-256 checksums: `data/raw/SOURCES.md`.

## 3. Definitions

- **Aged county** — share of residents 65 or older ≥ 20.0% (i.e., at least one in five), from the July 1, 2025 Census estimate.
- **Geographic primary care HPSA county** — at least one HRSA record with `HPSA Status = Designated` and `Designation Type` in {HPSA Geographic, HPSA Geographic High Needs, Geographic HPSA}. Facility HPSAs (rural health clinics, FQHCs, correctional facilities, etc.) and population-group HPSAs (low-income, homeless, migrant) are excluded.
- **HPSA coverage** — for each HPSA, its `HPSA Designation Population` is divided evenly across the counties it spans (65 HPSAs span more than one county). Coverage = sum of allocated populations / county population. Coverage above 1.0 is capped for display but not for classification.
- **Golden Gap county** — aged county AND geographic HPSA county AND HPSA coverage ≥ 0.90 (the federal shortage area covers at least 9 in 10 residents).
- **Aged + partial HPSA** — aged AND geographic HPSA county AND coverage < 0.90.
- **Aged only** — aged, no geographic HPSA.
- **HPSA only** — geographic HPSA, not aged.
- **Neither** — none of the above.
- **Primary care physicians per 100,000** — County Health Rankings 2025 "Primary Care Physicians raw value" × 100,000. Available for 2,978 of 3,144 counties (missing for 166, including Connecticut's nine planning regions, whose county-equivalent geography changed in 2022).
- **Golden Gap Index (used only in the interactive detail panel)** — the mean of a county's percentile rank on 65+ share and its percentile rank on inverse physician supply, × 100; blank where physician data are missing.

## 4. Processing steps (scripts/build_data.py)

1. Keep `SUMLEV = 50` records from the Census estimates file (3,144 counties / county equivalents in the 50 states and DC; Connecticut planning regions included). Build FIPS = STATE + COUNTY.
2. Extract July 1, 2025 (`YEAR = 7`) and April 1, 2020 estimates base (`YEAR = 1`); compute 65+ share and the 2020→2025 change in percentage points.
3. Filter HRSA to `Designated` + geographic types; deduplicate to one row per (HPSA ID, county); split each HPSA's designated population across its counties; take the county's maximum HPSA score and its allocated coverage.
4. Join County Health Rankings 2025 by 5-digit FIPS. Negative population-to-physician ratios (flagged by CHR as unreliable) are treated as missing.
5. Join 2025 gazetteer points for the map.
6. Classify counties and compute summary tables (`data/golden_gap_summary.json`), the county table (`data/golden_gap_counties.csv`) and the compact web rows (`data/golden_gap_map.json`).

## 5. Headline numbers and where they come from

| Number | Value | Definition in `golden_gap_summary.json` |
| --- | --- | --- |
| U.S. residents 65+ (July 1, 2025) | 64,617,088 (18.91%) | `national.pop65`, `national.share65_pct` |
| U.S. residents 65+ (April 1, 2020 base) | 55,628,091 (16.78%) | `national.pop65_2020`, `national.share65_2020_pct` |
| Growth 2020→2025 | +8,988,997 (+2.13 pts) | `national.pop65_growth` |
| Aged counties (65+ ≥ 20%) | 2,127 (67.7% of counties) | `national.aged_counties` |
| Geographic HPSA counties | 994 (31.6%) | `national.pc_hpsa_counties` |
| HPSA counties with ≥ 90% coverage | 713 | `national.hpsa_coverage90_counties` |
| Older residents in geographic HPSA counties | 16,186,944 (25.1% of U.S. 65+) | `national.pc_hpsa_pop65` |
| Older residents in HPSA counties that are also aged | 5,865,378 | `national.aged_and_any_hpsa_pop65` |
| **Golden Gap counties** | **554** (17.6% of counties) | `national.golden_gap_counties` |
| Golden Gap population / 65+ residents | 10,506,862 / 2,576,535 (4.0% of U.S. 65+) | `golden_gap_stats` |
| Median 65+ share, Golden Gap vs rest | 24.7% vs 21.2% | `golden_gap_stats.share65_median` / `rest_stats` |
| Median PCP per 100,000, Golden Gap vs rest | 31.9 vs 49.7 | `golden_gap_stats.pcp_per100k_median` / `rest_stats` |
| Golden Gap counties that are ≥ 50% rural | 90.1% (65.2%, 361 of 554, are 100% rural) | computed from `golden_gap_counties.csv` (`rural`) |
| Counties with zero primary care physicians listed | 232; 231,078 residents 65+ | `national.zero_pcp_counties` |
| Share of 65+ growth absorbed by HPSA counties | 24.7% (2,224,016 people) | `national.pop65_growth_in_hpsa_counties_pct` |
| Fastest-aging county (pop ≥ 10,000) | McCormick County, SC: 37.79% → 45.14% (+7.35 pts) | `fastest_aging_counties_pop10k_plus[0]` |
| Largest Golden Gap county by 65+ residents | Mohave County, AZ: 78,551 (34.4%), HPSA score 18 | `top_golden_gap_by_pop65[0]` |

## 6. Validation checks performed

- County counts: 3,144 rows, unique FIPS, 50 states + DC; population total 341,784,857 matches the July 1, 2025 U.S. county sum in the source file.
- Aged counties + HPSA counties + overlaps reconcile: 554 + 183 + 1,390 + 257 + 760 = 3,144.
- Sum of category 65+ residents = 64,617,088 = national total.
- The 65+ share computed from raw components (AGE65PLUS_TOT / POPESTIMATE) re-adds to the reported share for every county.
- 994 HPSA counties matched to Census geography (the 63 unmatched HRSA FIPS are territories outside the 50 states + DC).
- Physician rates: 2,978 counties have a non-missing, non-negative rate; 166 missing (incl. CT planning regions).
- Article spot-checks: McCormick, Goochland, Northampton, Mohave, Catron, Tensas, Quitman, Bullock, HPSA scores, state totals — all match `golden_gap_counties.csv`.
- HPSA last-update dates: among the 994 HPSA counties, 992 carry a latest HPSA record last updated between 2025-04-30 and 2026-12-16; Clay County, FL (2021-09-10) and Uintah County, UT (2019-07-01) are older (both are HPSA-only, not Golden Gap).
- Connecticut planning regions: 9 of 9 lack a County Health Rankings physician rate; 2 of the 554 Golden Gap counties are planning regions (Northeastern Connecticut, Northwest Hills).
- Rural share: 499 of 554 Golden Gap counties (90.1%) are ≥ 50% rural; 361 (65.2%) are exactly 100% rural (368, 66.4%, are ≥ 99%).
- Rebuild check (2026-12-27): re-running `scripts/build_data.py`, `scripts/make_charts.py` and `scripts/build_site.py` reproduces the CSV, JSON, PNG and index.html byte-for-byte.

## 7. Limitations (also in the story)

1. **Physician counts are not capacity.** County Health Rankings counts physicians through the national provider registry (NPPES) by practice address; it does not measure appointments, hours, Medicare acceptance, or geriatric training.
2. **Patients cross county lines.** A county with zero listed primary care physicians may be served by clinics in neighboring counties; a county with a high ratio may still have long waits.
3. **HPSA is an administrative measure.** HRSA designation follows federal criteria (42 CFR Part 5, Appendix A): a population-to-primary-care-physician ratio of at least 3,500:1, or between 3,000:1 and 3,500:1 where the area also shows unusually high need (poverty, infant health) or insufficient capacity; scores are 0–25, higher meaning greater shortage. In 992 of the 994 HPSA counties the designation records used here were last updated April 2025–December 2026; Clay County, Florida (2021) and Uintah County, Utah (2019) carry older last-update dates.
4. **Partial-county designations.** 994 counties contain a geographic HPSA, but only 713 have coverage ≥ 90%; the remainder have a HPSA covering part of the county. Coverage is estimated by splitting a multi-county HPSA's designated population evenly across its counties.
5. **Estimates, not a census.** 65+ shares are Vintage 2025 estimates (July 1, 2025); the trend compares to the April 1, 2020 estimates base (a 5-year-and-3-month gap).
6. **Weak overall correlation.** Across all counties the correlation between 65+ share and PCP per 100,000 is about −0.03. Aging alone does not predict physician supply; the overlap is specific to shortage-designated counties.
7. **Connecticut.** Its nine planning regions have no County Health Rankings physician rate (the rate is listed as missing), and 2 of the 554 Golden Gap counties are Connecticut planning regions (Northeastern Connecticut and Northwest Hills).
8. **No causal claim.** The piece describes overlap, not causes; it does not evaluate whether HPSA designation improved access.

## 8. Reproducing

The published package carries the derived data (`data/`), the scripts (`scripts/`) and this note; the scripts are the ones used in the working folder, which also holds the article source and the `charts/` folder. The five original source files (about 45 MB) are not redistributed here; their official URLs and SHA-256 checksums are in `data/raw/SOURCES.md`. To reproduce from scratch, download them into `data/raw/` and run from the working folder:

```bash
python3 scripts/build_data.py      # data/*.csv, *.json from data/raw/
python3 scripts/make_charts.py     # charts/*.png
python3 scripts/build_site.py      # index.html (draft banner on until --final --author "Name" is passed)
python3 scripts/audit_site.py      # pre-publication checks (links, personal data, placeholders, zip sync)
python3 scripts/package_site.py    # Golden_Gap_site.zip from site/
```

Requires Python 3.12 with pandas, numpy, matplotlib, openpyxl, pyshp (installed 2026-12-20: pyshp 3.2.0).

Re-run check (2026-12-27): `build_data.py`, `make_charts.py` and `build_site.py` reproduced the county table, summary, map rows, five charts and index.html byte-for-byte.
