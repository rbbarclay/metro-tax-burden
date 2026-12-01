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
  const tax = bracketTax(v(fs.brackets), taxableIncome(table, wage, status, federalTax));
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
