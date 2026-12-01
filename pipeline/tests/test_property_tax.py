import json

import pytest

import property_tax as pt
import tiers

GEOS = ["GEO_ID|NAME",
        "310M700US26420|Houston-Pasadena-The Woodlands, TX Metro Area",
        "310M700US35620|New York-Newark-Jersey City, NY-NJ Metro Area",
        "310M700US10100|Aberdeen, SD Micro Area",
        "310M700US25020|Guayama, PR Metro Area"]
TAXES = ["GEO_ID|B25103_E001|B25103_M001|B25103_E002|B25103_M002|B25103_E003|B25103_M003",
         "310M700US26420|4913|60|5400|70|4100|80",
         "310M700US35620|10001|-333333333|10001|-333333333|9945|107",
         "310M700US10100|2000|100|2200|120|1800|90",
         "310M700US25020|-666666666|-222222222|-666666666|-222222222|-666666666|-222222222"]
VALUES = ["GEO_ID|B25077_E001|B25077_M001",
          "310M700US26420|329000|2000",
          "310M700US35620|691700|3000",
          "310M700US10100|180000|5000"]  # Guayama absent from this table


@pytest.mark.parametrize("est, moe, expected", [
    ("4913", "60", {"value": 4913, "moe": 60, "status": "ok"}),
    ("10001", "-333333333", {"value": None, "moe": None, "status": "top_coded"}),
    ("-666666666", "-222222222", {"value": None, "moe": None, "status": "missing"}),
    ("", "", {"value": None, "moe": None, "status": "missing"}),
])
def test_parse_estimate(est, moe, expected):
    assert pt.parse_estimate(est, moe, top_code=10001) == expected


def extract():
    names = pt.metro_names(pt.read_pipe(GEOS))
    return pt.extract_metros({"taxes_paid": pt.read_pipe(TAXES), "home_value": pt.read_pipe(VALUES)}, names)


def test_rate_is_taxes_over_value_for_metros_only():
    m = extract()
    assert list(m) == ["25020", "26420", "35620"]  # the micropolitan area is dropped
    assert m["26420"]["rate"] == {"value": round(4913 / 329000, 6), "status": "ok",
                                  "tier": "estimated", "method": "acs_effective_rate"}
    assert m["26420"]["taxes_paid"]["tier"] == "observed"


def test_special_values_carry_through_and_are_never_filled():
    m = extract()
    assert m["35620"]["taxes_paid"]["value"] is None and m["35620"]["taxes_paid"]["status"] == "top_coded"
    assert m["35620"]["home_value"]["value"] == 691700  # the other input is kept
    assert m["25020"]["home_value"]["status"] == "missing"  # absent from B25077
    assert m["25020"]["rate"] == {"value": None, "status": "missing", "tier": "estimated", "method": "acs_effective_rate"}


def test_top_coded_taxes_give_a_labeled_lower_bound():
    assert extract()["35620"]["rate"] == {"value": round(10000 / 691700, 6), "status": "lower_bound",
                                          "tier": "estimated", "method": "acs_effective_rate_lower_bound"}


@pytest.mark.parametrize("taxes, value, expected", [
    ({"value": None, "status": "top_coded"}, {"value": None, "status": "top_coded"}, {"value": None, "status": "top_coded"}),
    ({"value": 5000, "status": "ok"}, {"value": None, "status": "top_coded"}, {"value": None, "status": "top_coded"}),
    ({"value": None, "status": "missing"}, {"value": 300000, "status": "ok"}, {"value": None, "status": "missing"}),
])
def test_no_rate_without_a_home_value_or_with_missing_taxes(taxes, value, expected):
    assert pt.effective_rate(taxes, value) == expected


def test_output_methods_and_values_validate(tmp_path):
    files = {}
    for name, lines in (("taxes", TAXES), ("values", VALUES), ("geos", GEOS)):
        files[name] = tmp_path / f"{name}.txt"
        files[name].write_text("\n".join(lines) + "\n")
    out_path = tmp_path / "property_tax.json"
    pt.main(["--taxes-file", str(files["taxes"]), "--value-file", str(files["values"]),
             "--geos-file", str(files["geos"]), "--out", str(out_path)])
    out = json.loads(out_path.read_text())
    assert tiers.check_methods("property_tax", out["methods"]) == []
    for code, metro in out["metros"].items():
        for key in ("taxes_paid", "home_value", "rate"):
            assert tiers.check_value(f"{code}.{key}", metro[key], out["methods"]) == []
