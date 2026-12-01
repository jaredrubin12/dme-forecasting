# Data Quality Log

Rule for this project: messy data is never fixed silently. Each issue is profiled first,
then logged here with its evidence, impact, and how it is handled.

**Evidence scripts** (re-run any time):
- `ingest/profile_cms_dme_geo.py`: general checks (row counts, duplicates, nulls, numeric validity)
- `ingest/investigate_cms_dme_geo.py`: drill-downs behind specific findings (sections A–G)
- `ingest/profile_cms_dme_rfr.py`: general checks for the provider file (checks 1–12, incl. reconciliation to the Geography file)
- `ingest/investigate_cms_dme_rfr.py`: provider-level drill-downs (catheter referrers, coverage, concentration)
- `ingest/profile_census_acs.py`: Census ACS checks 1–8, incl. join tests to the CMS tables
- `ingest/profile_hud_zip_county.py`: HUD crosswalk checks 1–9, incl. join tests to CMS provider ZIPs and Census counties
- `ingest/profile_nppes_deactivated.py`: NPPES deactivation checks 1–8, incl. the join to CMS referring providers

**Status values:** Open (not yet handled), Planned (handling agreed, not built yet),
Handled (built and tested), Accepted (known limitation, documented and left as is).

## Summary

| ID | Source | Issue | Severity | Status |
|---|---|---|---|---|
| DQ-001 | cms_dme_geo | National and State rows mixed in one file | High | Planned |
| DQ-002 | cms_dme_geo | Suppression: small rows dropped, small beneficiary counts blanked | Medium | Accepted |
| DQ-003 | cms_dme_geo | Distinct counts and service units are not additive | High | Planned |
| DQ-004 | cms_dme_geo | 126 State rows with blank geography (2014–2020) | Low | Planned |
| DQ-005 | cms_dme_geo, cms_dme_rfr | Catheter codes A4352/A4353 spike in 2022–2024 (suspected fraud) | High | Planned |
| DQ-006 | cms_dme_geo | RBCS product categories revised over time | High | Planned |
| DQ-007 | cms_dme_geo | HCPCS code replacement: CGM K0553/K0554 → A4239/E2103 | High | Planned |
| DQ-008 | cms_dme_geo | New lymphedema benefit codes start in 2024 | Medium | Accepted |
| DQ-009 | cms_dme_geo | Fee-for-service Medicare only; covered population shrinking | High | Open |
| DQ-010 | cms_dme_geo | Data dictionary out of date on RBCS level values | Low | Accepted |
| DQ-011 | cms_dme_rfr | Provider rows cover only ~75% of claims and ~62–69% of dollars (suppression) | High | Planned |
| DQ-012 | cms_dme_rfr | Beneficiary counts blank on 65–70% of rows | Medium | Accepted |
| DQ-013 | cms_dme_rfr | Provider state, ZIP, and specialty change from year to year | High | Open |
| DQ-014 | cms_dme_rfr | Data dictionary wrong on specialty source values | Low | Accepted |
| DQ-015 | cms_dme_rfr | Non-state locations and non-numeric ZIPs (territories, military, foreign) | Low | Planned |
| DQ-016 | cms_dme_rfr | High-cost drugs billed through DME dominate some specialties | Medium | Open |
| DQ-017 | census_acs | Special code `-555555555` in margin-of-error columns | Low | Planned |
| DQ-018 | census_acs | 5-year estimates overlap: each release averages five years | Medium | Planned |
| DQ-019 | census_acs | County codes change: renames (2015), Alaska split (2020), Connecticut regions (2022) | Medium | Open |
| DQ-020 | census_acs | Unreliable 65+ estimates in a few tiny counties | Low | Planned |
| DQ-021 | census_acs | Population 65+ is not the Medicare fee-for-service population | High | Planned |
| DQ-022 | census_acs | No ACS data for island territories; a few provider ZIPs have no ZCTA | Low | Accepted |
| DQ-023 | hud_zip_county | Address-type ratios sum to 0 for ZIPs with no addresses of that type | Medium | Planned |
| DQ-024 | hud_zip_county | 24–29% of ZIPs span more than one county | Medium | Planned |
| DQ-025 | hud_zip_county | HUD county codes lag Census boundary changes by up to 8 years | Medium | Planned |
| DQ-026 | hud_zip_county | `city` and `state` columns only exist from 2021 | Low | Accepted |
| DQ-027 | hud_zip_county | ~0.1% of provider claims have ZIPs not in the crosswalk | Low | Accepted |
| DQ-028 | nppes_deactivated | Excel layout: title row above the header, dates as `MM/DD/YYYY` text | Low | Handled |
| DQ-029 | nppes_deactivated | Snapshot only: no reason, no reactivation date, no history kept by CMS | Medium | Planned |
| DQ-030 | nppes_deactivated | 2.8% of referring providers have a deactivated NPI today | Medium | Planned |

