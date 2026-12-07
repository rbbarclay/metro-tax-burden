import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bracketTax, taxableIncome, incomeTax, fica, wageFor, recaptureTax, propertyTax, salesTax, localTableTax, localIncomeTax, burden } from "../calc.js";

const bundle = JSON.parse(readFileSync(new URL("../data/tax-2026.json", import.meta.url), "utf8"));
const federal = bundle.tables.US.income_tax;
const ficaTable = bundle.tables.US.fica;

// Allow for floating-point noise only.
const near = (actual, expected) => assert.ok(Math.abs(actual - expected) < 0.005, `${actual} != ${expected}`);

test("bracketTax applies each rate above its threshold", () => {
  const rows = [{ over: 0, rate: 0.1 }, { over: 100, rate: 0.2 }];
  near(bracketTax(rows, 0), 0);
  near(bracketTax(rows, 50), 5);
  near(bracketTax(rows, 150), 20);
  near(bracketTax([], 1e6), 0); // no tax on wages
});

test("bracketTax uses published bases when rows have them", () => {
  const rows = [{ over: 0, rate: 0, base: 0 }, { over: 100, rate: 0.1, base: 30 }];
  near(bracketTax(rows, 100), 0);
  near(bracketTax(rows, 101), 30.1); // steps up to the published base above the threshold
  near(bracketTax(rows, 50), 0);
});

// Rev. Proc. 2025-32, section 4.01: "$X plus Y% of the excess over $Z".
// Taxable income exactly at each threshold must give the printed base amount.
const IRS_BASES = {
  single: [[12400, 1240], [50400, 5800], [105700, 17966], [201775, 41024], [256225, 58448], [640600, 192979.25]],
  married_joint: [[24800, 2480], [100800, 11600], [211400, 35932], [403550, 82048], [512450, 116896], [768700, 206583.5]],
};

for (const [status, rows] of Object.entries(IRS_BASES)) {
  test(`federal 2026 ${status}: tax at each threshold matches Rev. Proc. 2025-32`, () => {
    const deduction = federal.filing_status[status].standard_deduction.value;
    for (const [threshold, base] of rows) near(incomeTax(federal, threshold + deduction, status), base);
  });
}

test("federal 2026: standard deduction and between-bracket income", () => {
  assert.equal(taxableIncome(federal, 16100, "single"), 0);
  assert.equal(incomeTax(federal, 10000, "single"), 0);
  // $75,000 taxable, single: $5,800 plus 22% of the excess over $50,400.
  near(incomeTax(federal, 75000 + 16100, "single"), 5800 + 0.22 * 24600);
  // $150,000 taxable, joint: $11,600 plus 22% of the excess over $100,800.
  near(incomeTax(federal, 150000 + 32200, "married_joint"), 11600 + 0.22 * 49200);
});

test("FICA 2026: rates, wage base and Additional Medicare threshold (IRS Topic 751 and Q&A)", () => {
  const low = fica(ficaTable, 50000, "single");
  near(low.socialSecurity, 3100); // 6.2%
  near(low.medicare, 725); // 1.45%
  near(low.additionalMedicare, 0);
  near(low.total, 3825);

  const high = fica(ficaTable, 300000, "single");
  near(high.socialSecurity, 184500 * 0.062); // capped at the $184,500 wage base: $11,439
  near(high.medicare, 4350);
  near(high.additionalMedicare, 900); // 0.9% over $200,000

  near(fica(ficaTable, 300000, "married_joint").additionalMedicare, 450); // 0.9% over $250,000
});

// ---- States. Published examples are quoted from the source named in each table's comments.
const state = (code) => bundle.tables[`state:${code}`].income_tax;
const within = (actual, expected, tol) => assert.ok(Math.abs(actual - expected) <= tol, `${actual} not within ${tol} of ${expected}`);

test("no-income-tax states tax nothing", () => {
  for (const code of ["AK", "SD", "TX", "WA"]) {
    for (const status of ["single", "married_joint"]) assert.equal(incomeTax(state(code), 250000, status), 0);
  }
});

