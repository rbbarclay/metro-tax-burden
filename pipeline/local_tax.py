"""Local income tax module: which local taxes apply to each metro -> web/data/local_tax.json.

Plan 11.5 / 13.8 / build plan M5. The tax tables themselves are hand-entered
YAML (`kind: local_income_tax`, data/tax/<year>/local-*.yml), validated and
bundled by taxtables.py; web/calc.js computes the tax. This module only decides,
for each pilot metro and each state it spans (the state picker, plan 13.7),
which of those tables apply and with what weight:

  level: state   every resident of the state: weight 1, tier observed
  level: county  population share of each covered county among the metro's
                 counties in that state (Census Vintage 2025): tier estimated
  level: city    applies when the city is that state side's principal city:
                 weight 1, tier estimated, labeled "principal city rate; suburbs may differ"

A state side's principal city is the first city in the CBSA title that OMB's
List 2 places in that state (decided 2026-12-07): Philadelphia for PA,
Wilmington for DE, Camden for NJ; a side with no principal city (Philadelphia's
MD side) gets only state and county taxes. A side with no local tax shows
status "none_listed".

Usage:
  python pipeline/local_tax.py     # downloads List 2 into data/raw/census_delineation/ on first run
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

import metros
import sales_tax
import taxtables
from tiers import method_entry, tag

ROOT = Path(__file__).resolve().parents[1]
LIST2_URL = ("https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/"
             "2023/delineation-files/list2_2023.xlsx")
LIST2_PATH = ROOT / "data" / "raw" / "census_delineation" / "list2_2023.xlsx"
OUT_PATH = ROOT / "web" / "data" / "local_tax.json"
CENSUS_LICENSE = "U.S. government work (17 U.S.C. § 105); cite the U.S. Census Bureau and OMB"

METHODS = {
    "local_statewide": method_entry(
        "A local-income-type tax levied on every resident of the state; applies in full.",
        [{"source": "U.S. Census Bureau", "url": metros.DELINEATION_URL, "license": CENSUS_LICENSE}], "2023-07"),
    "local_county_population_share": method_entry(
        "County tax weighted by the county's share of the metro's population in that state (Census Vintage 2025 "
        "county estimates). The weighted amount approximates a typical resident's; the tax in a given county differs.",
        [{"source": "U.S. Census Bureau", "url": sales_tax.POP_URL, "license": sales_tax.CENSUS_LICENSE}], "2025"),
    "local_principal_city": method_entry(
        "City tax applied at the principal city's rate for the whole state side of the metro: principal city rate; "
        "suburbs may differ (plan 13.8). The principal city is the first city in the metro's title in that state "
        "(OMB List 2, July 2023).",
        [{"source": "U.S. Census Bureau", "url": LIST2_URL, "license": CENSUS_LICENSE}], "2023-07"),
}


def read_list2(path: Path) -> pd.DataFrame:
    """List 2 has two title rows above its header row, like List 1."""
    raw = pd.read_excel(path, header=None, dtype=str)
    header_row = next(i for i, v in raw[0].items() if str(v).strip() == "CBSA Code")
    df = raw.iloc[header_row + 1:].copy()
    df.columns = [str(c).strip() for c in raw.iloc[header_row]]
    return df[df["CBSA Code"].notna() & df["FIPS Place Code"].notna()]


def principal_cities(title: str, list2: pd.DataFrame, cbsa: str) -> dict:
    """{state: {"name", "place"}}: per state, the first title city that List 2 has in that state.
    'Louisville/Jefferson County' matches List 2's 'Louisville/Jefferson County metro government (balance)'."""
    rows = list2[list2["CBSA Code"] == cbsa]
    out: dict = {}
    for city in title.rsplit(", ", 1)[0].split("-"):
        for r in rows.itertuples():
            name = r[rows.columns.get_loc("Principal City Name") + 1]
            st = metros.STATE_FIPS[r[rows.columns.get_loc("FIPS State Code") + 1].strip().zfill(2)]
            if (name == city or name.startswith(city + " ")) and st not in out:
                out[st] = {"name": city, "place": r[rows.columns.get_loc("FIPS Place Code") + 1].strip().zfill(5)}
    return out


def local_tables(tables: dict) -> list[dict]:
    return [k["local_income_tax"] for k in tables.values() if "local_income_tax" in k]


def side(st: str, counties: list[str], principal: dict | None, tables: list[dict], state_pop: dict) -> dict:
    total = sum(state_pop[c]["population"] for c in counties)
    entries = []
    for t in sorted(tables, key=lambda t: t["jurisdiction"]):
        c = t["covers"]
        if c["state"] != st:
            continue
        if c["level"] == "state":
            weight = tag({"value": 1}, "observed", "local_statewide")
        elif c["level"] == "county":
            pop = sum(state_pop[f]["population"] for f in c["counties"] if f in counties)
            if not pop:
                continue
            weight = tag({"value": round(pop / total, 6)}, "estimated", "local_county_population_share")
        elif principal and c["place"] == principal["place"]:
            weight = tag({"value": 1}, "estimated", "local_principal_city")
        else:
            continue
        entries.append({"jurisdiction": t["jurisdiction"], "name": t["name"], "level": c["level"], "weight": weight})
    return {"principal_city": principal, "status": "listed" if entries else "none_listed", "jurisdictions": entries}


def build_metros(delineation: pd.DataFrame, list2: pd.DataFrame, tables: list[dict], pop: dict,
                 cbsas=sales_tax.PILOT) -> dict:
    out = {}
    for cbsa in cbsas:
        g = delineation[delineation["CBSA Code"] == cbsa]
        title = g["CBSA Title"].iloc[0]
        principals = principal_cities(title, list2, cbsa)
        states = {}
        for st in metros.title_states(title):
            st_fips = next(k for k, v in metros.STATE_FIPS.items() if v == st)
            counties = sorted(f.strip().zfill(3) for f in g[g["FIPS State Code"].str.strip().str.zfill(2) == st_fips]
                              ["FIPS County Code"])
            states[st] = side(st, counties, principals.get(st), tables, pop[st_fips])
        out[cbsa] = {"name": title, "states": states}
    return out


def build_output(metros_out: dict) -> dict:
    return {
        "source": "Local income tax tables in tax-2026.json; U.S. Census Bureau population estimates and OMB principal cities",
        "reference_period": "Tax year 2026; population July 1, 2025",
        "as_of": "2026-12-07",
        "attribution": "Sources: local and state tax agencies; U.S. Census Bureau",
        "methods": METHODS,
        "metros": metros_out,
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=OUT_PATH)
    args = p.parse_args(argv)

    bundle = taxtables.build_bundle()
    pop = sales_tax.read_population(sales_tax.download(sales_tax.POP_URL, sales_tax.POP_PATH).read_text(encoding="latin-1"))
    list2 = read_list2(sales_tax.download(LIST2_URL, LIST2_PATH))
    metros_out = build_metros(metros.read_delineation(sales_tax.DELINEATION_PATH), list2, local_tables(bundle["tables"]), pop)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build_output(metros_out), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for cbsa, m in metros_out.items():
        for st, s in m["states"].items():
            names = ", ".join(f"{j['name']} ({j['weight']['value']:g})" for j in s["jurisdictions"]) or "none listed"
            city = s["principal_city"]["name"] if s["principal_city"] else "-"
            print(f"{cbsa} {st} [{city}]: {names}")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
