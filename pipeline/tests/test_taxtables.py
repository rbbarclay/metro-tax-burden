import copy

import pytest
import yaml

import taxtables

# A made-up table: the schema is under test here, not real tax law.
VALID = {
    "kind": "income_tax",
    "jurisdiction": "state:XX",
    "tax_year": 2026,
    "methods": {
        "xx_2026": {
            "description": "Example brackets",
            "inputs": [{"source": "Example DOR", "url": "https://example.gov/", "license": "public domain"}],
            "as_of": "2025-12",
        }
    },
    "filing_status": {
        status: {
            "standard_deduction": {"value": 5000, "tier": "observed", "method": "xx_2026"},
            "personal_exemption": {"value": 0, "tier": "observed", "method": "xx_2026"},
            "brackets": {"value": [{"over": 0, "rate": 0.02}, {"over": 10000, "rate": 0.05}],
                         "tier": "observed", "method": "xx_2026"},
        }
        for status in taxtables.FILING_STATUSES
    },
}


def mutated(fn):
    t = copy.deepcopy(VALID)
    fn(t)
    return t


def single(t):
    return t["filing_status"]["single"]


def test_valid_table_passes():
    assert taxtables.check_table("t", VALID) == []


def test_prior_year_values_and_exemption_limit_are_allowed():
    def change(t):
        single(t)["standard_deduction"]["year"] = 2025
        single(t)["personal_exemption_income_limit"] = {"value": 250000, "tier": "observed", "method": "xx_2026"}
        single(t)["personal_exemption_credit"] = {"value": 110, "tier": "observed", "method": "xx_2026"}
    assert taxtables.check_table("t", mutated(change)) == []


PHASEOUT = {"value": [{"over": 100000, "value": 1600}, {"over": 125000, "value": 0}],
            "tier": "observed", "method": "xx_2026"}


def test_exemption_phaseout_is_allowed():
    assert taxtables.check_table("t", mutated(lambda t: single(t).update(personal_exemption_phaseout=PHASEOUT))) == []


def phaseout_with(*rows):
    return lambda t: single(t).update(personal_exemption_phaseout={**PHASEOUT, "value": list(rows)})


SUBTRACTION = {"value": [{"at_least": 0, "value": 8000}, {"at_least": 125000, "value": 0}],
               "tier": "observed", "method": "xx_2026"}
CREDIT = {"value": 250, "tier": "observed", "method": "xx_2026"}


def test_federal_subtraction_and_credit_income_limit_are_allowed():
    def change(t):
        single(t).update(federal_tax_subtraction=SUBTRACTION, personal_exemption_credit=CREDIT,
                         personal_exemption_credit_income_limit={**CREDIT, "value": 100000})
    assert taxtables.check_table("t", mutated(change)) == []


def subtraction_with(*rows):
    return lambda t: single(t).update(federal_tax_subtraction={**SUBTRACTION, "value": list(rows)})


def test_rows_with_published_bases_pass():
    t = mutated(lambda t: [r.update(base=b) for r, b in zip(single(t)["brackets"]["value"], [0, 200])])
    assert taxtables.check_table("t", t) == []


def test_no_income_tax_is_an_empty_bracket_list():
    t = mutated(lambda t: single(t)["brackets"].update(value=[]))
    assert taxtables.check_table("t", t) == []


