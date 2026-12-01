"""Sales tax module: state and local rates weighted by population -> web/data/sales_tax.json.

Plan 11.4 / build plan M4: for each pilot metro and each state it spans (so the
state picker, plan 13.7, gets that side's rate), the combined state and local
general sales tax rate, averaged over the metro's counties in that state and
weighted by population. Within a county, each incorporated place gets its own
rate and the rest of the county (unincorporated) gets the county's rate, using
Census Vintage 2025 sub-county population estimates. The result is tier
"estimated" and labeled an approximation; where every part of a state side has
the same rate it is that rate, tier "observed". The site applies it only to
taxable spending the user enters (plan 13.6), in web/calc.js.

Rate sources:
  WA, TX, MO, KS  state revenue department rate files, downloaded (city-level rates)
  other states    data/sales/<year>/state-xx.yml, entered by hand: a statewide
                  `default`, `counties` by county FIPS, and `places` exceptions by
                  Census place FIPS (same {value, tier, method} values as the tax tables)

Only general rates are used. Special districts that cover part of a city or
county are left out: Texas emergency services and other special purpose
districts, Missouri community improvement and transportation development
districts, Kansas CIDs/TDDs/STAR bonds, Washington tribal and special areas.
Lower food rates (MO, KS) are not applied.

Places in the city-rate states are matched to the rate files by name (MO by
place FIPS). An unmatched place gets its county's rate and is listed under
`unmatched`; the build fails if unmatched places hold over 1% of a state side's
population.

Usage:
  python pipeline/sales_tax.py     # downloads missing files into data/raw/sales/ and data/raw/census_popest/
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import ssl
import sys
import urllib.request
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import certifi
import pandas as pd
import yaml

import metros
from tiers import check_methods, check_value, method_entry, tag

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
HAND_DIR = ROOT / "data" / "sales" / "2026"
DELINEATION_PATH = RAW_DIR / "census_delineation" / "list1_2023.xlsx"
OUT_PATH = ROOT / "web" / "data" / "sales_tax.json"

# The 10 pilot metros (docs/plans/v1-build.md).
PILOT = ["35620", "37980", "18140", "19820", "12580", "31140", "28140", "38900", "42660", "26420"]
MAX_UNMATCHED_SHARE = 0.01

POP_YEAR = 2025
POP_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/cities/totals/sub-est2025.csv"
POP_PATH = RAW_DIR / "census_popest" / "sub-est2025.csv"
POP_METHOD = "census_subcounty_pop_2025"
CENSUS_LICENSE = "U.S. government work (17 U.S.C. § 105); cite the U.S. Census Bureau"
RATE_LICENSE = "State publication; tax figures are facts of law, not copyrightable (owner decision 2026-12-01)"

FILES = {
    "WA": {"url": "https://dor.wa.gov/sites/default/files/2026-08/Rates_26Q4.zip", "path": "wa_Rates_26Q4.zip",
           "method": "wa_dor_rates_2026q4", "source": "Washington State Department of Revenue",
           "title": "Location codes and rate tables, Q4 2026 (Rates_26Q4.csv)", "as_of": "2026-10-01",
           "description": "Combined state and local sales tax rate by location code (city, or unincorporated county), "
                          "October 1 - December 31, 2026, Washington Department of Revenue."},
    "TX": {"url": "https://comptroller.texas.gov/taxes/sales/docs/city-rates.xlsx", "path": "tx_city-rates.xlsx",
           "method": "tx_comptroller_rates_2026q4", "source": "Texas Comptroller of Public Accounts",
           "title": "Local sales tax rates, city rate file (sheet Oct26)", "as_of": "2026-10-01",
           "description": "State 6.25% plus city, county and transit sales tax rates by city, October 2026, Texas "
                          "Comptroller. Unincorporated areas: the most common general rate of the county's "
                          "unincorporated communities in the file."},
    "MO": {"url": "https://dor.mo.gov/taxation/business/tax-types/sales-use/documents/dor-jurisdiction-total-rate-q4-2026.xlsx",
           "path": "mo_jurisdiction_total_q4_2026.xlsx", "method": "mo_dor_rates_2026q4",
           "source": "Missouri Department of Revenue", "title": "DOR Jurisdiction and Total Rate Database, Q4 2026",
           "as_of": "2026-10-01",
           "description": "Combined state and local sales tax rate by city and county (jurisdiction codes ending -000, "
                          "no special districts), Q4 2026, Missouri Department of Revenue. City names from the Q4 2026 "
                          "Tax Rates Breakdown report.",
           "names_url": "https://dor.mo.gov/taxation/business/tax-types/sales-use/documents/Q4-2026-Tax-Breakdown-Report.xlsx",
           "names_path": "mo_breakdown_q4_2026.xlsx", "names_title": "Q4 2026 Tax Rates Breakdown report (City sheet)"},
    "KS": {"url": "https://www.ksrevenue.gov/pdf/pub17001026.xlsx", "path": "ks_pub17001026.xlsx",
           "method": "ks_pub1700_2026q4", "source": "Kansas Department of Revenue",
           "title": "Publication 1700, sales tax jurisdiction codes and rates, effective October 1, 2026",
           "as_of": "2026-10-01",
           "description": "Combined state and local sales tax rate (non-food) by city and county, effective October 1, "
                          "2026, Kansas Department of Revenue Publication 1700 (special districts excluded)."},
}


@dataclass
class Rates:
    """One state's rate lookup. `place_level`: the source gives every city's rate,
    so a place it doesn't list is reported as unmatched."""
    method: str
    default: float | None = None
    county: dict = field(default_factory=dict)       # county FIPS -> rate
    balance: dict = field(default_factory=dict)      # county FIPS -> unincorporated rate, where not the county rate
    by_fips: dict = field(default_factory=dict)      # (county FIPS, place FIPS) -> rate
    by_name: dict = field(default_factory=dict)      # (county FIPS, place key) -> rate
    by_name_any: dict = field(default_factory=dict)  # place key -> rate, any county
    place_level: bool = False

    def county_rate(self, county: str):
        return self.county.get(county, self.default)

    def place_rate(self, county: str, place: str, name: str):
        r = self.by_fips.get((county, place))
        # 'Spring Valley Village city' is 'Spring Valley' in the Texas file
        for key in dict.fromkeys([place_key(name), place_key(name).removesuffix("village")]):
            r = r if r is not None else self.by_name.get((county, key), self.by_name_any.get(key))
        return r


