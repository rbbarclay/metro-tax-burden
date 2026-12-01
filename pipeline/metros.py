"""Metro module: OMB delineation + OEWS median wage -> web/data/metros.json.

For each metropolitan statistical area: its name, the states its counties are
in, the default state (plan 13.7), and its OEWS median hourly wage for the wage
fallback (plan 13.2).

The default state is the first state in the OMB title. OMB names a CBSA after
its principal cities and lists the states in the order of those cities, so the
first state is the first principal city's state ("Philadelphia-Camden-
Wilmington, PA-NJ-DE-MD" -> PA). The states list follows the title order.

Inputs:
  Census Bureau, List 1 delineation file, July 2023 (OMB Bulletin 23-01), U.S. government work
  data/wages.json, written by pipeline/wages.py

Usage:
  python pipeline/metros.py                   # download List 1 into data/raw/census_delineation/
  python pipeline/metros.py --file PATH       # use an already-downloaded list1_2023.xlsx
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import urllib.request
from pathlib import Path

import certifi
import pandas as pd

from tiers import method_entry

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "census_delineation"
WAGES_PATH = ROOT / "data" / "wages.json"
OUT_PATH = ROOT / "web" / "data" / "metros.json"

DELINEATION_URL = ("https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/"
                   "2023/delineation-files/list1_2023.xlsx")
DELINEATION_LICENSE = "U.S. government work (17 U.S.C. § 105); cite the U.S. Census Bureau and OMB"
METRO = "Metropolitan Statistical Area"
COLUMNS = ("CBSA Code", "CBSA Title", "Metropolitan/Micropolitan Statistical Area", "FIPS State Code")

STATE_FIPS = {
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO", "09": "CT", "10": "DE",
    "11": "DC", "12": "FL", "13": "GA", "15": "HI", "16": "ID", "17": "IL", "18": "IN", "19": "IA",
    "20": "KS", "21": "KY", "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH", "34": "NJ", "35": "NM",
    "36": "NY", "37": "NC", "38": "ND", "39": "OH", "40": "OK", "41": "OR", "42": "PA", "44": "RI",
    "45": "SC", "46": "SD", "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY", "72": "PR",
}


# ---------- parsing ----------

def read_delineation(path: Path) -> pd.DataFrame:
    """List 1 has two title rows above its header row; find the header by its first cell."""
    raw = pd.read_excel(path, header=None, dtype=str)
    header_row = next(i for i, v in raw[0].items() if str(v).strip() == "CBSA Code")
    df = raw.iloc[header_row + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[header_row]]
    missing = set(COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"delineation file is missing expected columns: {sorted(missing)}")
    return df[df["CBSA Code"].notna() & df["FIPS State Code"].notna()]


def title_states(title: str) -> list[str]:
    """'New York-Newark-Jersey City, NY-NJ' -> ['NY', 'NJ']."""
    return title.rsplit(", ", 1)[1].split("-")


def extract_metros(df: pd.DataFrame) -> dict:
    """{cbsa: {"name", "states", "default_state"}} for metropolitan statistical areas."""
    metros = {}
    rows = df[df["Metropolitan/Micropolitan Statistical Area"].str.strip() == METRO]
    for code, group in rows.groupby("CBSA Code"):
        name = group["CBSA Title"].iloc[0].strip()
        county_states = {STATE_FIPS[f.strip().zfill(2)] for f in group["FIPS State Code"]}
        states = title_states(name)
        if set(states) != county_states:
            raise ValueError(f"{code} {name}: title states {states} differ from county states {sorted(county_states)}")
        metros[str(code).strip().zfill(5)] = {"name": name, "states": states, "default_state": states[0]}
    return dict(sorted(metros.items()))


def add_wages(metros: dict, wages: dict) -> dict:
    """Attach each metro's OEWS median hourly wage; a metro OEWS lacks gets a missing value."""
    out = {}
    for code, m in metros.items():
        w = wages["metros"].get(code)
        median = w["hourly_median"] if w else {"value": None, "status": "missing",
                                               "tier": "observed", "method": "oews_hourly_median"}
        out[code] = {**m, "median_hourly_wage": median}
    return out


def build_output(metros: dict, wages: dict) -> dict:
    return {
        "basis": "Metropolitan statistical areas, OMB July 2023 delineations",
        "wage_reference_period": wages["reference_period"],
        "attribution": "Sources: U.S. Census Bureau (OMB delineations); U.S. Bureau of Labor Statistics, OEWS",
        "methods": {
            "omb_2023_delineation": method_entry(
                "Metro names, states and default state (first state in the OMB title, the first principal city's state)",
                [{"source": "U.S. Census Bureau", "url": DELINEATION_URL, "table": "List 1", "license": DELINEATION_LICENSE}],
                "2023-07"),
            "oews_hourly_median": wages["methods"]["oews_hourly_median"],
        },
        "metros": metros,
    }


# ---------- fetching ----------

def download(dest_dir: Path = RAW_DIR) -> Path:
    """Download List 1 into data/raw/census_delineation/ (skipped if already present)."""
    dest = dest_dir / "list1_2023.xlsx"
    if dest.exists():
        return dest
    req = urllib.request.Request(DELINEATION_URL, headers={"User-Agent": "metro-tax-burden/0.1"})
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
        data = resp.read()
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


# ---------- entry point ----------

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--file", type=Path, help="local list1_2023.xlsx")
    p.add_argument("--wages", type=Path, default=WAGES_PATH)
    p.add_argument("--out", type=Path, default=OUT_PATH)
    args = p.parse_args(argv)

    wages = json.loads(args.wages.read_text())
    metros = add_wages(extract_metros(read_delineation(args.file or download())), wages)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build_output(metros, wages), indent=1) + "\n")

    multi = sum(len(m["states"]) > 1 for m in metros.values())
    no_wage = sum(m["median_hourly_wage"]["value"] is None for m in metros.values())
    print(f"Wrote {len(metros)} metros to {args.out}; {multi} span more than one state; {no_wage} lack a median wage")
    return 0


if __name__ == "__main__":
    sys.exit(main())