test("Pennsylvania: 3.07% of all compensation, no deductions", () => {
  near(incomeTax(state("PA"), 60000, "single"), 1842);
  near(incomeTax(state("PA"), 60000, "married_joint"), 1842);
});

test("Kentucky 2026: 3.5% after the $3,360 standard deduction (KRS 141.020, DOR release)", () => {
  near(incomeTax(state("KY"), 60000, "single"), 0.035 * (60000 - 3360));
});

test("Illinois 2026: 4.95% after $2,925 per person; no exemption above the AGI limit", () => {
  near(incomeTax(state("IL"), 60000, "single"), 0.0495 * (60000 - 2925));
  near(incomeTax(state("IL"), 60000, "married_joint"), 0.0495 * (60000 - 5850));
  near(incomeTax(state("IL"), 250000, "single"), 0.0495 * (250000 - 2925)); // at the limit: allowed
  near(incomeTax(state("IL"), 250001, "single"), 0.0495 * 250001); // over $250,000: none
  near(incomeTax(state("IL"), 400000, "married_joint"), 0.0495 * (400000 - 5850));
});

test("Indiana 2026: 2.95% after $1,000 per person (DOR rates page, 2025 IT-40 booklet)", () => {
  near(incomeTax(state("IN"), 60000, "single"), 0.0295 * (60000 - 1000));
  near(incomeTax(state("IN"), 60000, "married_joint"), 0.0295 * (60000 - 2000));
  near(incomeTax(state("IN"), 500, "single"), 0); // below the exemption
});

test("Delaware: matches the 2025 tax table and schedule; $110 credit per person, capped at the tax", () => {
  const de = state("DE");
  const rows = de.filing_status.single.brackets.value;
  // [row "at least", tax due] from the 2025 State Income Tax Table ($50 rows, figured at the midpoint).
  for (const [atLeast, due] of [[2000, 1], [5000, 67], [10000, 262], [20000, 742], [30000, 1280], [45000, 2112], [59950, 2942]]) {
    within(bracketTax(rows, atLeast + 25), due, 0.5);
  }
  near(bracketTax(rows, 60000), 2943.5); // schedule: "$2,943.50 plus 6.60% ... over $60,000"
  near(incomeTax(de, 50000, "single"), 1001 + (50000 - 3250 - 25000) * 0.0555 - 110);
  near(incomeTax(de, 50000, "married_joint"), 1001 + (50000 - 6500 - 25000) * 0.0555 - 220);
  near(incomeTax(de, 5500, "single"), 0); // $5.50 of tax, wiped out by the credit
});

test("Maryland 2026: § 10-105 bands; exemption steps down with income (§ 10-211)", () => {
  const md = state("MD");
  near(bracketTax(md.filing_status.single.brackets.value, 1000000), 58385); // sum of the bands to $1,000,000
  near(incomeTax(md, 60000, "single"), 90 + (60000 - 3400 - 3200 - 3000) * 0.0475);
  near(incomeTax(md, 100000, "single"), 90 + (100000 - 3400 - 3200 - 3000) * 0.0475); // not over $100,000: full
  near(incomeTax(md, 110000, "single"), 4697.5 + (110000 - 3400 - 1600 - 100000) * 0.05); // $1,600 step
  near(incomeTax(md, 200000, "single"), 7260 + (200000 - 3400 - 150000) * 0.055); // no exemption
  near(incomeTax(md, 60000, "married_joint"), 90 + (60000 - 6700 - 6400 - 3000) * 0.0475);
  near(incomeTax(md, 160000, "married_joint"), 7072.5 + (160000 - 6700 - 3200 - 150000) * 0.05); // $3,200 step
  near(incomeTax(md, 250000, "married_joint"), 10947.5 + (250000 - 6700 - 225000) * 0.055); // no exemption
});