# ---------- names ----------

def place_key(name: str) -> str:
    """'Houston city (pt.)' / 'HOUSTON' / 'Lee's Summit' -> 'houston' / 'leessummit'."""
    n = name.replace("(pt.)", "").strip()
    n = re.sub(r" (city|town|village|borough)$", "", n)
    return re.sub(r"[^a-z0-9]", "", n.lower())


def county_key(name: str) -> str:
    """'King County' / 'KING COUNTY RTA' / 'Harris' -> 'king' / 'king' / 'harris'."""
    return place_key(re.sub(r"(?i) county.*$", "", name.strip()))


# ---------- population ----------

def read_population(text: str) -> dict:
    """{state FIPS: {county FIPS: {"name", "population", "places": [(place FIPS, name, pop)]}}}.
    County totals are SUMLEV 050; incorporated places within a county are SUMLEV 157 (the
    'Balance of ... County' row, place 99990, is left out and computed as total minus places)."""
    df = pd.read_csv(io.StringIO(text), dtype=str)
    col = f"POPESTIMATE{POP_YEAR}"
    missing = {"SUMLEV", "STATE", "COUNTY", "PLACE", "NAME", col} - set(df.columns)
    if missing:
        raise ValueError(f"population file is missing expected columns: {sorted(missing)}")
    out: dict = {}
    for r in df[df.SUMLEV == "050"].itertuples():
        out.setdefault(r.STATE, {})[r.COUNTY] = {"name": r.NAME, "population": int(getattr(r, col)), "places": []}
    for r in df[(df.SUMLEV == "157") & (df.PLACE != "99990")].itertuples():
        out[r.STATE][r.COUNTY]["places"].append((r.PLACE, r.NAME, int(getattr(r, col))))
    return out


def counties_by_name(state_pop: dict) -> dict:
    return {county_key(c["name"]): fips for fips, c in state_pop.items()}


# ---------- rate files ----------