@pytest.mark.parametrize("change, message", [
    (lambda t: t.update(tax_year=2025), "tax_year is 2025, expected 2026"),
    (lambda t: t.pop("jurisdiction"), "missing jurisdiction"),
    (lambda t: t.update(kind="vat"), "unknown kind 'vat'"),
    (lambda t: t.pop("methods"), "missing methods table"),
    (lambda t: t["filing_status"].pop("married_joint"), "filing_status must have exactly"),
    (lambda t: t["filing_status"].update(head_of_household={}), "filing_status must have exactly"),
    (lambda t: single(t).pop("personal_exemption"), "single.personal_exemption: missing"),
    (lambda t: single(t)["standard_deduction"].pop("tier"), "missing or invalid tier"),
    (lambda t: single(t)["standard_deduction"].update(method="other"), "not defined in methods table"),
    (lambda t: single(t)["standard_deduction"].update(value=-1), "non-negative number"),
    (lambda t: single(t)["standard_deduction"].update(value="5000"), "non-negative number"),
    (lambda t: single(t)["brackets"].update(value={"over": 0}), "value must be a list"),
    (lambda t: single(t)["brackets"]["value"][0].update(over=100), "first bracket must start at 0"),
    (lambda t: single(t)["brackets"]["value"][1].update(over=0), "thresholds must increase"),
    (lambda t: single(t)["brackets"]["value"][1].update(rate=5), "rate must be a fraction"),
    (lambda t: single(t)["brackets"]["value"][1].update(extra=1), "must have exactly over, rate"),
    (lambda t: single(t)["brackets"]["value"][0].update(base=0), "[1]: must have exactly base, over, rate"),
    (lambda t: [r.update(base=-1) for r in single(t)["brackets"]["value"]], "base must be a non-negative number"),
    (lambda t: single(t)["standard_deduction"].update(year=2024), "year must be 2026 or 2025"),
    (lambda t: single(t).update(personal_exemption_income_limit={"value": -5, "tier": "observed", "method": "xx_2026"}),
     "personal_exemption_income_limit: value must be a non-negative number"),
    (lambda t: single(t).update(personal_exemption_credit={"value": 110, "tier": "observed"}),
     "personal_exemption_credit"),
    (phaseout_with(), "value must be a non-empty list"),
    (phaseout_with({"over": 100000}), "must have exactly over, value"),
    (phaseout_with({"over": 100000, "value": -1}), "non-negative numbers"),
    (phaseout_with({"over": 100000, "value": 800}, {"over": 90000, "value": 0}), "thresholds must increase"),
    (phaseout_with({"over": 100000, "value": 800}, {"over": 125000, "value": 1600}), "values must not rise"),
    (lambda t: single(t).update(personal_exemption_phaseout=PHASEOUT, personal_exemption_income_limit=
                                {"value": 250000, "tier": "observed", "method": "xx_2026"}), "not both"),
    (subtraction_with({"at_least": 100, "value": 8000}), "first row must start at 0"),
    (subtraction_with({"over": 0, "value": 8000}), "must have exactly at_least, value"),
    (subtraction_with({"at_least": 0, "value": 0}, {"at_least": 125000, "value": 10}), "values must not rise"),
    (lambda t: single(t).update(personal_exemption_credit_income_limit={**CREDIT, "value": 100000}),
     "needs personal_exemption_credit"),
])
def test_invalid_tables_are_rejected(change, message):
    errors = taxtables.check_table("t", mutated(change))
    assert any(message in e for e in errors), errors


def write(root, name, table):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(table))
    return path


def test_snapshot_detects_change_addition_and_removal(tmp_path):
    root, snap = tmp_path / "tax", tmp_path / "snap.json"
    path = write(root, "2026/xx.yml", VALID)
    taxtables.update_snapshot(root, snap)
    assert taxtables.check_snapshot(root, snap) == []

    # Comments and formatting don't count as a change.
    path.write_text("# source: example\n" + yaml.safe_dump(VALID, indent=4))
    assert taxtables.check_snapshot(root, snap) == []

    write(root, "2026/xx.yml", mutated(lambda t: single(t)["brackets"]["value"][1].update(rate=0.06)))
    assert taxtables.check_snapshot(root, snap)[0] == "tax table changed: 2026/xx.yml"

    write(root, "2026/yy.yml", VALID)
    assert "tax table added: 2026/yy.yml" in taxtables.check_snapshot(root, snap)

    path.unlink()
    assert "tax table removed: 2026/xx.yml" in taxtables.check_snapshot(root, snap)


FICA = {
    "kind": "fica",
    "jurisdiction": "US",
    "tax_year": 2026,
    "methods": VALID["methods"],
    "social_security": {"rate": {"value": 0.062, "tier": "observed", "method": "xx_2026"},
                        "wage_base": {"value": 100000, "tier": "observed", "method": "xx_2026"}},
    "medicare": {"rate": {"value": 0.0145, "tier": "observed", "method": "xx_2026"},
                 "additional_rate": {"value": 0.009, "tier": "observed", "method": "xx_2026"}},
    "filing_status": {s: {"additional_medicare_threshold": {"value": 200000, "tier": "observed", "method": "xx_2026"}}
                      for s in taxtables.FILING_STATUSES},
}


def test_valid_fica_passes():
    assert taxtables.check_table("f", FICA) == []


@pytest.mark.parametrize("change, message", [
    (lambda t: t.pop("social_security"), "missing social_security"),
    (lambda t: t["social_security"]["rate"].update(value=6.2), "fraction from 0 to under 1"),
    (lambda t: t["medicare"].pop("additional_rate"), "medicare.additional_rate: missing"),
    (lambda t: t["filing_status"]["single"].clear(), "single.additional_medicare_threshold: missing"),
])
def test_invalid_fica_is_rejected(change, message):
    t = copy.deepcopy(FICA)
    change(t)
    errors = taxtables.check_table("f", t)
    assert any(message in e for e in errors), errors


