import pandas as pd

import local_tax as lt

LIST2 = pd.DataFrame({
    "CBSA Code": ["37980", "37980", "37980", "31140", "28140", "28140"],
    "Principal City Name": ["Wilmington", "Camden", "Philadelphia",
                            "Louisville/Jefferson County metro government (balance)", "Kansas City", "Kansas City"],
    "FIPS State Code": ["10", "34", "42", "21", "20", "29"],
    "FIPS Place Code": ["77580", "10000", "60000", "48006", "36000", "38000"],
})


def test_principal_city_is_the_first_title_city_in_each_state():
    assert lt.principal_cities("Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", LIST2, "37980") == {
        "PA": {"name": "Philadelphia", "place": "60000"}, "NJ": {"name": "Camden", "place": "10000"},
        "DE": {"name": "Wilmington", "place": "77580"}}  # MD: none
    assert lt.principal_cities("Louisville/Jefferson County, KY-IN", LIST2, "31140") == {
        "KY": {"name": "Louisville/Jefferson County", "place": "48006"}}
    assert set(lt.principal_cities("Kansas City, MO-KS", LIST2, "28140")) == {"MO", "KS"}


POP = {"003": {"population": 600}, "005": {"population": 400}, "510": {"population": 1000}}
TABLES = [
    {"jurisdiction": "local:MD:aa", "name": "AA", "covers": {"state": "MD", "level": "county", "counties": ["003"]}},
    {"jurisdiction": "local:MD:bc", "name": "BC", "covers": {"state": "MD", "level": "county", "counties": ["005"]}},
    {"jurisdiction": "local:MD:far", "name": "Far", "covers": {"state": "MD", "level": "county", "counties": ["510"]}},
    {"jurisdiction": "local:MD:city", "name": "City", "covers": {"state": "MD", "level": "city", "place": "04000"}},
    {"jurisdiction": "local:MD:other-city", "name": "Other", "covers": {"state": "MD", "level": "city", "place": "99999"}},
    {"jurisdiction": "local:MD:state", "name": "State", "covers": {"state": "MD", "level": "state"}},
    {"jurisdiction": "local:PA:x", "name": "PA", "covers": {"state": "PA", "level": "state"}},
]


def test_side_weights_counties_and_applies_principal_city_and_statewide_taxes():
    s = lt.side("MD", ["003", "005"], {"name": "Baltimore", "place": "04000"}, TABLES, POP)
    got = {j["jurisdiction"]: (j["weight"]["value"], j["weight"]["tier"]) for j in s["jurisdictions"]}
    assert got == {"local:MD:aa": (0.6, "estimated"), "local:MD:bc": (0.4, "estimated"),
                   "local:MD:city": (1, "estimated"), "local:MD:state": (1, "observed")}
    assert s["status"] == "listed"


def test_side_without_local_taxes_is_none_listed():
    s = lt.side("NJ", ["003"], None, TABLES, POP)
    assert s == {"principal_city": None, "status": "none_listed", "jurisdictions": []}