def read_wa(rows: list[dict], state_pop: dict) -> Rates:
    """Location codes CCxx: CC (01-39) is the county; CC00 is its unincorporated area. City names may
    carry '/COUNTY' or ' RTA' ('AUBURN/KING RTA'). Tribal and special areas don't match a Census place.
    Codes 40-42 are the parts of King, Pierce and Snohomish outside the Sound Transit district (RTA);
    they are left out, so a city or unincorporated area split by that boundary gets its main (RTA) rate."""
    by_county_name = counties_by_name(state_pop)
    rows = [r for r in rows if int(r["Code"][:2]) <= 39]
    prefix = {}
    for r in rows:
        if r["Code"].endswith("00"):
            prefix[r["Code"][:2]] = by_county_name[county_key(r["Name"])]
    rates = Rates(FILES["WA"]["method"], place_level=True)
    for r in rows:
        county, rate = prefix[r["Code"][:2]], float(r["Rate"])
        if r["Code"].endswith("00"):
            rates.county[county] = rate
            continue
        key = place_key(re.sub(r" RTA$", "", r["Name"].strip()).split("/")[0])
        for k in dict.fromkeys([key, key.removesuffix("city")]):  # 'SNOHOMISH CITY'
            if rates.by_name.get((county, k), rate) != rate:
                raise ValueError(f"WA: two rates for {r['Name']} in county {county}")
            rates.by_name[(county, k)] = rate
    return rates


def read_tx(df: pd.DataFrame, state_pop: dict) -> Rates:
    """One row per city x county x district combination. A place's rate is its row with the lowest
    special purpose district rate (zero where any part of it is in none; a countywide district such as
    Chambers County Health Services stays in), then the highest city rate. Unincorporated: the most
    common such rate among the county's unincorporated communities (no city tax) in the file."""
    df = df.rename(columns=lambda c: c.strip())
    df = df.apply(lambda s: s.str.strip())
    df = df[df.CountyName.notna() & ~df.CountyName.isin(["Error Tax", "Unspecified"])]  # placeholder rows
    for c in ("CityTax", "CountyTax", "SPDTax", "SPD2Tax", "SPD3Tax", "TotalTax"):
        df[c] = df[c].astype(float)
    df = df.assign(spd=df.SPDTax + df.SPD2Tax + df.SPD3Tax, key=df.CityName.map(place_key))
    base = df.sort_values(["spd", "CityTax", "TotalTax"], ascending=[False, True, True]) \
        .groupby(["key", "CountyName"]).tail(1)
    by_county_name = counties_by_name(state_pop)
    cities = set(df[df.CityTax > 0].key)
    rates = Rates(FILES["TX"]["method"], place_level=True)
    for row in base.itertuples():
        county = by_county_name[county_key(row.CountyName)]
        rates.by_name[(county, row.key)] = row.TotalTax
        rates.county.setdefault(county, 0.0625 + row.CountyTax)
    for county_name, g in base[(base.CityTax == 0) & ~base.key.isin(cities)].groupby("CountyName"):
        counts = Counter(g.TotalTax)
        top = max(counts.values())
        rates.balance[by_county_name[county_key(county_name)]] = min(t for t, n in counts.items() if n == top)
    return rates


def read_mo(df: pd.DataFrame, city_names: dict) -> Rates:
    """Jurisdiction code PPPPP-CCC-NNN: DOR city code (00000 = unincorporated), county FIPS, and a
    district combination; -000 is the jurisdiction with no special district. `Sales` is the combined rate.
    A city or county with no -000 code (every part of it is in some district, e.g. Grain Valley) gets
    its lowest rate. DOR city codes are mostly, not always, Census place FIPS (Lee's Summit is 41330,
    Census 41348), so places match by name (`city_names`: DOR code -> name), then by code."""
    base: dict = {}
    for code, sales in zip(df["Jurisdiction Code"].str.strip(), df["Sales"].astype(float)):
        place, county, combo = code.split("-")
        key = (place, county)
        if combo == "000" or (key not in base or base[key][0] != "000") and sales < base.get(key, ("", 1))[1]:
            base[key] = (combo, sales)
    rates = Rates(FILES["MO"]["method"], place_level=True)
    for (place, county), (_, sales) in base.items():
        if place == "00000":
            rates.county[county] = sales
        else:
            rates.by_fips[(county, place)] = sales
            if place in city_names:
                rates.by_name[(county, place_key(city_names[place]))] = sales
    return rates


def read_mo_city_names(df: pd.DataFrame) -> dict:
    """Breakdown report, City sheet: column 0 is the DOR city code, column 1 its name."""
    rows = df[df[0].astype(str).str.fullmatch(r"\d{5}") & df[1].notna()]
    return dict(zip(rows[0], rows[1].str.strip()))


