import json

import pandas as pd
import pytest

import metros
import tiers

HEADER = ["CBSA Code", "Metropolitan Division Code", "CSA Code", "CBSA Title",
          "Metropolitan/Micropolitan Statistical Area", "County/County Equivalent", "State Name", "FIPS State Code"]
ROWS = [
    ["37980", "15804", "428", "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "Metropolitan Statistical Area", "Bucks County", "Pennsylvania", "42"],
    ["37980", "15804", "428", "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "Metropolitan Statistical Area", "Camden County", "New Jersey", "34"],
    ["37980", "48864", "428", "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "Metropolitan Statistical Area", "New Castle County", "Delaware", "10"],
    ["37980", "48864", "428", "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD", "Metropolitan Statistical Area", "Cecil County", "Maryland", "24"],
    ["12580", None, "548", "Baltimore-Columbia-Towson, MD", "Metropolitan Statistical Area", "Baltimore city", "Maryland", "24"],
    ["10100", None, None, "Aberdeen, SD", "Micropolitan Statistical Area", "Brown County", "South Dakota", "46"],
]


def sample_df():
    return pd.DataFrame(ROWS, columns=HEADER)


def write_list1(path, rows=ROWS):
    """Mimic List 1: two title rows, the header row, data, a blank row and a note."""
    lines = [["Table with row headers in column A and column headers in row 3"], ["List 1. CORE BASED ..."],
             HEADER, *rows, [], ["Note: The Office of Management and Budget's ..."]]
    pad = [None] * len(HEADER)
    pd.DataFrame([(line + pad)[:len(HEADER)] for line in lines]).to_excel(path, header=False, index=False)
    return path


def test_title_states():
    assert metros.title_states("New York-Newark-Jersey City, NY-NJ") == ["NY", "NJ"]
    assert metros.title_states("Winston-Salem, NC") == ["NC"]  # hyphen in the city name


def test_extract_keeps_metros_and_orders_states_by_title():
    m = metros.extract_metros(sample_df())
    assert list(m) == ["12580", "37980"]  # the micropolitan area is dropped
    assert m["37980"] == {"name": "Philadelphia-Camden-Wilmington, PA-NJ-DE-MD",
                          "states": ["PA", "NJ", "DE", "MD"], "default_state": "PA"}
    assert m["12580"]["states"] == ["MD"]


def test_title_and_county_states_must_agree():
    df = sample_df()
    df.loc[3, "FIPS State Code"] = "51"  # Cecil County moved to Virginia
    with pytest.raises(ValueError, match="differ from county states"):
        metros.extract_metros(df)


def test_read_delineation_skips_title_rows_and_notes(tmp_path):
    df = metros.read_delineation(write_list1(tmp_path / "list1_2023.xlsx"))
    assert len(df) == len(ROWS)
    assert list(metros.extract_metros(df)) == ["12580", "37980"]


WAGES = {
    "reference_period": "May 2025",
    "methods": {"oews_hourly_median": tiers.method_entry(
        "BLS OEWS median hourly wage", [{"source": "bls_oews", "url": "http://x", "license": "public domain"}], "2025-05")},
    "metros": {"37980": {"hourly_median": {"value": 26.11, "status": "ok", "tier": "observed", "method": "oews_hourly_median"}}},
}


def test_wages_attached_and_missing_shown_as_missing():
    m = metros.add_wages(metros.extract_metros(sample_df()), WAGES)
    assert m["37980"]["median_hourly_wage"]["value"] == 26.11
    assert m["12580"]["median_hourly_wage"] == {"value": None, "status": "missing",
                                                "tier": "observed", "method": "oews_hourly_median"}


def test_output_methods_and_values_validate(tmp_path):
    out_path = tmp_path / "metros.json"
    wages_path = tmp_path / "wages.json"
    wages_path.write_text(json.dumps(WAGES))
    metros.main(["--file", str(write_list1(tmp_path / "list1_2023.xlsx")), "--wages", str(wages_path),
                 "--out", str(out_path)])
    out = json.loads(out_path.read_text())
    assert tiers.check_methods("metros", out["methods"]) == []
    for code, m in out["metros"].items():
        assert tiers.check_value(code, m["median_hourly_wage"], out["methods"]) == []