## Details

### DQ-001: National and State rows mixed in one file
- **Found:** 2026-11-28, data dictionary + profile check 1
- **Evidence:** every year has ~1,650–1,830 `National` rows and ~37,000–41,000 `State` rows in the same table.
- **Impact:** summing all rows counts every claim and dollar twice.
- **Handling:** staging keeps the level column; every downstream model filters on it explicitly. National and state facts will be separate models or clearly filtered.

### DQ-002: Suppression of small values
- **Found:** 2026-11-28, methodology + profile checks 4, 5, 7
- **Evidence:** minimum `Tot_Suplr_Clms` and `Tot_Suplr_Srvcs` are exactly 11 (rows with 10 or fewer claims are dropped). `Tot_Suplr_Benes` is blank on ~4,700–5,000 rows per year (~11%); its minimum non-blank value is exactly 11.
- **Impact:** a blank beneficiary count means "1 to 10", not zero. State rows sum to 99.9% of national claims and ~99.4% of national allowed dollars, so the gap is small. About 15% of national code/rental pairs (250–310 per year, ~0.1% of claims) have no State rows at all.
- **Handling:** blank beneficiary counts stay NULL (never converted to 0). National totals come from National rows, not from summing States.

### DQ-003: Non-additive measures
- **Found:** 2026-11-28, data dictionary
- **Evidence:** `Tot_Rfrg_Prvdrs`, `Tot_Suplrs`, `Tot_Suplr_Benes` are distinct counts. `Tot_Suplr_Srvcs` units vary by HCPCS code (e.g., insulin is "per 50 units"). Dollar columns are averages per service.
- **Impact:** summing distinct counts double-counts; summing services across codes mixes units; summing averages is meaningless.
- **Handling:** totals computed as average × services (per the dictionary). Marts sum only claims and total dollars across codes; distinct counts and services are reported per code only.

### DQ-004: State rows with blank geography
- **Found:** 2026-11-28, profile checks 2 and 4; investigate section A
- **Evidence:** 126 State-level rows (2014–2020) with no state code or name; at most 0.003% of state claims in any year. Most have a matching explicit `Unknown` (9D) row for the same product and year.
- **Impact:** immaterial in size, but relabeling them as `Unknown` would create duplicate keys.
- **Handling:** keep, labeled `Unspecified` in staging, separate from `Unknown`.