def read_ks(df: pd.DataFrame, state_pop: dict) -> Rates:
    """Publication 1700 rows: 'Johnson County' (unincorporated), 'Olathe', or 'Bonner Springs
    (Johnson County)' for a city in several counties. Rows flagged 'Special Districts' are left out."""
    name_col, rate_col = df.columns[0], "Total Tax Rate Non Food"
    df = df[df[name_col].notna() & df["Special Districts"].isna()]
    by_county_name = counties_by_name(state_pop)
    rates = Rates(FILES["KS"]["method"], place_level=True)
    for name, rate in zip(df[name_col].str.strip(), df[rate_col].astype(float)):
        if m := re.fullmatch(r"(.+) \((.+) County\)", name):
            rates.by_name[(by_county_name[county_key(m[2])], place_key(m[1]))] = rate
        elif name.endswith(" County") and county_key(name) in by_county_name:
            rates.county[by_county_name[county_key(name)]] = rate
        else:
            rates.by_name_any[place_key(name)] = rate
    return rates


def check_hand(label: str, table: dict) -> list[str]:
    methods = table.get("methods", {})
    errors = check_methods(label, methods)
    values = ([("default", table["default"])] if "default" in table else []) + \
        [(f"county {k}", v) for k, v in table.get("counties", {}).items()] + \
        [(f"place {p.get('county')}/{p.get('place')}", p) for p in table.get("places", [])]
    for where, v in values:
        errors += check_value(f"{label} {where}", v, methods)
        if not isinstance(v.get("value"), (int, float)) or not 0 <= v["value"] < 0.2:
            errors.append(f"{label} {where}: rate {v.get('value')!r} not a fraction between 0 and 0.2")
    return errors


def read_hand(table: dict) -> Rates:
    method = next(iter(table["methods"]))
    rates = Rates(method, default=table["default"]["value"] if "default" in table else None)
    rates.county = {k: v["value"] for k, v in table.get("counties", {}).items()}
    rates.by_fips = {(p["county"], p["place"]): p["value"] for p in table.get("places", [])}
    return rates


# ---------- weighting ----------

def weigh(rates: Rates, counties: list[str], state_pop: dict) -> dict:
    """Population-weighted rate over `counties` (FIPS), with a per-county breakdown."""
    parts, breakdown, unmatched = [], [], []
    for county in counties:
        c = state_pop[county]
        base = rates.county_rate(county)
        if base is None:
            raise ValueError(f"no sales tax rate for {c['name']} ({county})")
        county_parts = []
        for place, name, pop in c["places"]:
            rate = rates.place_rate(county, place, name)
            if rate is None:
                rate = base
                if rates.place_level and pop > 0:
                    unmatched.append({"county": county, "place": place, "name": name, "population": pop})
            county_parts.append((pop, rate))
        county_parts.append((c["population"] - sum(p for p, _ in county_parts), rates.balance.get(county, base)))
        parts += county_parts
        breakdown.append({"fips": county, "name": c["name"], "population": c["population"],
                          "rate": round(sum(p * r for p, r in county_parts) / c["population"], 6)})
    total = sum(p for p, _ in parts)
    lost = sum(u["population"] for u in unmatched)
    if lost > MAX_UNMATCHED_SHARE * total:
        raise ValueError(f"unmatched places hold {lost / total:.1%} of the population: "
                         + ", ".join(u["name"] for u in unmatched))
    distinct = {round(r, 6) for p, r in parts if p > 0}
    return {"rate": round(sum(p * r for p, r in parts) / total, 6), "uniform": len(distinct) == 1,
            "population": total, "counties": breakdown, "unmatched": unmatched}


def build_metros(delineation: pd.DataFrame, rates_by_state: dict, pop: dict, cbsas=PILOT) -> dict:
    out = {}
    for cbsa in cbsas:
        g = delineation[delineation["CBSA Code"] == cbsa]
        entry = {"name": g["CBSA Title"].iloc[0], "states": {}}
        for st in metros.title_states(entry["name"]):
            st_fips = next(k for k, v in metros.STATE_FIPS.items() if v == st)
            counties = sorted(f.strip().zfill(3) for f in g[g["FIPS State Code"].str.strip().str.zfill(2) == st_fips]
                              ["FIPS County Code"])
            rates = rates_by_state[st]
            w = weigh(rates, counties, pop[st_fips])
            uniform = w.pop("uniform")
            w["rate"] = (tag({"value": w["rate"]}, "observed", rates.method) if uniform
                         else tag({"value": w["rate"]}, "estimated", f"sales_weighted_{st.lower()}"))
            entry["states"][st] = w
        out[cbsa] = entry
    return out