test("Oregon 2026: federal tax subtraction phases out; credit stops above the income limit (withholding formulas)", () => {
  const or = state("OR");
  near(bracketTax(or.filing_status.single.brackets.value, 125000), 10618.5); // formula: $10,618 at $125,000
  near(bracketTax(or.filing_status.married_joint.brackets.value, 250000), 21237); // formula: $21,237 at $250,000
  const s = (taxable) => 678.5 + (taxable - 11400) * 0.0875; // single tax in the 8.75% bracket
  near(incomeTax(or, 60000, "single", 5000), s(60000 - 5000 - 2910) - 263);
  near(incomeTax(or, 60000, "single", 10000), s(60000 - 8750 - 2910) - 263); // capped at $8,750
  near(incomeTax(or, 100000, "single", 15000), s(100000 - 8750 - 2910) - 263); // not over $100,000: credit
  near(incomeTax(or, 125000, "single", 20000), s(125000 - 7000 - 2910)); // at least $125,000: $7,000; no credit
  near(incomeTax(or, 200000, "single", 40000), 10618.5 + (200000 - 2910 - 125000) * 0.099); // no subtraction
  near(incomeTax(or, 60000, "married_joint", 3000), 1357 + (60000 - 3000 - 5820 - 22800) * 0.0875 - 526);
  near(incomeTax(or, 250000, "married_joint", 35000), 1357 + (250000 - 7000 - 5820 - 22800) * 0.0875);
  assert.throws(() => incomeTax(or, 60000, "single"), /pass federalTax/);
});

test("New Jersey: matches the published 'multiply, then subtract' rate schedules", () => {
  const nj = state("NJ");
  // [taxable income, rate, subtraction] from each row of Tables A and B.
  const tableA = [[20000, 0.014, 0], [35000, 0.0175, 70], [40000, 0.035, 682.5], [75000, 0.05525, 1492.5],
    [500000, 0.0637, 2126.25], [1000000, 0.0897, 15126.25], [2000000, 0.1075, 32926.25]];
  const tableB = [[20000, 0.014, 0], [50000, 0.0175, 70], [70000, 0.0245, 420], [80000, 0.035, 1154.5],
    [150000, 0.05525, 2775], [500000, 0.0637, 4042.5], [1000000, 0.0897, 17042.5], [2000000, 0.1075, 34842.5]];
  // Check just inside the top of each row (the published rows are "over ... but not over").
  for (const [x, rate, sub] of tableA) near(bracketTax(nj.filing_status.single.brackets.value, x - 1), (x - 1) * rate - sub);
  for (const [x, rate, sub] of tableB) near(bracketTax(nj.filing_status.married_joint.brackets.value, x - 1), (x - 1) * rate - sub);
  // NJ tax table, $50,000-$50,050 row: single 1,271, joint 806 (table amounts are rounded).
  within(bracketTax(nj.filing_status.single.brackets.value, 50025), 1271, 1);
  within(bracketTax(nj.filing_status.married_joint.brackets.value, 50025), 806, 1);
  near(incomeTax(nj, 51000, "single"), bracketTax(nj.filing_status.single.brackets.value, 50000)); // $1,000 exemption
});

test("Kansas (2025 figures): 2025 tax table rows and deductions", () => {
  const ks = state("KS");
  // 2025 Kansas tax table, taxable income $62,301-$62,350: single 3,390, joint 3,303.
  within(bracketTax(ks.filing_status.single.brackets.value, 62325), 3390, 1);
  within(bracketTax(ks.filing_status.married_joint.brackets.value, 62325), 3303, 1);
  // $62,251-$62,300: single 3,388.
  within(bracketTax(ks.filing_status.single.brackets.value, 62275), 3388, 1);
  assert.equal(taxableIncome(ks, 50000, "single"), 50000 - 3605 - 9160);
  assert.equal(taxableIncome(ks, 50000, "married_joint"), 50000 - 8240 - 18320);
});

test("Missouri (2025 figures): 2025 Tax Chart worked examples and bracket bases", () => {
  const rows = state("MO").filing_status.single.brackets.value;
  near(bracketTax(rows, 3090), 37.6); // Example A: $26 + 2.5% x $464 = $37.60
  near(bracketTax(rows, 12000), 388.02); // Example B: $256 + 4.7% x $2,809 = $388.02
  for (const [x, base] of [[2626, 26], [3939, 59], [5252, 98], [6565, 144], [7878, 197], [9191, 256]]) {
    within(bracketTax(rows, x), base, 0.5); // chart bases are rounded to whole dollars
  }
  assert.equal(taxableIncome(state("MO"), 50000, "married_joint"), 50000 - 31500);
});