### DQ-005: Catheter billing spike, A4352/A4353 (suspected fraud)
- **Found:** 2026-11-28, profile check 7; investigate sections B, F, G
- **Evidence:** national allowed dollars jumped from $11.45B (2022) to $16.62B (2023). A4353 rose from $53.5M to $3,907M (73×), A4352 from $343.9M to $908.0M. Excluding both codes, 2022→2023 growth is +6.8% ($11.06B → $11.81B). States that were not top-5 in 2022 (Kansas, Michigan) each reach ~$275M in 2023. Still elevated in 2024 (~$1.73B for the two codes).
- **External confirmation:** publicly reported scheme in which a small group of suppliers billed for catheters that were not ordered or delivered; CMS reports stopping over 99% of those payments. See the [CMS case study](https://cms.gov/files/document/cpi-urinary-catheter-case-study.pdf) and the [HHS-OIG report](https://oig.hhs.gov/reports/all/2025/medicare-improperly-paid-suppliers-for-intermittent-urinary-catheters).
- **Impact:** this dataset reports *allowed* amounts on final-action claims and does not net out stopped or recovered payments. A forecast trained on raw 2023–2024 dollars would learn a catheter boom that did not happen.
- **Handling:** raw data unchanged. An anomaly flag on A4352/A4353 for 2023–2024 is added in the intermediate layer; whether to exclude or adjust is decided in the forecasting phase.
- **Update 2026-11-29 (provider file, `investigate_cms_dme_rfr.py` A1–B):** the scheme is visible from **2022**. Referring NPIs with ≥ $1M of catheter allowed dollars in a year: 0 every year 2014–2021, then 86 (2022), 1,974 (2023), 611 (2024). The top 15 referrers of 2023 are general/family practitioners (not urologists), 14 of 15 had $0 of catheters in 2022, each used a single supplier, and six Illinois NPIs show near-identical totals ($4.26–4.37M, 292–302 claims). Because the claims were billed in large volumes per NPI, almost none were suppressed: provider-level coverage of national catheter dollars rose from 70% (2021) to 98% (2023), while all other products stayed at 67–69%.
- **Caution:** the publicly reported scheme used stolen provider identities, so many of these NPIs are likely victims, not participants. Investigation output shows NPI, specialty, and state only, never names.
- **Update 2026-11-30 (NPPES):** only 30 of 2,455 catheter-anomaly referrers (1.2%) have a deactivated NPI, all since 2023, so NPI deactivation is not a usable fraud signal here (DQ-030).
- **Updated handling:** the flag covers **2022–2024** (decision 16). Provider scoring must exclude or neutralize these codes for those years, or a naive ranking would put the anomalous referrers at the top (the top 1% share of dollars jumps from ~27% to 44% in 2023 when catheters are included).

### DQ-006: RBCS product categories revised over time
- **Found:** 2026-11-28, profile checks 10 and 11; investigate section C
- **Evidence:** 400 of 1,926 HCPCS codes change RBCS category across years (never two in the same year). Changes cluster at 2015 (31 codes), 2016 (133), 2022 (96), 2023 (111), 2024 (21); none in 2017–2021. The `Unknown` level falls from ~18% of claims (2014–2015) to ~7–8% (2016 onward) because of the 2016 revision.
- **Impact:** forecasting by category on raw RBCS values would show artificial jumps when CMS re-labels codes.
- **Handling:** each HCPCS code gets one consistent category for all years (its most recent RBCS assignment), applied in the intermediate layer.

### DQ-007: HCPCS code replacement (continuous glucose monitors)
- **Found:** 2026-11-28, investigate sections B and E
- **Evidence:** K0553 (CGM supply allowance) $1,115M in 2022 → $0.1M in 2023; its replacement A4239 appears in 2023 at $1,267M. K0554 → E2103 likewise. Confirmed by DME MAC notices ([Noridian](https://med.noridianmedicare.com/web/jadme/policies/dmd-articles/2023/2023-hcpcs-code-update-january-edition-correct-coding), [CGS](https://cgsmedicare.com/jb/pubs/news/2022/11/cope3601.html)): K0553/K0554 ended 2022-12-31.
- **Impact:** product-level time series break at the code change; a forecast would see one product vanish and another appear.
- **Handling:** a predecessor → successor crosswalk in `data/reference/` (seeded into dbt), extended as more replacements are found.

### DQ-008: New lymphedema benefit codes from 2024
- **Found:** 2026-11-28, profile check 9; investigate section D
- **Evidence:** 149 codes are new in 2024 (vs. 27–46 in other years), mostly compression garments, wraps, and controllers (`A65xx`, `E067x`). The Lymphedema Treatment Act created this Medicare benefit from 2024-01-01 ([AOTA](https://aota.org/advocacy/advocacy-news/2023/new-lymphedema-benefit-increases-patient-access)).
- **Impact:** real new demand (~230K claims in 2024) with no history before 2024.
- **Handling:** kept as is; noted as a known structural change for forecasting.

### DQ-009: Fee-for-service Medicare only
- **Found:** 2026-11-28, methodology section 5
- **Evidence:** the data excludes Medicare Advantage, private insurance, Medicaid-only, VA, and Tricare patients. National claims fell from 93.7M (2014) to 77.6M (2024), −17%, consistent with (but not proof of) beneficiaries moving to Medicare Advantage.
- **Impact:** declining volume may reflect a shrinking covered population rather than lower demand per person.
- **Update 2026-11-30 (Census, `profile_census_acs.py` check 3):** over the same releases the U.S. population aged 65+ grew from 43.8M to 58.4M (+33%), while fee-for-service DME claims fell 17%. Falling claims therefore do not mean falling demand; the shift to Medicare Advantage is the most likely driver.
- **Handling:** open. Candidate: add a fee-for-service enrollment denominator by state and year (CMS publishes one) before forecasting. To decide in the forecasting phase. Census 65+ alone is not a substitute (DQ-021).

### DQ-010: Data dictionary out of date on RBCS levels
- **Found:** 2026-11-28, profile check 11
- **Evidence:** the dictionary lists three groups (DME; Prosthetic and Orthotic; Drugs and Nutritional). The data has five values: `Durable Medical Equipment`, `Orthotic Devices`, `Drugs Administered Through DME`, `Unknown` (meaningful non-DME RBCS groups: vision/hearing, chemotherapy, enteral/parenteral nutrition, injections), and `Non-DME` (6 truly uncategorized codes, RBCS `ZZZZZ`).
- **Impact:** `Unknown` reads like missing data but is a real group.
- **Handling:** documented; relabeled honestly (e.g., "Other (non-DME RBCS)") when categories are built.

### DQ-011: Provider rows cover only part of the market (suppression at provider grain)
- **Found:** 2026-11-29, `profile_cms_dme_rfr.py` checks 4, 5a, 11, 12; `investigate_cms_dme_rfr.py` B
- **Evidence:** rows with fewer than 11 claims are dropped per referring NPI × HCPCS × rental flag (minimum claims is exactly 11). Summed provider rows equal 74–76% of national claims every year (Geography file National rows) and 62–69% of allowed dollars excluding catheters. By state (2024), claims coverage ranges from 60.8% (Puerto Rico) and 64% (Maine) to 80% (Wyoming). Rows per year fall 25% (1.79M → 1.35M) while referring NPIs stay flat (~280–298K): rows per NPI drop from 6.3 to 4.8 as per-provider volumes shrink and more cells fall under the threshold (see DQ-009).
- **Impact:** summing providers understates market size by about a quarter, unevenly by state. Low-volume and emerging referrers are invisible for the products they order in small numbers.
- **Handling:** demand totals and forecasts come from the Geography file. The provider file is used for relative ranking and share within a territory, and the dashboard states the coverage gap (decision 17).

### DQ-012: Beneficiary counts mostly blank in the provider file
- **Found:** 2026-11-29, `profile_cms_dme_rfr.py` checks 3 and 4
- **Evidence:** `Tot_Suplr_Benes` is blank on 65.3% (2014) to 70.3% (2023) of rows; the minimum non-blank value is exactly 11. (Geography file: ~11%.)
- **Impact:** beneficiary counts cannot support provider-level metrics.
- **Handling:** blanks stay NULL; provider metrics use claims, services, and allowed dollars instead (decision 18).

### DQ-013: Provider attributes change over time
- **Found:** 2026-11-29, `profile_cms_dme_rfr.py` checks 9 and 10
- **Evidence:** within a year, every NPI has exactly one state, ZIP, specialty, and name (0 conflicts). Between consecutive years, of NPIs present in both, 1.2–1.5% change state, 3.8–4.4% change ZIP, and 0.9–2.2% change specialty. Changes occur between files of the same release too, so addresses are recorded per data year, not as one snapshot at publication.
- **Impact:** provider attributes are a slowly changing dimension. Attributing a provider's history to their current territory and attributing each year to that year's territory give different answers.
- **Handling:** open; decided when `dim_provider` is built (current-state vs. year-specific attributes).

### DQ-014: Data dictionary wrong on specialty source values
- **Found:** 2026-11-29, `profile_cms_dme_rfr.py` check 5b
- **Evidence:** the dictionary says the values are `claims-specialty` and `NPPES-specialty`. The data has three values with different capitalization: `Claim-Specialty` (95.5% of rows), `NPPES-Specialty` (3.8%), `NPPES-Taxonomy` (0.6%). A filter written from the dictionary matched nothing.
- **Impact:** filters copied from the documentation silently return zero rows.
- **Handling:** staging maps the actual values to a tested accepted-values list.

### DQ-015: Non-state locations and non-numeric ZIP codes
- **Found:** 2026-11-29, `profile_cms_dme_rfr.py` checks 5b, 6, 7
- **Evidence:** besides the 50 states and DC: Puerto Rico, Virgin Islands, Guam, Northern Mariana Islands, American Samoa, Micronesia (`FM`) and Palau (`PW`) with blank FIPS, military mail codes `AA`/`AE`/`AP` (FIPS `9A`–`9C`), `ZZ`/`9E` for foreign countries (DE, CA, SA, JP, …), and `XX`/`9D` unknown. Together under 0.2% of rows. ZIP: 250 blank (the `XX` country rows) and 111 non-numeric (e.g., `AP`). RUCA category blank or `Unknown` on ~0.1% of rows.
- **Impact:** these cannot be mapped to counties or sales territories.
- **Handling:** kept, flagged in staging as outside the 50 states + DC, and grouped as "Other / unmapped" in territory views.

### DQ-016: High-cost drugs billed through the DME benefit
- **Found:** 2026-11-29, `investigate_cms_dme_rfr.py` C2 and a follow-up query
- **Evidence:** 15% of Allergy/Immunology referrers rank in the top 1% of all referrers by allowed dollars (2024). About 80% of their allowed dollars are subcutaneous immune globulin drugs (J1559 Hizentra $178M, J1555 Cuvitru $91M, J1575 HyQvia $43M, …), billed under DME because they are infused with a pump. These codes sit in RBCS `Unknown` (DQ-010).
- **Impact:** a dollar-based score would rank specialists in drugs a medical supply distributor typically does not sell (specialty pharmacy) above high-volume equipment referrers.
- **Handling:** open; product scope for scoring (equipment and supplies vs. drugs) is a business decision for the scoring phase.

### DQ-017: Special code in Census margin-of-error columns
- **Found:** 2026-11-30, ACS documentation + `profile_census_acs.py` check 2
- **Evidence:** the value `-555555555` appears in 34,063 county margin cells (about one per county per year, the total-population margin) and 13 ZCTA margin cells. Census uses it for "controlled" estimates that are fixed to official population estimates and therefore have no sampling error. No other special codes (`-666666666`, `-999999999`, …) appear, and no estimate cell is coded.
- **Impact:** the code is a valid number; treated as a quantity it would subtract half a billion from any margin calculation.
- **Handling:** staging converts every negative estimate or margin to NULL with a reason flag (`controlled` for `-555555555`); a dbt test asserts no negatives remain.

### DQ-018: Overlapping 5-year estimates
- **Found:** 2026-11-30, ACS documentation
- **Evidence:** the "2024" ACS 5-year release pools responses from 2020–2024. Consecutive releases share four of five years.
- **Impact:** release-to-release changes are smoothed and lag the real trend by about two years; Census advises comparing only non-overlapping periods.
- **Handling:** staging records the period (`period_start`, `period_end`). The series is used as a slow-moving driver and per-capita denominator, never to explain a single-year change (decision 25).

### DQ-019: County codes change over time
- **Found:** 2026-11-30, `profile_census_acs.py` check 6
- **Evidence:** 2015: Wade Hampton Census Area, AK (02270) renamed Kusilvak (02158); Shannon County, SD (46113) renamed Oglala Lakota (46102). 2020: Valdez-Cordova Census Area, AK (02261) split into Chugach (02063) and Copper River (02066). 2022: Connecticut's 8 counties (09001–09015) replaced by 9 planning regions (09110–09190), which do not map one-to-one.
- **Impact:** county time series break at these years if joined on FIPS code; Connecticut has no consistent county history across 2021→2022.
- **Update 2026-11-30 (HUD):** the HUD crosswalk adopted these changes years later than Census (DQ-025); its 2024 Q4 file uses exactly the Census 2024 county list.
- **Handling:** open; decided when county marts are built: a county crosswalk in `data/reference/` vs. rolling up to state (the CMS data is state-level anyway). Provider-to-county mapping already uses today's codes (decision 27).

### DQ-020: Unreliable 65+ estimates in tiny counties
- **Found:** 2026-11-30, `profile_census_acs.py` check 5
- **Evidence:** the 65+ estimate's coefficient of variation (margin ÷ 1.645 ÷ estimate; margin of the sum = square root of summed squared margins) has a median of ~4%. Four counties exceed 30% in 2024: Kalawao, HI (14 ± 34), Kenedy, TX (57 ± 46), King, TX (65 ± 40), Loving, TX (27 ± 48); 4–7 counties per year overall.
- **Impact:** per-capita rates and rankings for these counties are mostly noise.
- **Handling:** the 65+ margin and CV are computed in dbt; estimates with CV > 30% are flagged and excluded from rankings.

### DQ-021: Population 65+ is not the Medicare fee-for-service population
- **Found:** 2026-11-30, ACS documentation + CMS methodology (DQ-009)
- **Evidence:** roughly one in eight Medicare beneficiaries is under 65 (disability, end-stage renal disease), and they are heavy DME users; many people aged 65+ are in Medicare Advantage, whose claims are not in the CMS files. U.S. 65+ grew 33% over 2014–2024 while fee-for-service claims fell 17%.
- **Impact:** "claims per 1,000 seniors" would mix real demand differences with differences in Medicare Advantage enrollment; high-MA areas would look like low demand.
- **Handling:** Census 65+ is used as a market-size measure (potential customers), not as the denominator for CMS utilization rates (decision 25). A fee-for-service enrollment denominator remains the open DQ-009 item.

### DQ-022: Geographic coverage gaps between Census and CMS
- **Found:** 2026-11-30, `profile_census_acs.py` checks 7 and 8
- **Evidence:** the ACS covers the 50 states, DC, and Puerto Rico only; CMS state codes for Guam, the Virgin Islands, the Northern Mariana Islands, military, unknown, and foreign locations (0.03% of CMS state-level claims, 2024) have no Census match. Of 15,674 provider ZIPs in 2024, 15,326 match a ZCTA (98.4% of NPIs, 98.3% of claims); the rest are mostly PO-box or single-building ZIPs without a ZCTA.
- **Impact:** small; these areas get no population figures.
- **Handling:** accepted; shown as "Other / unmapped" (with DQ-015). ZIP-to-county mapping will use the HUD crosswalk, not ZCTAs.

### DQ-023: Address-type ratios that sum to 0
- **Found:** 2026-11-30, `profile_hud_zip_county.py` checks 2 and 3
- **Evidence:** for every ZIP and year, `tot_ratio` sums to exactly 1. The type ratios sum to either 1 or 0; they are 0 when the ZIP has no addresses of that type. `bus_ratio` sums to 0 for 41,204 of 434,252 ZIP-years (~9.5%), `res_ratio` for 49,472, `oth_ratio` for 41,939.
- **Impact:** weighting providers by `bus_ratio` alone would give providers in residential-only ZIPs a weight of 0, silently dropping them from county totals.
- **Handling:** weight = `bus_ratio`, falling back to `tot_ratio` for ZIPs whose business ratios sum to 0 (decision 28); a dbt test asserts every ZIP's weights sum to 1.

### DQ-024: ZIPs spanning several counties
- **Found:** 2026-11-30, `profile_hud_zip_county.py` checks 4 and 5
- **Evidence:** 23.5% (2014) to 28.8% (2024) of ZIPs map to more than one county (up to 10); 0–6 per year span two states. About 26% of CMS provider claims are in split ZIPs, but in ~73% of split ZIPs one county holds ≥ 90% of business addresses; claims in ZIPs without such a dominant county are 3.3–3.7%.
- **Impact:** a ZIP alone does not identify a provider's county for about a quarter of volume, though for most of it the answer is near-certain.
- **Handling:** each provider is assigned to the county with the largest weight in their ZIP (decision 29); ratio-weighted allocation is kept for sensitivity checks on county totals.

### DQ-025: HUD county codes lag Census boundary changes
- **Found:** 2026-11-30, `profile_hud_zip_county.py` checks 7 and 8 + API probe of ZIP 06830
- **Evidence:** HUD kept the 2015 Alaska and South Dakota renames (02270 → 02158, 46113 → 46102) at their old codes until 2023, kept Valdez-Cordova (02261; split by Census in 2020) until 2023, and switched Connecticut to planning regions in 2023 (Census: 2022). The 2014 file still has Bedford city, VA (51515), merged in 2013. The 2023 file has a placeholder county `99999` (3 rows, ratios < 0.4%). Only the 2024 Q4 file matches the Census county list exactly.
- **Impact:** joining year-specific HUD files to same-year Census counties fails for these areas, most visibly all of Connecticut in 2022.
- **Handling:** all years are mapped with the 2024 Q4 crosswalk (decision 27). The 2024 file matches 99.90–99.95% of provider claims in every year, at least as well as the same-year files.

### DQ-026: City and state columns added in 2021
- **Found:** 2026-11-30, download check + `load_hud_zip_county.py`
- **Evidence:** the API returns `city` and `state` only from 2021 Q4 onward; 2014–2020 files have 6 columns, later files 8. Loading by column name leaves them blank (not misaligned) for 2014–2020.
- **Impact:** none for joins: the county code (`geoid`) carries the state FIPS in its first two digits.
- **Handling:** accepted; state is derived from `geoid`.

### DQ-027: Provider ZIPs not in the crosswalk
- **Found:** 2026-11-30, `profile_hud_zip_county.py` checks 5 and 6
- **Evidence:** 0.05–0.11% of provider claims per year have a ZIP not in that year's crosswalk. The largest are lockbox or unique ZIPs (Dallas 75320 and 75284, Detroit 48267), military mail (09180), and foreign postal codes (e.g., Bermuda `HM 17`): billing or overseas addresses, not practice locations.
- **Impact:** negligible volume with no county.
- **Handling:** accepted; grouped as "Other / unmapped" with DQ-015 and DQ-022.

### DQ-028: Excel layout of the deactivation report
- **Found:** 2026-11-30, file inspection (step 2c.2)
- **Evidence:** the monthly zip holds one `.xlsx` sheet whose first row is a title (`NPPES Deactivated Records as of Nov 09 2026`) and whose second row is the header (`NPI`, `NPPES Deactivation Date`). Dates are US-format text (`11/08/2026`).
- **Impact:** a naive load would use the title as the column name; a guessed date format could swap day and month.
- **Handling:** the loader skips the title row and stops with an error if the title or header ever changes; staging parses dates with the explicit `%m/%d/%Y` format (0 failures).

### DQ-029: Deactivation report is a snapshot without reasons or history
- **Found:** 2026-11-30, file inspection + NPPES download page
- **Evidence:** two columns only: NPI and deactivation date. No reason (death, retirement, business closure, fraud), no reactivation date. CMS posts only the latest month and replaces the file name monthly; reactivated NPIs presumably drop off the list.
- **Impact:** the flag means "NPI deactivated as of the snapshot date", not "excluded from Medicare" or "fraud". An active NPI can still be revoked or excluded through other systems (PECOS, the OIG exclusion list).
- **Handling:** each monthly file is kept under its dated name (decision 31), building history over time; the dashboard labels the flag with its snapshot date.

### DQ-030: Referring providers with a deactivated NPI
- **Found:** 2026-11-30, `profile_nppes_deactivated.py` checks 3–8
- **Evidence:** 17,670 of 631,489 referring NPIs (2.8%) are deactivated as of 2026-11-09: 11.6% of those last seen in 2014, falling to 0.4% of those active in 2024. Their share of each year's claims falls from 4.95% (2014) to 0.28% (2024). In the 2024 ranking, 9 of the top 1% (2,783 referrers) and 173 of the top 20% are deactivated. Catheter-anomaly referrers: 30 of 2,455 (1.2%).
- **Impact:** past volume from these providers is real, but they cannot be sales targets today.
- **Handling:** an "NPI active as of snapshot" flag in the provider dimension; deactivated providers are excluded from current target lists but kept in historical demand and trend metrics (decision 33).

## Positive findings (checked and clean)

| Source | Check | Result |
|---|---|---|
| cms_dme_geo | Column drift across 2014–2024 | None: identical 18 columns in all 11 files |
| cms_dme_geo | Load completeness | Rows loaded = file lines − header, every year (453,689 total) |
| cms_dme_geo | Duplicates on year + level + geography + HCPCS + rental flag | None |
| cms_dme_geo | Numeric columns | All numeric; no negatives; counts are whole numbers |
| cms_dme_geo | Leading/trailing spaces | None |
| cms_dme_geo | Obsolete `WW` drug codes | None (2015 reclassification applied to re-published 2014 data) |
| cms_dme_rfr | Download completeness | File lines − header = CMS API row count, every year |
| cms_dme_rfr | Load completeness | Rows loaded = file lines − header, every year (17,615,201 total) |
| cms_dme_rfr | Column drift across three release batches (ry25 v20, ry25 v10, ry26 v10) | None: identical 33 columns in all 11 files |
| cms_dme_rfr | Duplicates on year + NPI + HCPCS + rental flag | None |
| cms_dme_rfr | NPI format | All 10 digits starting with 1 or 2; none blank (631,489 distinct NPIs) |
| cms_dme_rfr | Numeric columns | All numeric; no negatives (1,096 rows with $0 average payment, plausible secondary-payer cases) |
| cms_dme_rfr | Provider attributes within a year | One state, ZIP, specialty, and name per NPI per year |
| cms_dme_rfr | Specialty filled | Blank on only 0.5–0.9% of rows; ~93% of NPIs from claims, ~7% from NPPES |
| cms_dme_rfr | Entity type | 99.997% individuals; organizations fall from 121 NPIs (2014) to 2 (2024) |
| census_acs | Load completeness | Rows loaded = CSV records per file (35,428 county rows, 33,772 ZCTA rows) |
| census_acs | Column drift across 11 releases | None: same requested variables every year |
| census_acs | Variable definitions | The 12 B01001 cells for 65+ have identical names 2014–2024 (labels gained colons in later releases, so selection is by name and age band, not full label) |
| census_acs | Keys | Year + state + county and ZCTA unique and well-formed; 52 state codes (50 + DC + PR) |
| census_acs | Missing estimates | None: no estimate cell is blank or coded as missing in any file |
| census_acs | Plausibility | 65+ never exceeds total population; U.S. 65+ of 58.4M in the 2020–2024 release is consistent with published Census figures |
| census_acs | State join to CMS | All 52 Census states match CMS state codes (99.97% of CMS state-level claims) |
| hud_zip_county | Load completeness | Rows loaded = CSV records per file, every year (587,769 total) |
| hud_zip_county | Keys | Year + ZIP + county unique; all ZIPs and county codes are 5 digits |
| hud_zip_county | Ratio values | All numeric and between 0 and 1; `tot_ratio` sums to exactly 1 for every ZIP and year |
| hud_zip_county | Provider ZIP match | 99.89–99.95% of CMS provider claims match a ZIP, every year (vs. 98.3% for ZCTAs) |
| hud_zip_county | Census county join | 2024 Q4 county codes match the Census 2024 county list exactly (3,222; territories aside) |
| nppes_deactivated | Load completeness | Rows loaded = sheet rows − title − header (360,673) |
| nppes_deactivated | Keys and values | NPIs unique and 10 digits; NPIs and dates stored as text in Excel (no digit loss); every date parses as `MM/DD/YYYY` (2005-05-23 to 2026-11-08) |
| nppes_deactivated | Claims after deactivation | None: no referring NPI appears in a CMS data year that starts after its deactivation date (verified two ways) |

## Known risks to profile

From CLAUDE.md. Each one is profiled per source and moved into the log above.

| Risk | Source(s) | Status |
|---|---|---|
| Small cell counts suppressed or redacted | CMS DMEPOS | Geography file: DQ-002. Provider file: DQ-011, DQ-012 |
| Column names and formats change between release years | CMS DMEPOS | None found in either file |
| HCPCS codes added, retired, or redefined over time | CMS DMEPOS | Confirmed (DQ-006, DQ-007, DQ-008) |
| Providers change NPIs, addresses, and specialties | CMS DMEPOS, NPPES | Addresses and specialties: confirmed (DQ-013). NPIs: an individual's NPI is permanent; the change that occurs is deactivation (DQ-030) |
| ZIP codes map to more than one county | HUD crosswalk, Census | Confirmed: 24–29% of ZIPs, ~26% of provider claims (DQ-024); 99.9% of provider claims match the HUD crosswalk |
| Geographic codes change over time | Census, HUD | Confirmed for counties (DQ-019), and HUD lags Census (DQ-025) |