def build_methods(hand: dict, file_states: list[str], states_weighted: set[str]) -> dict:
    methods = {POP_METHOD: method_entry(
        f"Census Vintage {POP_YEAR} population estimates: incorporated places within each county and county totals "
        "(the remainder is the unincorporated balance), used as weights.",
        [{"source": "U.S. Census Bureau", "url": POP_URL, "table": "SUB-EST2025", "license": CENSUS_LICENSE}],
        str(POP_YEAR))}
    sources = {}
    for st in file_states:
        f = FILES[st]
        inputs = [{"source": f["source"], "title": f["title"], "url": f["url"], "license": RATE_LICENSE}]
        if "names_url" in f:
            inputs.append({"source": f["source"], "title": f["names_title"], "url": f["names_url"], "license": RATE_LICENSE})
        methods[f["method"]] = method_entry(f["description"], inputs, f["as_of"])
        sources[st] = inputs
    for st, table in hand.items():
        methods.update(table["methods"])
        sources[st] = [i for m in table["methods"].values() for i in m["inputs"]]
    for st in sorted(states_weighted):
        methods[f"sales_weighted_{st.lower()}"] = method_entry(
            f"Approximate combined sales tax rate for the metro's {st} counties: each city's general rate and each "
            "county's unincorporated rate, weighted by population. Special districts and lower food rates are not "
            "included; the rate at a given address may differ.",
            sources[st] + methods[POP_METHOD]["inputs"], max(m["as_of"] for k, m in methods.items()
                                                             if k != POP_METHOD and any(i in sources[st] for i in m["inputs"])))
    return methods


def build_output(metros_out: dict, methods: dict) -> dict:
    return {
        "source": "State revenue department sales tax rates; U.S. Census Bureau population estimates",
        "reference_period": "Rates in effect for Q4 2026 where published; population July 1, 2025",
        "as_of": "2026-10-01",
        "attribution": "Sources: state revenue departments; U.S. Census Bureau",
        "methods": methods,
        "metros": metros_out,
    }


# ---------- fetching ----------

def download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": "metro-tax-burden/0.1"})
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(req, timeout=180, context=ctx) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def load_file_rates(st: str, path: Path, state_pop: dict) -> Rates:
    if st == "WA":
        with zipfile.ZipFile(path) as z:
            text = z.read(z.namelist()[0]).decode("utf-8-sig")
        return read_wa(list(csv.DictReader(io.StringIO(text))), state_pop)
    if st == "TX":
        return read_tx(pd.read_excel(path, dtype=str), state_pop)
    if st == "MO":
        names = download(FILES["MO"]["names_url"], RAW_DIR / "sales" / FILES["MO"]["names_path"])
        return read_mo(pd.read_excel(path, dtype=str),
                       read_mo_city_names(pd.read_excel(names, sheet_name="City", header=None, dtype=str)))
    return read_ks(pd.read_excel(path, sheet_name="Sales Tax Rates", header=1, dtype=str), state_pop)


# ---------- entry point ----------

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--out", type=Path, default=OUT_PATH)
    args = p.parse_args(argv)

    pop = read_population(download(POP_URL, POP_PATH).read_text(encoding="latin-1"))
    fips_of = {v: k for k, v in metros.STATE_FIPS.items()}
    hand, errors = {}, []
    for path in sorted(HAND_DIR.glob("state-*.yml")):
        table = yaml.safe_load(path.read_text(encoding="utf-8"))
        errors += check_hand(path.name, table)
        hand[table["jurisdiction"].split(":")[1]] = table
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    rates = {st: read_hand(t) for st, t in hand.items()}
    for st, f in FILES.items():
        rates[st] = load_file_rates(st, download(f["url"], RAW_DIR / "sales" / f["path"]), pop[fips_of[st]])

    metros_out = build_metros(metros.read_delineation(DELINEATION_PATH), rates, pop)
    weighted = {st for m in metros_out.values() for st, s in m["states"].items() if s["rate"]["tier"] == "estimated"}
    methods = build_methods(hand, list(FILES), weighted)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build_output(metros_out, methods), indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    for cbsa, m in metros_out.items():
        sides = ", ".join(f"{st} {s['rate']['value']:.4%}" + (f" ({len(s['unmatched'])} unmatched)" if s["unmatched"] else "")
                          for st, s in m["states"].items())
        print(f"{cbsa} {m['name']}: {sides}")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
