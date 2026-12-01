from pathlib import Path

import pandas as pd
import pytest
import yaml

import sales_tax as st

ROOT = Path(__file__).resolve().parents[2]

POP_CSV = """SUMLEV,STATE,COUNTY,PLACE,COUSUB,CONCIT,PRIMGEO_FLAG,FUNCSTAT,NAME,STNAME,POPESTIMATE2025
050,53,033,00000,00000,00000,0,A,King County,Washington,1000
157,53,033,63000,00000,00000,0,A,Seattle city,Washington,600
157,53,033,03180,00000,00000,0,A,Auburn city (pt.),Washington,100
157,53,033,99990,00000,00000,0,A,Balance of King County,Washington,300
061,53,033,00000,11111,00000,0,A,Some CCD,Washington,1000
050,53,061,00000,00000,00000,0,A,Snohomish County,Washington,500
157,53,061,65170,00000,00000,0,A,Snohomish city,Washington,50
157,53,061,03180,00000,00000,0,A,Auburn city (pt.),Washington,0
"""


@pytest.fixture
def wa_pop():
    return st.read_population(POP_CSV)["53"]


@pytest.mark.parametrize("name, key", [
    ("Houston city (pt.)", "houston"), ("HOUSTON", "houston"), ("Lee's Summit city", "leessummit"),
    ("Kansas City city", "kansascity"), ("Grain Valley town", "grainvalley"),
])
def test_place_key(name, key):
    assert st.place_key(name) == key


def test_read_population_keeps_counties_and_places(wa_pop):
    assert wa_pop["033"]["population"] == 1000
    assert wa_pop["033"]["places"] == [("63000", "Seattle city", 600), ("03180", "Auburn city (pt.)", 100)]


WA_ROWS = [  # Name, Code, Rate as in Rates_26Q4.csv
    {"Name": "KING COUNTY RTA", "Code": "1700", "Rate": "0.103"},
    {"Name": "AUBURN/KING RTA", "Code": "1702", "Rate": "0.105"},
    {"Name": "SEATTLE", "Code": "1726", "Rate": "0.1055"},
    {"Name": "SNOHOMISH COUNTY RTA", "Code": "3100", "Rate": "0.093"},
    {"Name": "SNOHOMISH CITY", "Code": "3115", "Rate": "0.093"},
    {"Name": "KING COUNTY NON-RTA", "Code": "4000", "Rate": "0.089"},   # left out
    {"Name": "AUBURN/KING NON-RTA", "Code": "4002", "Rate": "0.091"},   # left out
]


def test_read_wa_cities_counties_and_non_rta_left_out(wa_pop):
    rates = st.read_wa(WA_ROWS, wa_pop)
    assert rates.county == {"033": 0.103, "061": 0.093}
    assert rates.place_rate("033", "03180", "Auburn city (pt.)") == 0.105
    assert rates.place_rate("061", "65170", "Snohomish city") == 0.093
    assert rates.place_level


def test_weigh_places_and_unincorporated_balance(wa_pop):
    rates = st.read_wa(WA_ROWS, wa_pop)
    w = st.weigh(rates, ["033"], wa_pop)
    # Seattle 600 at 10.55%, Auburn 100 at 10.5%, balance 300 at the county's 10.3%
    expected = (600 * 0.1055 + 100 * 0.105 + 300 * 0.103) / 1000
    assert w["rate"] == round(expected, 6)
    assert w["counties"] == [{"fips": "033", "name": "King County", "population": 1000, "rate": round(expected, 6)}]
    assert w["unmatched"] == [] and not w["uniform"]


def test_weigh_unmatched_place_uses_county_rate_and_fails_over_one_percent(wa_pop):
    rates = st.read_wa([r for r in WA_ROWS if r["Name"] != "SEATTLE"], wa_pop)
    with pytest.raises(ValueError, match="unmatched places hold 60.0%"):
        st.weigh(rates, ["033"], wa_pop)


def test_weigh_missing_county_rate_fails(wa_pop):
    with pytest.raises(ValueError, match="no sales tax rate for King County"):
        st.weigh(st.Rates("m", county={}), ["033"], wa_pop)


