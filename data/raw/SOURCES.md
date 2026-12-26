# Raw data sources — The Golden Gap

All files downloaded 2026-12-20 KST (2026-12-19 UTC) into this folder. No source file was edited.

| File | Publisher | URL | Size | SHA-256 |
| --- | --- | --- | --- | --- |
| `cc-est2025-agesex-all.csv` | U.S. Census Bureau — County Population Estimates by Age and Sex, Vintage 2025 | https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/counties/asrh/cc-est2025-agesex-all.csv | 10,180,530 B | `9220eb2b4eabfd267a633665028164fced81d1b11c74425006e8a0bd6aeb8f7a` |
| `chr_analytic_data2025.csv` | County Health Rankings & Roadmaps 2025 (University of Wisconsin Population Health Institute) | https://www.countyhealthrankings.org/sites/default/files/media/document/analytic_data2025.csv | 13,085,669 B | `e5a038a89439b1a7a872a62c6699cd3aa69f5d02ca2f6aac4d16749a146a833e` |
| `hrsa_bcd_hpsa_fct_det_pc.xlsx` | HRSA Data Warehouse — Health Professional Shortage Area: Primary Care detail (`BCD_HPSA_FCT_DET_PC`) | https://data.hrsa.gov/DataDownload/DD_Files/BCD_HPSA_FCT_DET_PC.xlsx | 20,207,540 B | `8a7d87bdbb090713878aac9f2e0babb1e0517f0c454c9bec793fec5a996b5639` |
| `2025_Gaz_counties_national.txt` | U.S. Census Bureau — 2025 Gazetteer, county internal points | https://www2.census.gov/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_counties_national.zip (extracted) | 332,830 B | `1914f0d83243362de83b8ddd298c213b1768d63d62d19464743289abd8bb35b1` |
| `cb_2025_us_county_20m.zip` | U.S. Census Bureau — 2025 cartographic boundary file, counties (1:20,000,000) | https://www2.census.gov/geo/tiger/GENZ2025/shp/cb_2025_us_county_20m.zip | 907,162 B | `745a193ddcb63337befa83a55c031c0fdd0c16a66fd12b56e2f274829624bb65` |

## Notes on each source

- **Census PEP (`cc-est2025-agesex-all.csv`)** — `SUMLEV=50` rows are counties (3,144 in the 50 states + DC, including Connecticut's 9 planning regions). `YEAR` 1 = April 1, 2020 estimates base; `YEAR` 7 = July 1, 2025. Fields used: `POPESTIMATE`, `AGE65PLUS_TOT`, `STATE`, `COUNTY`, `STNAME`, `CTYNAME`.
- **County Health Rankings (`chr_analytic_data2025.csv`)** — row 2 holds the machine column names (`v004_rawvalue` = Primary Care Physicians raw value = physicians per resident). Fields used: `5-digit FIPS Code`, `Primary Care Physicians raw value`, `Primary Care Physicians numerator`, `Ratio of population to primary care physicians.`, `% Rural raw value`, `Life Expectancy raw value`, `Uninsured raw value`. Missing for 166 counties (incl. all 9 CT planning regions).
- **HRSA HPSA (`hrsa_bcd_hpsa_fct_det_pc.xlsx`)** — sheet `SHORTAGE_AREA_HP_DETAIL_VX` (81,289 rows; 22,407 `Designated`; 4,463 geographic rows). Fields used: `HPSA ID`, `HPSA Name`, `HPSA Status`, `Designation Type`, `HPSA Discipline Class` (all Primary Care), `HPSA Score`, `HPSA Designation Population`, `State and County Federal Information Processing Standard Code`, `HPSA Designation Last Update Date`.
- **Gazetteer** — pipe-delimited; fields `GEOID`, `INTPTLAT`, `INTPTLONG`, `ALAND_SQMI`.
- **Cartographic boundary** — shapefile read with pyshp; `GEOID` matches the county FIPS used in the Census estimates file.

## Rule documents (saved separately in `downloads/norc/`)

- Official Rules: https://www.norc.org/content/dam/norc-org/pdf2026/Fact-Forward-Awards-Official-Rules_112426.pdf
- Entry Form Guide: https://www.norc.org/content/dam/norc-org/pdf2026/FF-Awards-Entry-Guide-2027.pdf
- Awards page: https://www.norc.org/fact-forward-awards.html