// ---- Wage input and the metro median fallback (plan 13.2).
const metros = JSON.parse(readFileSync(new URL("../data/metros.json", import.meta.url), "utf8")).metros;

test("wageFor: entered hourly or annual wage, else the metro's OEWS median", () => {
  const philly = metros["37980"];
  assert.deepEqual(wageFor({ hourly: 30 }, philly), { hourly: 30, annual: 62400, source: "entered" });
  assert.deepEqual(wageFor({ annual: 52000 }, philly), { hourly: 25, annual: 52000, source: "entered" });
  const median = philly.median_hourly_wage.value;
  assert.deepEqual(wageFor({}, philly), { hourly: median, annual: median * 2080, source: "metro_median" });
  assert.equal(wageFor({}, { median_hourly_wage: { value: null, status: "missing" } }), null);
});

test("metros.json: every metro's states and default state are known, with a median wage", () => {
  assert.equal(Object.keys(metros).length, 393);
  for (const [code, m] of Object.entries(metros)) {
    assert.ok(m.states.includes(m.default_state), code);
    assert.equal(m.default_state, m.states[0], code);
  }
  assert.deepEqual(metros["37980"].states, ["PA", "NJ", "DE", "MD"]);
});

// ---- New York benefit recapture. The rule is checked against the 2025 IT-201 worksheets (2025 schedules, bases as printed).
const rowsFrom = (list) => list.map(([over, rate, base]) => ({ over, rate, base }));
const ny2025Joint = rowsFrom([[0, 0.04, 0], [17150, 0.045, 686], [23600, 0.0525, 976], [27900, 0.055, 1202], [161550, 0.06, 8553],
  [323200, 0.0685, 18252], [2155350, 0.0965, 143754], [5000000, 0.103, 418263], [25000000, 0.109, 2478263]]);
const ny2025Single = rowsFrom([[0, 0.04, 0], [8500, 0.045, 340], [11700, 0.0525, 484], [13900, 0.055, 600], [80650, 0.06, 4271],
  [215400, 0.0685, 12356], [1077550, 0.0965, 71413], [5000000, 0.103, 449929], [25000000, 0.109, 2509929]]);
const RECAPTURE = { start: 107650, phase_in: 50000, flat_above: 25000000 };

test("recaptureTax reproduces the 2025 IT-201 worksheets' Recapture Base and Incremental Benefit amounts", () => {
  // [rows, bracket start, Recapture Base, Incremental Benefit] as printed on each worksheet.
  const worksheets = [[ny2025Joint, 161550, 333, 807], [ny2025Joint, 323200, 1140, 2747], [ny2025Joint, 2155350, 3887, 60350],
    [ny2025Joint, 5000000, 64237, 32500], [ny2025Single, 1077550, 2399, 30172]];
  for (const [rows, t, base, increment] of worksheets) {
    const x = t + 1; // taxable income just into the bracket
    within(recaptureTax(rows, x, x, RECAPTURE) - bracketTax(rows, x), base, 1); // nothing phased in yet
    within(recaptureTax(rows, x, t + 50000, RECAPTURE) - bracketTax(rows, x), base + increment, 1.5); // fully phased in
  }
});

test("recaptureTax: first worksheet phase-in, flat rate once phased in, top rate on all income over $25 million", () => {
  const s = bracketTax(ny2025Joint, 120000);
  near(recaptureTax(ny2025Joint, 120000, 100000, RECAPTURE), s); // AGI not over $107,650
  near(recaptureTax(ny2025Joint, 120000, 130000, RECAPTURE), s + (0.055 * 120000 - s) * 0.447); // (130,000 - 107,650) / 50,000
  near(recaptureTax(ny2025Joint, 150000, 157650, RECAPTURE), 0.055 * 150000); // worksheet line 3: AGI $157,650 or more
  near(recaptureTax(ny2025Joint, 24000000, 25000001, RECAPTURE), 0.109 * 24000000); // worksheet 6
});

