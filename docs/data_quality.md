# Data Quality Log

Rule for this project: messy data is never fixed silently. Each issue is profiled first,
then logged here with its evidence, impact, and how it is handled.

**Evidence scripts** (re-run any time):
- `ingest/profile_cms_dme_geo.py`: general checks (row counts, duplicates, nulls, numeric validity)
- `ingest/investigate_cms_dme_geo.py`: drill-downs behind specific findings (sections A–G)

**Status values:** Open (not yet handled), Planned (handling agreed, not built yet),
Handled (built and tested), Accepted (known limitation, documented and left as is).

## Summary

| ID | Source | Issue | Severity | Status |
|---|---|---|---|---|
| DQ-001 | cms_dme_geo | National and State rows mixed in one file | High | Planned |
| DQ-002 | cms_dme_geo | Suppression: small rows dropped, small beneficiary counts blanked | Medium | Accepted |
| DQ-003 | cms_dme_geo | Distinct counts and service units are not additive | High | Planned |
| DQ-004 | cms_dme_geo | 126 State rows with blank geography (2014–2020) | Low | Planned |
| DQ-005 | cms_dme_geo | Catheter codes A4352/A4353 spike in 2023–2024 (suspected fraud) | High | Planned |
| DQ-006 | cms_dme_geo | RBCS product categories revised over time | High | Planned |
| DQ-007 | cms_dme_geo | HCPCS code replacement: CGM K0553/K0554 → A4239/E2103 | High | Planned |
| DQ-008 | cms_dme_geo | New lymphedema benefit codes start in 2024 | Medium | Accepted |
| DQ-009 | cms_dme_geo | Fee-for-service Medicare only; covered population shrinking | High | Open |
| DQ-010 | cms_dme_geo | Data dictionary out of date on RBCS level values | Low | Accepted |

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
- **Handling:** open. Candidate: add a fee-for-service enrollment denominator by state and year (CMS publishes one) before forecasting. To decide in the forecasting phase.

### DQ-010: Data dictionary out of date on RBCS levels
- **Found:** 2026-11-28, profile check 11
- **Evidence:** the dictionary lists three groups (DME; Prosthetic and Orthotic; Drugs and Nutritional). The data has five values: `Durable Medical Equipment`, `Orthotic Devices`, `Drugs Administered Through DME`, `Unknown` (meaningful non-DME RBCS groups: vision/hearing, chemotherapy, enteral/parenteral nutrition, injections), and `Non-DME` (6 truly uncategorized codes, RBCS `ZZZZZ`).
- **Impact:** `Unknown` reads like missing data but is a real group.
- **Handling:** documented; relabeled honestly (e.g., "Other (non-DME RBCS)") when categories are built.

## Positive findings (checked and clean)

| Source | Check | Result |
|---|---|---|
| cms_dme_geo | Column drift across 2014–2024 | None: identical 18 columns in all 11 files |
| cms_dme_geo | Load completeness | Rows loaded = file lines − header, every year (453,689 total) |
| cms_dme_geo | Duplicates on year + level + geography + HCPCS + rental flag | None |
| cms_dme_geo | Numeric columns | All numeric; no negatives; counts are whole numbers |
| cms_dme_geo | Leading/trailing spaces | None |
| cms_dme_geo | Obsolete `WW` drug codes | None (2015 reclassification applied to re-published 2014 data) |

## Known risks to profile

From CLAUDE.md. Each one is profiled per source and moved into the log above.

| Risk | Source(s) | Status |
|---|---|---|
| Small cell counts suppressed or redacted | CMS DMEPOS | Geography file: profiled (DQ-002). Provider file: to be profiled |
| Column names and formats change between release years | CMS DMEPOS | Geography file: none found. Provider file: to be profiled |
| HCPCS codes added, retired, or redefined over time | CMS DMEPOS | Confirmed (DQ-006, DQ-007, DQ-008) |
| Providers change NPIs, addresses, and specialties | CMS DMEPOS, NPPES | To be profiled (provider file, NPPES) |
| ZIP codes map to more than one county | HUD crosswalk, Census | To be profiled |
