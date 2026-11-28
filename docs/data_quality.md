# Data Quality Log

Rule for this project: messy data is never fixed silently. Each issue is profiled first,
then logged here with its impact and how it was handled.

## Issue log

| # | Date | Source | Issue | How found | Impact | Handling | Status |
|---|---|---|---|---|---|---|---|
| | | | *No issues logged yet* | | | | |

**Status values:** Open, Handled, Accepted (known limitation, documented and left as is).

## Known risks to profile

These are expected in the source data. Each one will be profiled once the data is loaded
and then moved into the issue log above.

| Risk | Source(s) | Status |
|---|---|---|
| Small cell counts suppressed or redacted | CMS DMEPOS | To be profiled |
| Column names and formats change between release years | CMS DMEPOS | To be profiled |
| HCPCS codes added, retired, or redefined over time | CMS DMEPOS | To be profiled |
| Providers change NPIs, addresses, and specialties | CMS DMEPOS, NPPES | To be profiled |
| ZIP codes map to more than one county | HUD crosswalk, Census | To be profiled |
