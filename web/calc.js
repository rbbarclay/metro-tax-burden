// Pure calculation helpers for Metro Tax Burden. No DOM access, no storage, no network.
// Tables come from web/data/tax-<year>.json; every figure in them is {value, tier, method}.

export const HOURS_PER_YEAR = 2080; // 40 hours x 52 weeks
export const FILING_STATUSES = ["single", "married_joint"];

const v = (field) => field.value;

/**
 * The wage to use (plan 13.2): the user's hourly or annual entry, otherwise the
 * metro's OEWS median hourly wage, labeled by `source`. Annual = hourly x 2,080.
 * Returns null when there is no entry and the metro's median is missing.
 */
export function wageFor(entry, metro) {
  if (entry.hourly != null) return { hourly: entry.hourly, annual: entry.hourly * HOURS_PER_YEAR, source: "entered" };
  if (entry.annual != null) return { hourly: entry.annual / HOURS_PER_YEAR, annual: entry.annual, source: "entered" };
  const median = metro.median_hourly_wage.value;
  return median == null ? null : { hourly: median, annual: median * HOURS_PER_YEAR, source: "metro_median" };
}

/**
 * Tax on `taxable` income under bracket rows [{over, rate}], each rate applying above its threshold.
 * Rows with a published `base` (tax at the threshold) use it as is: tax = base + rate x excess.
 */
export function bracketTax(rows, taxable) {
  if (rows.length && "base" in rows[0]) {
    const row = rows.findLast((r) => taxable > r.over) ?? rows[0];
    return taxable > row.over ? row.base + (taxable - row.over) * row.rate : row.base;
  }
  let tax = 0;
  rows.forEach((row, i) => {
    const top = i + 1 < rows.length ? rows[i + 1].over : Infinity;
    if (taxable > row.over) tax += (Math.min(taxable, top) - row.over) * row.rate;
  });
  return tax;
}

/**
 * Tax with New York-style benefit recapture (Tax Law § 601(d); IT-201 tax computation
 * worksheets), for taxable income `taxable` and income `agi`, recapture {start, phase_in, flat_above}.
 * Fully phased in, all taxable income is taxed at the rate of its bracket. Partly phased in:
 * - in or below the bracket holding `start`: schedule tax plus (flat tax - schedule tax) x f,
 *   f = (agi - start) / phase_in;
 * - in a higher bracket k starting at t: schedule tax + base + increment x f, where
 *   base = previous rate x t - schedule tax at t, increment = (rate - previous rate) x t,
 *   and f = (agi - t) / phase_in, at most 1.
 * f is rounded to four decimals, as the worksheets say. Above `flat_above`, the top rate on all of it.
 */
export function recaptureTax(rows, taxable, agi, { start, phase_in, flat_above }) {
  const scheduleTax = bracketTax(rows, taxable);
  if (agi <= start) return scheduleTax;
  if (agi > flat_above) return rows.at(-1).rate * taxable;
  const phase = (excess) => Math.round(Math.min(excess / phase_in, 1) * 1e4) / 1e4;
  const k = Math.max(0, rows.findLastIndex((r) => taxable > r.over));
  const m = rows.findLastIndex((r) => start > r.over);
  if (k <= m) return scheduleTax + (rows[m].rate * taxable - scheduleTax) * phase(agi - start);
  const t = rows[k].over;
  const base = rows[k - 1].rate * t - ("base" in rows[k] ? rows[k].base : bracketTax(rows, t));
  const increment = (rows[k].rate - rows[k - 1].rate) * t;
  return scheduleTax + base + increment * phase(agi - t);
}

/**
 * Personal exemption: zero above the table's income limit if it has one, or the
 * phase-out step for the wage if it has a phase-out.
 */
export function personalExemption(table, wage, status) {
  const fs = table.filing_status[status];
  const limit = fs.personal_exemption_income_limit;
  if (limit && wage > v(limit)) return 0;
  const step = fs.personal_exemption_phaseout && v(fs.personal_exemption_phaseout).findLast((s) => wage > s.over);
  return step ? step.value : v(fs.personal_exemption);
}

/**
 * Federal income tax the state lets be subtracted: the tax itself, capped by the
 * table's phase-out step for the wage. Zero if the table has no subtraction.
 */