test("New York 2026: 3.9% schedule, standard deduction, recapture above $107,650", () => {
  const ny = state("NY");
  near(incomeTax(ny, 60000, "single"), 586 + (60000 - 8000 - 13900) * 0.054);
  const x = 150000 - 8000; // single, in the 5.9% bracket that holds $107,650
  const s = 4191 + (x - 80650) * 0.059;
  near(incomeTax(ny, 150000, "single"), s + (0.059 * x - s) * 0.847); // (150,000 - 107,650) / 50,000
  near(incomeTax(ny, 400000, "married_joint"), 0.0685 * (400000 - 16050)); // fully phased in: 6.85% on all of it
});

test("Michigan 2026: 4.25% after $5,900 per person (2026 withholding guide)", () => {
  near(incomeTax(state("MI"), 60000, "single"), 0.0425 * (60000 - 5900));
  near(incomeTax(state("MI"), 60000, "married_joint"), 0.0425 * (60000 - 11800));
});

test("Ohio 2026: $332 plus 2.75% over $26,050; exemption steps by income; $20 credit at low income", () => {
  const oh = state("OH");
  near(incomeTax(oh, 25000, "single"), 0); // taxable $22,600: no tax
  near(incomeTax(oh, 32000, "single"), Math.max(0, 332 + (32000 - 2400 - 26050) * 0.0275 - 20)); // credit: under $32,400
  near(incomeTax(oh, 60000, "single"), 332 + (60000 - 2150 - 26050) * 0.0275); // $40,001-$80,000: $2,150
  near(incomeTax(oh, 100000, "married_joint"), 332 + (100000 - 3800 - 26050) * 0.0275); // over $80,000: 2 x $1,900
  near(incomeTax(oh, 500000, "single"), 332 + (500000 - 26050) * 0.0275); // $500,000 or more: no exemption
  near(incomeTax(oh, 499999, "single"), 332 + (499999 - 1900 - 26050) * 0.0275);
});

// ---- Property tax (plan 11.3, 13.5).
const property = JSON.parse(readFileSync(new URL("../data/property_tax.json", import.meta.url), "utf8")).metros;

test("propertyTax: renters $0; owners pay the metro rate on the median or entered home value", () => {
  const houston = property["26420"];
  const rate = houston.rate.value;
  near(rate, houston.taxes_paid.value / houston.home_value.value); // within the 6-decimal rounding
  assert.deepEqual(propertyTax({ tenure: "rent" }, houston), { amount: 0, source: "renter" });
  const median = propertyTax({ tenure: "own" }, houston);
  assert.equal(median.source, "metro_median");
  near(median.amount, rate * houston.home_value.value);
  near(propertyTax({ tenure: "own", homeValue: 250000 }, houston).amount, rate * 250000);
  assert.equal(median.lowerBound, false);
});

test("propertyTax: New York's rate is a lower bound (taxes paid top-coded at $10,000 or more)", () => {
  const ny = property["35620"];
  assert.equal(ny.rate.status, "lower_bound");
  near(ny.rate.value, Math.round((10000 / ny.home_value.value) * 1e6) / 1e6);
  const result = propertyTax({ tenure: "own" }, ny);
  assert.equal(result.lowerBound, true);
  near(result.amount, ny.rate.value * ny.home_value.value);
  assert.equal(propertyTax({ tenure: "own" }, property["25020"]), null); // Guayama, PR: missing
});

test("property_tax.json covers the same 393 metros as metros.json", () => {
  assert.deepEqual(Object.keys(property).sort(), Object.keys(metros).sort());
});

// ---- Sales tax (plan 11.4, 13.6).
const sales = JSON.parse(readFileSync(new URL("../data/sales_tax.json", import.meta.url), "utf8")).metros;