def test_bundle_groups_by_jurisdiction_and_kind(tmp_path):
    root = tmp_path / "tax"
    write(root, "2026/federal.yml", {**VALID, "jurisdiction": "US"})
    write(root, "2026/fica.yml", FICA)
    write(root, "2026/xx.yml", VALID)
    bundle = taxtables.build_bundle(root)
    assert bundle["tax_year"] == 2026
    assert set(bundle["tables"]) == {"US", "state:XX"}
    assert set(bundle["tables"]["US"]) == {"income_tax", "fica"}

    write(root, "2026/xx2.yml", VALID)
    with pytest.raises(ValueError, match="second income_tax table for state:XX"):
        taxtables.build_bundle(root)


def test_bundle_out_of_date_is_reported(tmp_path):
    root, web = tmp_path / "tax", tmp_path / "web"
    write(root, "2026/xx.yml", VALID)
    assert taxtables.check_bundle(root, web_data=web)
    web.mkdir()
    taxtables.bundle_path(web_data=web).write_text(taxtables.bundle_json(taxtables.build_bundle(root)))
    assert taxtables.check_bundle(root, web_data=web) == []


def test_repo_tables_are_valid_match_snapshot_and_bundle():
    assert taxtables.check_all() == []
    assert taxtables.check_snapshot() == []
    assert taxtables.check_bundle() == []


RECAPTURE = {"value": {"start": 107650, "phase_in": 50000, "flat_above": 25000000}, "tier": "estimated", "method": "xx_2026"}


def test_recapture_is_allowed():
    assert taxtables.check_table("t", mutated(lambda t: single(t).update(recapture=RECAPTURE))) == []


@pytest.mark.parametrize("value, message", [
    ({"start": 107650, "phase_in": 50000}, "must have exactly start, phase_in, flat_above"),
    ({"start": 107650, "phase_in": 0, "flat_above": 25000000}, "must be positive numbers"),
    ({"start": 30000000, "phase_in": 50000, "flat_above": 25000000}, "start must be below flat_above"),
])
def test_invalid_recapture_is_rejected(value, message):
    errors = taxtables.check_table("t", mutated(lambda t: single(t).update(recapture={**RECAPTURE, "value": value})))
    assert any(message in e for e in errors), errors


LOCAL = {
    "kind": "local_income_tax", "jurisdiction": "local:MI:detroit", "name": "Detroit city income tax", "tax_year": 2026,
    "covers": {"state": "MI", "level": "city", "place": "22000"}, "base": "wages",
    "methods": VALID["methods"],
    "filing_status": {s: {"exemption": {"value": 600, "tier": "observed", "method": "xx_2026"},
                          "brackets": {"value": [{"over": 0, "rate": 0.024}], "tier": "observed", "method": "xx_2026"}}
                      for s in ("single", "married_joint")},
}


def local_mutated(fn):
    t = copy.deepcopy(LOCAL)
    fn(t)
    return t


def test_valid_local_tax_passes():
    assert taxtables.check_table("t", LOCAL) == []
    county = local_mutated(lambda t: t.update(jurisdiction="local:MD:x", base="state_taxable_income",
                                              covers={"state": "MD", "level": "county", "counties": ["003"]}))
    for s in county["filing_status"].values():
        del s["exemption"]
        s["flat_amount"] = {"value": 50, "tier": "observed", "method": "xx_2026"}
        s["flat_amount_income_floor"] = {"value": 20000, "tier": "observed", "method": "xx_2026"}
    assert taxtables.check_table("t", county) == []


@pytest.mark.parametrize("change, message", [
    (lambda t: t.update(base="income"), "base must be one of"),
    (lambda t: t.update(covers={"state": "MI", "level": "city"}), "5-digit Census place"),
    (lambda t: t.update(covers={"state": "MI", "level": "county", "counties": ["3"]}), "3-digit county FIPS"),
    (lambda t: t.update(covers={"state": "MI", "level": "town", "place": "22000"}), "covers needs a state and a level"),
    (lambda t: t.update(jurisdiction="local:OH:detroit"), "jurisdiction must start with local:MI:"),
    (lambda t: t.pop("name"), "missing name"),
    (lambda t: t.update(base="state_taxable_income"), "exemption applies only to a wages base"),
    (lambda t: t["filing_status"]["single"].update(
        flat_amount_income_floor={"value": 1, "tier": "observed", "method": "xx_2026"}), "needs flat_amount"),
    (lambda t: t["filing_status"].pop("married_joint"), "filing_status must have exactly"),
])
def test_invalid_local_tax_is_rejected(change, message):
    errors = taxtables.check_table("t", local_mutated(change))
    assert any(message in e for e in errors), errors
