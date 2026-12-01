"""Property tax module: Census ACS 1-year taxes paid and home value by metro -> web/data/property_tax.json.

Plan 11.3 / build plan M3: each metro's effective property tax rate is
  B25103_E001 (median real estate taxes paid, owner-occupied units)
  ÷ B25077_E001 (median value, owner-occupied units).
The inputs are tier "observed"; the rate is "estimated" (a ratio of two medians,
not the median of each home's rate). The site applies it to the home value
(metro median by default) in web/calc.js; renters pay $0 (plan 13.5).

Reads the keyless ACS table-based summary files, as time-to-afford's rent.py and
owner.py do; the parsing helpers below are copied from rent.py. Only
metropolitan statistical areas are kept.

Special values are never filled in, and a rate is only computed from two "ok" inputs:
  negative jam values         -> null, status "missing"
  the table's top code        -> null, status "top_coded"
    B25103: 10001   = "$10,000 or more" (2025: New York, San Jose)
    B25077: 2000001 = "$2,000,000 or more"
One exception, decided 2026-12-01: when taxes paid are top-coded and the home value
is "ok", the rate is $10,000 ÷ home value with status "lower_bound" and its own
method, so the site can show it as "at least".

Usage:
  python pipeline/property_tax.py                 # download the 2025 files into data/raw/acs/
  python pipeline/property_tax.py --taxes-file B25103.dat --value-file B25077.dat --geos-file Geos.txt
"""

from __future__ import annotations

import argparse
import json
import ssl
import sys
import urllib.request
from pathlib import Path

import certifi

from tiers import method_entry, tag

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "acs"
OUT_PATH = ROOT / "web" / "data" / "property_tax.json"

YEAR = 2025  # ACS 1-year vintage paired with tax year 2026 (plan 13.4)
BASE = "https://www2.census.gov/programs-surveys/acs/summary_file/{y}/table-based-SF"
TABLE_URL = BASE + "/data/1YRData/acsdt1y{y}-{t}.dat"
GEOS_URL = BASE + "/documentation/Geos{y}1YR.txt"
LICENSE = "U.S. government work (17 U.S.C. § 105); cite the U.S. Census Bureau"

METRO_PREFIX = "310M"          # summary level 310 = metro/micro statistical area
METRO_SUFFIX = " Metro Area"   # distinguishes metro from micro in the Geos NAME

MEASURES = {
    "taxes_paid": {
        "table": "b25103", "est": "B25103_E001", "moe": "B25103_M001", "top_code": 10001,
        "method": "acs_taxes_paid",
        "description": "Census ACS 1-year median real estate taxes paid by owner-occupied housing units, for the metro",
    },
    "home_value": {
        "table": "b25077", "est": "B25077_E001", "moe": "B25077_M001", "top_code": 2000001,
        "method": "acs_home_value",
        "description": "Census ACS 1-year median value of owner-occupied housing units, for the metro",
    },
}
RATE_METHOD = "acs_effective_rate"
LOWER_BOUND_METHOD = "acs_effective_rate_lower_bound"
TAXES_FLOOR = 10000  # B25103's top code stands for "$10,000 or more"


# ---------- parsing (copied from time-to-afford pipeline/rent.py) ----------

def _to_int(raw: str | None):
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        return None


def parse_estimate(est: str | None, moe: str | None, top_code: int) -> dict:
    """Convert an ACS estimate/MOE pair into {"value", "moe", "status"}."""
    e, m = _to_int(est), _to_int(moe)
    moe_val = m if m is not None and m >= 0 else None
    if e is None or e < 0:
        return {"value": None, "moe": None, "status": "missing"}
    if e == top_code:
        return {"value": None, "moe": None, "status": "top_coded"}
    return {"value": e, "moe": moe_val, "status": "ok"}


def read_pipe(lines) -> list[dict]:
    """Parse pipe-delimited text (header row first) into dicts."""
    it = iter(lines)
    header = next(it).rstrip("\r\n").split("|")
    return [dict(zip(header, ln.rstrip("\r\n").split("|"))) for ln in it if ln.strip()]