export function federalTaxSubtraction(table, wage, status, federalTax) {
  const rows = table.filing_status[status].federal_tax_subtraction;
  if (!rows) return 0;
  if (federalTax === undefined) throw new Error(`${table.jurisdiction} subtracts federal tax; pass federalTax`);
  return Math.min(federalTax, v(rows).findLast((s) => wage >= s.at_least).value);
}

/** Wage minus the standard deduction, personal exemption and any federal tax subtraction, never below zero. */
export function taxableIncome(table, wage, status, federalTax) {
  const fs = table.filing_status[status];
  return Math.max(0, wage - v(fs.standard_deduction) - personalExemption(table, wage, status)
    - federalTaxSubtraction(table, wage, status, federalTax));
}

/** Personal exemption credit, or zero above the table's credit income limit if it has one. */
export function personalExemptionCredit(table, wage, status) {
  const fs = table.filing_status[status];
  const limit = fs.personal_exemption_credit_income_limit;
  if (!fs.personal_exemption_credit || (limit && wage > v(limit))) return 0;
  return v(fs.personal_exemption_credit);
}

/**
 * Income tax on annual wage income under an income_tax table (federal or state),
 * less any personal exemption credit, never below zero. `federalTax` is needed
 * only for tables that subtract federal income tax.
 */
export function incomeTax(table, wage, status, federalTax) {
  const fs = table.filing_status[status];
  const taxable = taxableIncome(table, wage, status, federalTax);
  const tax = fs.recapture ? recaptureTax(v(fs.brackets), taxable, wage, v(fs.recapture))
    : bracketTax(v(fs.brackets), taxable);
  return Math.max(0, tax - personalExemptionCredit(table, wage, status));
}

/**
 * Employee FICA on one earner's annual wage. The Additional Medicare threshold
 * depends on filing status; the Social Security wage base applies per earner.
 */
export function fica(table, wage, status) {
  const socialSecurity = Math.min(wage, v(table.social_security.wage_base)) * v(table.social_security.rate);
  const medicare = wage * v(table.medicare.rate);
  const threshold = v(table.filing_status[status].additional_medicare_threshold);
  const additionalMedicare = Math.max(0, wage - threshold) * v(table.medicare.additional_rate);
  return { socialSecurity, medicare, additionalMedicare, total: socialSecurity + medicare + additionalMedicare };
}

/**
 * Annual property tax (plan 11.3, 13.5). Renters pay $0 (some may be passed through in rent,
 * which the site notes). Owners pay the metro's effective rate x home value, the metro median
 * unless one is entered. `lowerBound` is true when the metro's rate is only a minimum (taxes paid
 * top-coded); show the amount as "at least". Returns null when the rate, or the default home value, is missing.
 */
export function propertyTax(housing, metro) {
  if (housing.tenure === "rent") return { amount: 0, source: "renter" };
  const rate = metro.rate.value;
  const homeValue = housing.homeValue ?? metro.home_value.value;
  if (rate == null || homeValue == null) return null;
  return { amount: rate * homeValue, rate, homeValue, source: housing.homeValue == null ? "metro_median" : "entered",
    lowerBound: metro.rate.status === "lower_bound" };
}

/**
 * Annual sales tax on the taxable spending the user enters (plan 13.6: no default; until it is
 * entered, return null and show "Enter taxable spending to calculate"). `rate` is the metro's
 * {value, tier} for the chosen state from sales_tax.json, a population-weighted approximation when
 * tier is "estimated". Returns null when the rate is missing.
 */
export function salesTax(spending, rate) {
  if (spending == null || rate?.value == null) return null;
  return { amount: spending * rate.value, rate: rate.value, approximate: rate.tier === "estimated" };
}

/**
 * One local income tax table's annual tax (plan 11.5). Its base is the wage less any exemption, or,
 * for `base: "state_taxable_income"`, the state's taxable income (`taxableIncome` of the state's table),
 * which the caller passes as `stateTaxable`. A flat amount (e.g. Portland's Arts Tax) is added when the
 * base is at least its income floor.
 */