def test_read_tx_lowest_district_row_and_unincorporated_mode():
    pop = st.read_population(POP_CSV.replace("King", "Harris").replace("Snohomish", "Chambers"))["53"]
    cols = ["CityName", "CountyName", "CityTax", "CountyTax", " SPDTax", "SPD2Tax", "SPD3Tax", " TotalTax "]
    rows = [
        ["Seattle", "Harris", "0.01", "0", "0", "0", "0", "0.0825"],      # no district: the base row
        ["Seattle", "Harris", "0.01", "0", "0.01", "0", "0", "0.0825"],
        ["Alief", "Harris", "0", "0", "0", "0", "0", "0.0725"],           # unincorporated communities
        ["Bammel", "Harris", "0", "0", "0", "0", "0", "0.0725"],
        ["Crosby", "Harris", "0", "0", "0.01", "0", "0", "0.0825"],
        ["Anahuac", "Chambers", "0.01", "0", "0.005", "0", "0", "0.0825"],  # countywide district kept
        ["Unspecified", "Unspecified", "0", "0", "0", "0", "0", "0.0775"],
    ]
    rates = st.read_tx(pd.DataFrame(rows, columns=cols, dtype=str), pop)
    assert rates.place_rate("033", "63000", "Seattle city") == 0.0825
    assert rates.balance["033"] == 0.0725
    assert rates.by_name[("061", "anahuac")] == 0.0825
    assert rates.county["033"] == 0.0625


def test_read_mo_base_code_lowest_fallback_and_names():
    df = pd.DataFrame({"Jurisdiction Code": ["00000-095-000", "00000-095-001", "41330-095-000", "41330-095-003",
                                             "28090-095-001", "28090-095-002"],
                       "Sales": ["0.05725", "0.06725", "0.08475", "0.09475", "0.09225", "0.08725"]})
    rates = st.read_mo(df, {"41330": "LEE'S SUMMIT", "28090": "GRAIN VALLEY"})
    assert rates.county == {"095": 0.05725}
    assert rates.place_rate("095", "41348", "Lee's Summit city (pt.)") == 0.08475  # Census code differs: by name
    assert rates.place_rate("095", "28090", "Grain Valley city") == 0.08725         # no -000: lowest


def test_read_ks_counties_cities_and_special_districts():
    pop = st.read_population(POP_CSV.replace("King", "Johnson").replace("Snohomish", "Wyandotte"))["53"]
    df = pd.DataFrame({"Special Jurisdiction and Address Range(s)":
                       ["Johnson County", "Olathe", "Bonner Springs (Johnson County)", "Bonner Springs (Wyandotte County)",
                        "Olathe 114 - 126 N Cherry Street CID", None],
                       "Total Tax Rate Non Food": ["0.07975", "0.09475", "0.09725", "0.0915", "0.11475", "0.10475"],
                       "Special Districts": [None, None, None, None, "Special Districts", "Special Districts"]})
    rates = st.read_ks(df, pop)
    assert rates.county == {"033": 0.07975}
    assert rates.place_rate("033", "52575", "Olathe city") == 0.09475
    assert rates.place_rate("033", "08000", "Bonner Springs city (pt.)") == 0.09725
    assert rates.place_rate("061", "08000", "Bonner Springs city (pt.)") == 0.0915


HAND = sorted((ROOT / "data" / "sales" / "2026").glob("state-*.yml"))


@pytest.mark.parametrize("path", HAND, ids=lambda p: p.name)
def test_hand_tables_validate(path):
    assert st.check_hand(path.name, yaml.safe_load(path.read_text(encoding="utf-8"))) == []


def test_hand_table_errors():
    table = {"methods": {"m": {"description": "d", "as_of": "2026", "inputs": [{"source": "s", "url": "u", "license": "l"}]}},
             "default": {"value": 6, "tier": "observed", "method": "m"},
             "counties": {"101": {"value": 0.08, "tier": "guess", "method": "nope"}}}
    errors = st.check_hand("t", table)
    assert any("default: rate 6" in e for e in errors)
    assert any("county 101: missing or invalid tier" in e for e in errors)
    assert any("method 'nope' not defined" in e for e in errors)


def test_hand_places_override_county():
    rates = st.read_hand(yaml.safe_load((ROOT / "data" / "sales" / "2026" / "state-ny.yml").read_text(encoding="utf-8")))
    assert rates.county_rate("119") == 0.08375
    assert rates.place_rate("119", "84000", "Yonkers city") == 0.08875
    assert rates.place_rate("119", "50617", "New Rochelle city") is None  # county rate applies
    assert not rates.place_level


def test_build_metros_tier_observed_only_when_uniform(wa_pop):
    delineation = pd.DataFrame({"CBSA Code": ["42660", "42660"], "CBSA Title": ["Seattle-Tacoma-Bellevue, WA"] * 2,
                                "FIPS State Code": ["53", "53"], "FIPS County Code": ["033", "061"]})
    pop = {"53": wa_pop}
    out = st.build_metros(delineation, {"WA": st.read_wa(WA_ROWS, wa_pop)}, pop, cbsas=["42660"])
    assert out["42660"]["states"]["WA"]["rate"]["tier"] == "estimated"
    assert out["42660"]["states"]["WA"]["rate"]["method"] == "sales_weighted_wa"
    flat = st.build_metros(delineation, {"WA": st.Rates("flat", default=0.065)}, pop, cbsas=["42660"])
    assert flat["42660"]["states"]["WA"]["rate"] == {"value": 0.065, "tier": "observed", "method": "flat"}