def read_text_lines(path: Path) -> list[str]:
    """Census files are UTF-8; fall back to Latin-1 for older vintages."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return raw.decode("latin-1").splitlines()


def metro_names(geo_rows: list[dict]) -> dict:
    """{cbsa: name} for metropolitan (not micropolitan) areas."""
    out = {}
    for r in geo_rows:
        gid, name = r.get("GEO_ID", ""), r.get("NAME", "")
        if gid.startswith(METRO_PREFIX) and name.endswith(METRO_SUFFIX):
            out[gid[-5:]] = name[: -len(METRO_SUFFIX)]
    return out


# ---------- building ----------

def effective_rate(taxes: dict, value: dict) -> dict:
    """Taxes paid ÷ home value when both are "ok"; a lower bound when only taxes paid are
    top-coded; otherwise null with the first non-ok status."""
    if value["status"] == "ok" and value["value"] > 0:
        if taxes["status"] == "ok":
            return {"value": round(taxes["value"] / value["value"], 6), "status": "ok"}
        if taxes["status"] == "top_coded":
            return {"value": round(TAXES_FLOOR / value["value"], 6), "status": "lower_bound"}
    status = taxes["status"] if taxes["status"] != "ok" else value["status"]
    return {"value": None, "status": status}


def extract_metros(rows_by_measure: dict[str, list[dict]], names: dict) -> dict:
    """rows_by_measure: {measure key: parsed rows of that measure's table}."""
    metros: dict[str, dict] = {}
    for key, spec in MEASURES.items():
        rows = rows_by_measure[key]
        if rows and (missing := {spec["est"], spec["moe"], "GEO_ID"} - set(rows[0])):
            raise ValueError(f"ACS {spec['table'].upper()} is missing expected columns: {sorted(missing)}")
        for r in rows:
            gid, code = r["GEO_ID"], r["GEO_ID"][-5:]
            if not gid.startswith(METRO_PREFIX) or code not in names:
                continue
            value = parse_estimate(r.get(spec["est"]), r.get(spec["moe"]), spec["top_code"])
            metros.setdefault(code, {"name": names[code]})[key] = tag(value, "observed", spec["method"])
    for entry in metros.values():
        # A metro absent from one table is missing there, not dropped or filled in.
        for key, spec in MEASURES.items():
            entry.setdefault(key, tag({"value": None, "moe": None, "status": "missing"}, "observed", spec["method"]))
        rate = effective_rate(entry["taxes_paid"], entry["home_value"])
        entry["rate"] = tag(rate, "estimated", LOWER_BOUND_METHOD if rate["status"] == "lower_bound" else RATE_METHOD)
    return dict(sorted(metros.items()))


def build_methods(year: int) -> dict:
    methods = {
        spec["method"]: method_entry(
            spec["description"],
            [{"source": "U.S. Census Bureau", "url": TABLE_URL.format(y=year, t=spec["table"]),
              "table": spec["table"].upper(), "estimate": spec["est"], "license": LICENSE}],
            str(year))
        for spec in MEASURES.values()
    }
    methods[RATE_METHOD] = method_entry(
        "Effective property tax rate: median real estate taxes paid ÷ median home value, owner-occupied units, "
        "for the metro. A ratio of two medians, so it approximates a typical owner's rate; local rates vary "
        "within a metro.",
        [{"source": "U.S. Census Bureau", "url": TABLE_URL.format(y=year, t=spec["table"]),
          "table": spec["table"].upper(), "estimate": spec["est"], "license": LICENSE} for spec in MEASURES.values()],
        str(year))
    methods[LOWER_BOUND_METHOD] = method_entry(
        "Lower bound on the effective property tax rate: the Census reports this metro's median real estate taxes "
        "paid only as \"$10,000 or more\", so the rate is at least $10,000 ÷ median home value. The actual rate is "
        "higher by an unknown amount; show it as \"at least\".",
        [{"source": "U.S. Census Bureau", "url": TABLE_URL.format(y=year, t=spec["table"]),
          "table": spec["table"].upper(), "estimate": spec["est"], "license": LICENSE} for spec in MEASURES.values()],
        str(year))
    return methods


def build_output(metros: dict, year: int) -> dict:
    return {
        "source": "U.S. Census Bureau, American Community Survey (ACS) 1-year estimates, tables B25103 and B25077",
        "reference_period": f"{year} (ACS 1-year)",
        "as_of": str(year),
        "attribution": "Source: U.S. Census Bureau, American Community Survey",
        "methods": build_methods(year),
        "metros": metros,
    }


# ---------- fetching ----------

def download(url: str, dest: Path) -> Path:
    if dest.exists():
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": "metro-tax-burden/0.1"})
    ctx = ssl.create_default_context(cafile=certifi.where())
    with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
        data = resp.read()
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return dest


def download_year(year: int) -> dict[str, Path]:
    paths = {k: download(TABLE_URL.format(y=year, t=s["table"]), RAW_DIR / f"acsdt1y{year}-{s['table']}.dat")
             for k, s in MEASURES.items()}
    paths["geos"] = download(GEOS_URL.format(y=year), RAW_DIR / f"Geos{year}1YR.txt")
    return paths


# ---------- entry point ----------

def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--taxes-file", type=Path, help="local acsdt1yYYYY-b25103.dat")
    p.add_argument("--value-file", type=Path, help="local acsdt1yYYYY-b25077.dat")
    p.add_argument("--geos-file", type=Path, help="local GeosYYYY1YR.txt")
    p.add_argument("--out", type=Path, default=OUT_PATH)
    args = p.parse_args(argv)

    local = [args.taxes_file, args.value_file, args.geos_file]
    if any(local) and not all(local):
        p.error("--taxes-file, --value-file and --geos-file must be given together")
    paths = ({"taxes_paid": args.taxes_file, "home_value": args.value_file, "geos": args.geos_file}
             if all(local) else download_year(YEAR))

    names = metro_names(read_pipe(read_text_lines(paths["geos"])))
    metros = extract_metros({k: read_pipe(read_text_lines(paths[k])) for k in MEASURES}, names)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(build_output(metros, YEAR), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")

    counts: dict[str, int] = {}
    for m in metros.values():
        counts[m["rate"]["status"]] = counts.get(m["rate"]["status"], 0) + 1
    print(f"Wrote {len(metros)} metros (ACS {YEAR} 1-year) to {args.out}; rate status counts: {counts}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