export function localTableTax(table, wage, status, stateTaxable) {
  const fs = table.filing_status[status];
  let base;
  if (table.base === "wages") {
    base = Math.max(0, wage - (fs.exemption ? v(fs.exemption) : 0));
  } else {
    if (stateTaxable === undefined) throw new Error(`${table.jurisdiction} is charged on state taxable income; pass stateTaxable`);
    base = stateTaxable;
  }
  const floor = fs.flat_amount_income_floor ? v(fs.flat_amount_income_floor) : 0;
  const flat = fs.flat_amount && base >= floor ? v(fs.flat_amount) : 0;
  return bracketTax(v(fs.brackets), base) + flat;
}

/**
 * Local income tax for one metro's state side from local_tax.json: each listed jurisdiction's tax
 * times its weight (1 for a statewide or principal-city tax; the population share for a county tax).
 * `tables` is the bundle's `tables`. `noneListed` is true when no local tax applies (show "none listed").
 */
export function localIncomeTax(tables, side, wage, status, stateTaxable) {
  const items = side.jurisdictions.map((j) => ({
    jurisdiction: j.jurisdiction, name: j.name, level: j.level, weight: j.weight.value,
    amount: j.weight.value * localTableTax(tables[j.jurisdiction].local_income_tax, wage, status, stateTaxable),
  }));
  return { total: items.reduce((sum, i) => sum + i.amount, 0), items, noneListed: side.status === "none_listed" };
}

export const TAX_YEAR = 2026;
export const ACS_YEAR = 2025; // property data: ACS 1-year estimates paired with the tax year (plan 13.4)
const STATE_AND_LOCAL = ["state_income", "local_income", "property", "sales"];

/** A table's tier for display: "estimated" if any figure in it is, else "observed". */
function tableTier(table) {
  let estimated = false;
  JSON.stringify(table, (k, val) => { if (k === "tier" && val === "estimated") estimated = true; return val; });
  return estimated ? "estimated" : "observed";
}
const methodsOf = (table) => Object.values(table.methods ?? {});
const unique = (list) => [...new Set(list.filter(Boolean))];

/** A total over the components that have an amount, with what it leaves out (plan 11.6). */
function totalOf(components, hourly, annual) {
  const amount = components.reduce((sum, c) => sum + (c.status === "ok" ? c.amount : 0), 0);
  const excludes = components.filter((c) => c.status !== "ok").map((c) => ({ key: c.key, status: c.status }));
  return {
    amount, complete: excludes.length === 0, excludes,
    lowerBound: components.some((c) => c.status === "ok" && c.lowerBound), // show "at least"
    effectiveRate: annual > 0 ? amount / annual : null,
    hoursPerMonth: hourly > 0 ? amount / 12 / hourly : null,
  };
}

/**
 * The tax burden for one metro (plan 11.6, section 3). Total = federal + FICA + state + local income
 * + property + sales; a state-and-local subtotal leaves out federal and FICA (decided 2026-12-07).
 * Each total is partial when a component has no amount, and lists what it leaves out:
 *   needs_input      sales tax until taxable spending is entered (plan 13.6)
 *   not_yet_covered  local income or sales tax outside the states done so far (13.9); a state income
 *                    tax table not entered yet
 *   missing          no data (e.g. Puerto Rico's income tax, a metro without property data)
 * `lowerBound` totals are "at least" (top-coded property tax). Effective rate = total ÷ gross wage;
 * hours of work per month = total ÷ 12 ÷ hourly wage. Each component with a value also has a `tier`
 * and `methods` (method entries {description, as_of, inputs}) for its badge and "How is this calculated?".
 *
 * inputs: {cbsa, state?, wage: {hourly?, annual?}, status, housing: {tenure, homeValue?}, taxableSpending?}
 * data:   {bundle, metros, property, sales, local}: the parsed web/data files' top-level objects
 * Returns null when there is no wage (no entry and no metro median).
 */
