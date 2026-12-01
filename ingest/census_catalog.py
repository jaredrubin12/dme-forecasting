"""Find ACS 5-year releases and the B01001 (sex by age) variables via the Census API catalog."""
import re

from common import get_with_retry

CATALOG_URL = "https://api.census.gov/data.json"
AGE_TABLE = "B01001"     # Sex by Age, total population
AGE_65_PLUS = re.compile(r"!!(65 and 66|67 to 69|70 to 74|75 to 79|80 to 84|85) years")


def list_acs5_vintages() -> dict[int, str]:
    """Return {vintage year: API endpoint} for every ACS 5-year Detailed Tables release, oldest first."""
    datasets = get_with_retry(CATALOG_URL).json()["dataset"]
    endpoints = {
        d["c_vintage"]: d["distribution"][0]["accessURL"]
        for d in datasets
        if d.get("c_dataset") == ["acs", "acs5"]
    }
    return dict(sorted(endpoints.items()))


def age_variables(endpoint: str) -> dict[str, str]:
    """Return {variable name: label} for the B01001 estimate cells, e.g. B01001_020E: Estimate!!Total:!!Male:!!65 and 66 years."""
    variables = get_with_retry(f"{endpoint}/groups/{AGE_TABLE}.json").json()["variables"]
    return {name: v["label"] for name, v in sorted(variables.items()) if name.endswith("E")}


def age_65_plus_variables(endpoint: str) -> list[str]:
    """The estimate cells that make up the 65+ population: 6 age bands x 2 sexes."""
    return [name for name, label in age_variables(endpoint).items() if AGE_65_PLUS.search(label)]


if __name__ == "__main__":
    vintages = list_acs5_vintages()
    print(f"ACS 5-year releases: {min(vintages)}-{max(vintages)}\n")
    for year in range(2014, max(vintages) + 1):
        cells = age_65_plus_variables(vintages[year])
        print(f"{year}  {len(cells)} cells 65+: {cells[0]} .. {cells[-1]}")
    print("\nLatest release, 65+ cells and labels:")
    labels = age_variables(vintages[max(vintages)])
    for name in age_65_plus_variables(vintages[max(vintages)]):
        print(f"  {name}  {labels[name]}")
