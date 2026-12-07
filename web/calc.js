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