export function burden(inputs, data) {
  const { cbsa, status = "single", housing = { tenure: "rent" }, taxableSpending = null } = inputs;
  const metro = data.metros.metros[cbsa];
  const state = inputs.state ?? metro.default_state;
  if (!metro.states.includes(state)) throw new Error(`${state} is not one of ${metro.name}'s states`);
  const wage = wageFor(inputs.wage ?? {}, metro);
  if (!wage) return null;
  const tables = data.bundle.tables;
  const components = [];

  const federal = incomeTax(tables.US.income_tax, wage.annual, status);
  const meta = (table) => ({ tier: tableTier(table), methods: methodsOf(table) });
  components.push({ key: "federal_income", status: "ok", amount: federal, ...meta(tables.US.income_tax) });
  components.push({ key: "fica", status: "ok", amount: fica(tables.US.fica, wage.annual, status).total, ...meta(tables.US.fica) });

  // State income tax; Oregon subtracts federal tax. Its taxable income is the base of some local taxes.
  const stateTable = tables[`state:${state}`]?.income_tax;
  let stateTaxable;
  if (stateTable) {
    stateTaxable = taxableIncome(stateTable, wage.annual, status, federal);
    components.push({ key: "state_income", status: "ok", amount: incomeTax(stateTable, wage.annual, status, federal), ...meta(stateTable) });
  } else {
    components.push({ key: "state_income", status: state === "PR" ? "missing" : "not_yet_covered", amount: null });
  }

  const side = data.local.metros[cbsa]?.states[state];
  const needsStateTaxable = side?.jurisdictions.some((j) => tables[j.jurisdiction].local_income_tax.base !== "wages");
  if (!side) {
    components.push({ key: "local_income", status: "not_yet_covered", amount: null });
  } else if (needsStateTaxable && stateTaxable === undefined) {
    components.push({ key: "local_income", status: "missing", amount: null });
  } else {
    const local = localIncomeTax(tables, side, wage.annual, status, stateTaxable);
    const localTables = side.jurisdictions.map((j) => tables[j.jurisdiction].local_income_tax);
    const estimated = side.jurisdictions.some((j) => j.weight.tier === "estimated") || localTables.some((t) => tableTier(t) === "estimated");
    components.push({ key: "local_income", status: "ok", amount: local.total, items: local.items, noneListed: local.noneListed,
      principalCity: side.jurisdictions.some((j) => j.level === "city") ? side.principal_city.name : null,
      approximate: side.jurisdictions.some((j) => j.level === "county"),
      tier: local.noneListed ? null : estimated ? "estimated" : "observed",
      methods: unique([...localTables.flatMap(methodsOf), ...side.jurisdictions.map((j) => data.local.methods[j.weight.method])]) });
  }

  const propertyMetro = data.property.metros[cbsa];
  const property = propertyMetro ? propertyTax(housing, propertyMetro) : null;
  if (!property) components.push({ key: "property", status: "missing", amount: null });
  else if (property.source === "renter") components.push({ key: "property", status: "ok", ...property, tier: null, methods: [] });
  else components.push({ key: "property", status: "ok", ...property, tier: propertyMetro.rate.tier,
    methods: unique([data.property.methods[propertyMetro.rate.method],
      property.source === "metro_median" && data.property.methods[propertyMetro.home_value.method]]) });

  const salesRate = data.sales.metros[cbsa]?.states[state]?.rate;
  const salesMeta = salesRate && { tier: salesRate.tier, methods: unique([data.sales.methods[salesRate.method]]) };
  if (!salesRate) components.push({ key: "sales", status: "not_yet_covered", amount: null });
  else if (taxableSpending == null) components.push({ key: "sales", status: "needs_input", amount: null, rate: salesRate.value, ...salesMeta });
  else components.push({ key: "sales", status: "ok", ...salesTax(taxableSpending, salesRate), ...salesMeta });

  return {
    components,
    total: totalOf(components, wage.hourly, wage.annual),
    stateAndLocal: totalOf(components.filter((c) => STATE_AND_LOCAL.includes(c.key)), wage.hourly, wage.annual),
    context: {
      metro: metro.name, state, stateIsDefault: state === metro.default_state,
      wage, wageMethods: wage.source === "metro_median" ? unique([data.metros.methods[metro.median_hourly_wage.method]]) : [],
      filingStatus: status, oneEarner: status === "married_joint", // plan 13.11
      housing: housing.tenure, taxYear: TAX_YEAR, acsYear: ACS_YEAR, tier: "scenario",
    },
  };
}
