# Data Dictionary

Business definitions for the final (mart) tables used by the forecasts, the provider
scoring, and the Power BI report. Column descriptions are also kept in the dbt YAML files,
so `dbt docs` shows the same definitions.

*No mart tables yet. Entries are added as each mart is built.*

## Template

### `table_name`

**Purpose:** what business question this table answers.
**Grain:** what one row represents (e.g., one provider per HCPCS code per year).
**Primary key:** column(s) that uniquely identify a row.

| Column | Type | Description |
|---|---|---|
| | | |