test("salesTax: none until spending is entered; then spending x the state side's rate", () => {
  const seattle = sales["42660"].states.WA.rate;
  assert.equal(salesTax(null, seattle), null);
  assert.equal(salesTax(undefined, seattle), null);
  const result = salesTax(20000, seattle);
  near(result.amount, 20000 * seattle.value);
  assert.equal(result.approximate, true);
  assert.equal(salesTax(20000, { value: null, tier: "estimated" }), null);
});

test("sales_tax.json: each pilot metro has a rate for every state it spans, within the source rates", () => {
  for (const [cbsa, m] of Object.entries(sales)) {
    assert.deepEqual(Object.keys(m.states), metros[cbsa].states, cbsa);
  }
  const portland = sales["38900"].states;
  assert.equal(salesTax(10000, portland.OR.rate).amount, 0); // Oregon: no sales tax
  assert.equal(portland.OR.rate.tier, "observed"); // one rate everywhere: not an approximation
  assert.ok(portland.WA.rate.value > 0.077 && portland.WA.rate.value < 0.09); // Clark/Skamania rates 7.7%-9.0%
  const ny = sales["35620"].states;
  assert.ok(ny.NY.rate.value > 0.08375 && ny.NY.rate.value < 0.08875); // Pub. 718: 8 3/8% to 8 7/8%
  assert.equal(ny.NJ.rate.value, 0.06625);
  assert.ok(sales["26420"].states.TX.rate.value <= 0.0825); // Texas combined cap
});

// ---- Local income tax (plan 11.5, 13.8).
const local = JSON.parse(readFileSync(new URL("../data/local_tax.json", import.meta.url), "utf8")).metros;
const localTable = (j) => bundle.tables[j].local_income_tax;

test("localTableTax: NYC schedule on NY taxable income, against the IT-201 rate schedule rows", () => {
  const nyc = localTable("local:NY:new-york-city");
  near(localTableTax(nyc, 0, "single", 60000), 1813 + 10000 * 0.03876);
  within(localTableTax(nyc, 0, "married_joint", 45000), 1545, 1); // the schedule rounds its bases
  near(localTableTax(nyc, 0, "single", 10000), 307.8);
  assert.throws(() => localTableTax(nyc, 50000, "single"), /pass stateTaxable/);
});

test("localTableTax: wage taxes, Detroit's exemption, the Arts Tax floor and the transit tax", () => {
  near(localTableTax(localTable("local:MI:detroit"), 50000, "single"), (50000 - 600) * 0.024);
  near(localTableTax(localTable("local:MI:detroit"), 50000, "married_joint"), (50000 - 1200) * 0.024);
  near(localTableTax(localTable("local:PA:philadelphia"), 80000, "single"), 80000 * 0.037375);
  const arts = localTable("local:OR:portland-arts");
  assert.equal(localTableTax(arts, 0, "single", 19999), 0);
  assert.equal(localTableTax(arts, 0, "single", 20000), 50);
  assert.equal(localTableTax(arts, 0, "married_joint", 40000), 100);
  near(localTableTax(localTable("local:OR:statewide-transit"), 70000, "single"), 70);
  near(localTableTax(localTable("local:OR:metro-shs"), 0, "single", 150000), 220);
  near(localTableTax(localTable("local:OR:multnomah-pfa"), 0, "married_joint", 450000), 200000 * 0.015 + 50000 * 0.03);
});

test("localIncomeTax: weighted county taxes (Baltimore), principal city (Columbus), none listed (Houston)", () => {
  const baltimore = local["12580"].states.MD;
  const weights = baltimore.jurisdictions.reduce((s, j) => s + j.weight.value, 0);
  assert.ok(Math.abs(weights - 1) < 1e-5, `weights sum ${weights}`);
  const result = localIncomeTax(bundle.tables, baltimore, 60000, "single", 50000);
  // Every Baltimore-area county is at 3.03%-3.20% on $50,000 (Anne Arundel 2.7%/2.94%)
  assert.ok(result.total > 50000 * 0.029 && result.total < 50000 * 0.032, `${result.total}`);
  assert.equal(result.noneListed, false);
  const columbus = localIncomeTax(bundle.tables, local["18140"].states.OH, 60000, "single");
  near(columbus.total, 1500);
  assert.equal(columbus.items[0].weight, 1);
  const houston = localIncomeTax(bundle.tables, local["26420"].states.TX, 60000, "single");
  assert.deepEqual(houston, { total: 0, items: [], noneListed: true });
});

test("localIncomeTax: Louisville's occupational license tax, 2.2% of wages for residents (OL-3)", () => {
  const result = localIncomeTax(bundle.tables, local["31140"].states.KY, 60000, "single");
  near(result.total, 60000 * 0.022);
  assert.equal(result.items[0].jurisdiction, "local:KY:louisville");
});

test("localIncomeTax: Kansas City MO earnings tax 1%; none listed on the Kansas side", () => {
  near(localIncomeTax(bundle.tables, local["28140"].states.MO, 60000, "single").total, 600);
  assert.equal(localIncomeTax(bundle.tables, local["28140"].states.KS, 60000, "single").noneListed, true);
});

test("localIncomeTax: Philadelphia metro by state side: wage tax (PA), Wilmington 1.25% (DE), Cecil County (MD), none (NJ)", () => {
  const sides = local["37980"].states;
  near(localIncomeTax(bundle.tables, sides.PA, 60000, "single").total, 60000 * 0.037375);
  near(localIncomeTax(bundle.tables, sides.DE, 60000, "single").total, 750);
  near(localIncomeTax(bundle.tables, sides.MD, 60000, "single", 50000).total, 50000 * 0.0274);
  assert.equal(localIncomeTax(bundle.tables, sides.NJ, 60000, "single").noneListed, true);
});

// ---- Burden calculation (plan 11.6, section 3).
const file = (name) => JSON.parse(readFileSync(new URL(`../data/${name}`, import.meta.url), "utf8"));
const DATA = { bundle, metros: file("metros.json"), property: file("property_tax.json"), sales: file("sales_tax.json"), local: file("local_tax.json") };
const run = (inputs) => burden({ status: "single", housing: { tenure: "rent" }, ...inputs }, DATA);
const amounts = (b) => Object.fromEntries(b.components.map((c) => [c.key, c.amount]));

test("burden: Columbus, $30/hour, single renter, $20,000 spending, checked by hand", () => {
  const b = run({ cbsa: "18140", wage: { hourly: 30 }, taxableSpending: 20000 });
  const a = amounts(b);
  near(a.federal_income, 1240 + (62400 - 16100 - 12400) * 0.12);       // 2026 single: $16,100 deduction, 10% to $12,400, 12%
  near(a.fica, 62400 * 0.0765);
  near(a.state_income, 332 + (62400 - 2150 - 26050) * 0.0275);          // exemption $2,150 over $40,000 MAGI
  near(a.local_income, 62400 * 0.025);
  assert.equal(a.property, 0);
  near(a.sales, 20000 * sales["18140"].states.OH.rate.value);
  near(b.total.amount, 14444.64);
  near(b.stateAndLocal.amount, a.state_income + a.local_income + a.property + a.sales);
  near(b.total.effectiveRate, 14444.64 / 62400);
  near(b.total.hoursPerMonth, 14444.64 / 12 / 30);
  assert.equal(b.total.complete, true);
  assert.deepEqual(b.context.state, "OH");
  assert.equal(b.context.tier, "scenario");
});

test("burden: Portland, $150/hour single owner: federal -> Oregon -> Metro SHS, PFA and Arts Tax, checked by hand", () => {
  const b = run({ cbsa: "38900", wage: { hourly: 150 }, housing: { tenure: "own" }, taxableSpending: 30000 });
  const a = amounts(b);
  const orTaxable = 312000 - 2910;          // no federal tax subtraction over $145,000; no exemption credit over $100,000
  within(a.state_income, 216.125 + 462.375 + 9940 + (orTaxable - 125000) * 0.099, 1);
  const shs = (orTaxable - 128000) * 0.01;
  const pfa = (orTaxable - 125000) * 0.015 + (orTaxable - 250000) * 0.015;
  near(a.local_income, shs + pfa + 50 + 312000 * 0.001);
  near(a.property, property["38900"].rate.value * property["38900"].home_value.value);
  assert.equal(a.sales, 0);
  const local = b.components.find((c) => c.key === "local_income");
  assert.equal(local.principalCity, "Portland");
});

test("burden: every pilot metro and state side, $30/hour: complete totals that add up", () => {
  for (const [cbsa, m] of Object.entries(sales)) {
    for (const state of Object.keys(m.states)) {
      const b = run({ cbsa, state, wage: { hourly: 30 }, taxableSpending: 20000 });
      assert.equal(b.total.complete, true, `${cbsa} ${state}`);
      const sum = b.components.reduce((s, c) => s + c.amount, 0);
      near(b.total.amount, sum);
      assert.ok(b.stateAndLocal.amount < b.total.amount, `${cbsa} ${state}`);
      assert.equal(b.context.stateIsDefault, state === metros[cbsa].default_state);
    }
  }
});

test("burden: partial totals list what they leave out; lower bounds; uncovered and missing components", () => {
  const noSpending = run({ cbsa: "42660", wage: { hourly: 30 } });
  assert.equal(noSpending.total.complete, false);
  assert.deepEqual(noSpending.total.excludes, [{ key: "sales", status: "needs_input" }]);
  assert.deepEqual(noSpending.stateAndLocal.excludes, [{ key: "sales", status: "needs_input" }]);

  const ny = run({ cbsa: "35620", wage: { hourly: 30 }, housing: { tenure: "own" }, taxableSpending: 20000 });
  assert.equal(ny.total.lowerBound, true);
  assert.equal(run({ cbsa: "35620", wage: { hourly: 30 }, taxableSpending: 20000 }).total.lowerBound, false); // renter

  const chicago = run({ cbsa: "16980", wage: { hourly: 30 }, taxableSpending: 20000 }); // IL table done; local and sales not yet
  assert.deepEqual(chicago.total.excludes, [{ key: "local_income", status: "not_yet_covered" }, { key: "sales", status: "not_yet_covered" }]);
  near(amounts(chicago).state_income, (62400 - 2925) * 0.0495);

  const pr = run({ cbsa: "10380", wage: { hourly: 20 } });              // Aguadilla, PR
  assert.deepEqual(pr.total.excludes.map((e) => [e.key, e.status]),
    [["state_income", "missing"], ["local_income", "not_yet_covered"], ["sales", "not_yet_covered"]]);

  const median = run({ cbsa: "19820", taxableSpending: 0 });            // Detroit, no wage entered
  assert.equal(median.context.wage.source, "metro_median");
  assert.equal(run({ cbsa: "37980", state: "DE", wage: { hourly: 30 } }).context.stateIsDefault, false);
  assert.throws(() => run({ cbsa: "18140", state: "IN", wage: { hourly: 30 } }), /not one of/);
});

test("burden: components carry a tier and method entries for badges and method panels", () => {
  const b = run({ cbsa: "37980", wage: { hourly: 30 }, housing: { tenure: "own" }, taxableSpending: 20000 });
  const c = Object.fromEntries(b.components.map((x) => [x.key, x]));
  for (const k of ["federal_income", "fica", "state_income", "local_income", "property", "sales"]) {
    assert.ok(["observed", "estimated"].includes(c[k].tier), k);
    assert.ok(c[k].methods.length > 0 && c[k].methods.every((m) => m.description && m.as_of && m.inputs), k);
  }
  assert.equal(c.local_income.tier, "estimated");        // Philadelphia's averaged 2026 rate; principal-city weight
  assert.equal(c.property.tier, "estimated");
  assert.equal(run({ cbsa: "37980", wage: { hourly: 30 } }).components.find((x) => x.key === "property").tier, null); // renter
  assert.equal(run({ cbsa: "42660", wage: { hourly: 30 } }).components.find((x) => x.key === "local_income").tier, null); // none listed
  assert.equal(run({ cbsa: "37980" }).context.wageMethods.length, 1);
});
