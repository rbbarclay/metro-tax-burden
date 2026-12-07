// Metro Tax Burden: the calculator page.
// Privacy: everything entered lives only in this page's memory. Nothing is stored (no cookies,
// localStorage, or URL parameters) and nothing is sent anywhere (plan section 10).
import { burden } from "./calc.js";
import { setTier, tierBadge, fillMethod, methodDetails, parseAmount, formatMoney, formatPercent, formatRate, formatHours } from "./ui.js";
import { STATE_NAMES, COMPONENT_NAMES } from "./names.js";

const DEFAULT_METRO = "35620"; // New York-Newark-Jersey City (largest pilot metro)
const DATA_FILES = { bundle: "tax-2026.json", metros: "metros.json", property: "property_tax.json", sales: "sales_tax.json", local: "local_tax.json" };
const STATUS_TEXT = {
  needs_input: "Enter taxable spending to calculate",
  not_yet_covered: "Not yet covered for this metro",
  missing: "No data for this metro",
};
const EXCLUDE_TEXT = {
  needs_input: "enter taxable spending",
  not_yet_covered: "not yet covered",
  missing: "no data",
};
const $ = (id) => document.getElementById(id);

let data = null;

async function init() {
  try {
    const entries = await Promise.all(Object.entries(DATA_FILES).map(async ([key, file]) => {
      const resp = await fetch(`data/${file}`);
      if (!resp.ok) throw new Error(`${file}: HTTP ${resp.status}`);
      return [key, await resp.json()];
    }));
    data = Object.fromEntries(entries);
  } catch (err) {
    $("wage-used").textContent = `Could not load data (${err.message}).`;
    return;
  }

  // The picker lists the pilot metros: those with sales and local tax coverage (decided 2026-12-07; M8 opens all 393).
  const pilot = Object.keys(data.sales.metros).map((cbsa) => [cbsa, data.metros.metros[cbsa].name])
    .sort((a, b) => a[1].localeCompare(b[1]));
  const metroSel = $("metro");
  metroSel.replaceChildren(...pilot.map(([cbsa, name]) => new Option(name, cbsa)));
  metroSel.value = data.sales.metros[DEFAULT_METRO] ? DEFAULT_METRO : pilot[0][0];
  metroSel.disabled = false;
  $("pilot-note").textContent = `The first ${pilot.length} metros. More are coming.`;
  for (const el of document.querySelectorAll(".tier[class*='tier-']")) setTier(el, el.className.match(/tier-(\w+)/)[1]);

  // Radio pairs have no shared name (so nothing can be submitted); keep them exclusive by hand.
  for (const [a, b] of [["unit-hour", "unit-year"], ["tenure-rent", "tenure-own"]]) {
    for (const [id, other] of [[a, b], [b, a]]) $(id).addEventListener("change", () => { $(other).checked = !$(id).checked; render(); });
  }
  metroSel.addEventListener("change", () => { fillStates(); render(); });
  for (const id of ["state", "status"]) $(id).addEventListener("change", render);
  for (const id of ["wage", "home-value", "spending"]) $(id).addEventListener("input", render);
  fillStates();
  render();
}

function fillStates() {
  const metro = data.metros.metros[$("metro").value];
  $("state").replaceChildren(...metro.states.map((st) =>
    new Option(st === metro.default_state ? `${STATE_NAMES[st]} (principal city)` : STATE_NAMES[st], st)));
  $("state").value = metro.default_state;
  $("state-field").hidden = metro.states.length < 2;
  const home = data.property.metros[$("metro").value]?.home_value.value;
  $("home-value").placeholder = home ? `Leave blank for the metro median (${formatMoney(home)})` : "Enter a home value";
}

/** An optional amount field: {value, error}. Blank is fine. */
function readAmount(inputId, errorId, example) {
  const text = $(inputId).value.trim();
  const value = text ? parseAmount(text) : null;
  const error = text && value == null ? `Enter a positive number, like ${example}.` : null;
  $(errorId).hidden = !error;
  $(errorId).textContent = error ?? "";
  return value;
}

function readInputs() {
  const wageAmount = readAmount("wage", "wage-error", "25 or 52,000");
  const own = $("tenure-own").checked;
  $("home-field").hidden = !own;
  const homeValue = own ? readAmount("home-value", "home-error", "400,000") : null;
  const spending = readAmount("spending", "spending-error", "15,000");
  const wage = wageAmount == null ? {} : $("unit-year").checked ? { annual: wageAmount } : { hourly: wageAmount };
  return {
    cbsa: $("metro").value, state: $("state").value, wage, status: $("status").value,
    housing: own ? { tenure: "own", ...(homeValue != null && { homeValue }) } : { tenure: "rent" },
    taxableSpending: spending,
  };
}

function renderWage(b, cbsa) {
  const metro = data.metros.metros[cbsa];
  const w = b.context.wage;
  const money = `${formatMoney(w.hourly, { cents: true })}/hour (${formatMoney(w.annual)}/year)`;
  if (w.source === "entered") {
    $("wage-used").replaceChildren(`Using your wage: ${money}.`);
  } else {
    $("wage-used").replaceChildren(`Using the median wage for this metro: ${money} (BLS OEWS, ${data.metros.wage_reference_period}). ` +
      "Enter your wage above to use yours. ", tierBadge(metro.median_hourly_wage.tier));
  }
  fillMethod($("wage-method"), b.context.wageMethods);
}

function renderTotal(prefix, t) {
  $(`${prefix}-amount`).textContent = `${t.lowerBound ? "At least " : ""}${formatMoney(t.amount)}`;
  $(`${prefix}-figures`).textContent = t.effectiveRate == null ? "" :
    `${formatPercent(t.effectiveRate)} of income · ${formatHours(t.hoursPerMonth)} of work a month`;
  const parts = t.excludes.map((e) => `${COMPONENT_NAMES[e.key].toLowerCase()} (${EXCLUDE_TEXT[e.status]})`);
  $(`${prefix}-partial`).hidden = t.complete;
  $(`${prefix}-partial`).textContent = t.complete ? "" : `Partial total. Leaves out ${parts.join(", ")}.`;
}

/** The plain-language notes under a component's name. */
function notesFor(c, ctx) {
  const notes = [];
  if (c.key === "federal_income") notes.push("Standard deduction; no credits or itemized deductions.");
  if (c.key === "fica" && ctx.oneEarner) notes.push("One earner's wage: the Social Security wage base applies to it alone.");
  if (c.key === "state_income" && c.status === "ok") {
    notes.push(`${STATE_NAMES[ctx.state]}: standard deduction and personal exemption where the state has them; no other credits.`);
  }
  if (c.key === "local_income" && c.status === "ok") {
    if (c.noneListed) notes.push("None listed for this part of the metro.");
    for (const i of c.items) {
      const share = i.weight < 1 ? ` (weighted by population: ${formatPercent(i.weight, 0)} of residents)` : "";
      notes.push(`${i.name}: ${formatMoney(i.amount)}${share}`);
    }
    if (c.principalCity) notes.push(`City taxes use ${c.principalCity}'s rate; suburbs may differ.`);
  }
  if (c.key === "property" && c.status === "ok") {
    if (c.source === "renter") notes.push("Renters: $0. Landlords' property taxes may be passed through in rent.");
    else {
      const whose = c.source === "entered" ? "your home value" : "the metro's median home value";
      notes.push(`${formatMoney(c.homeValue)} (${whose}) × ${formatRate(c.rate)} effective rate (ACS ${ctx.acsYear}).`);
      if (c.lowerBound) notes.push("At least: the Census reports this metro's taxes paid only as \"$10,000 or more\".");
    }
  }
  if (c.key === "sales") {
    if (c.status === "ok" || c.status === "needs_input") notes.push(`Rate ${formatRate(c.rate)}.`);
    if (c.approximate) notes.push("Approximation: weighted by population across the metro's counties and cities.");
  }
  return notes;
}

function renderRows(b, annual) {
  const rows = b.components.map((c) => {
    const tr = document.createElement("tr");
    const name = document.createElement("th");
    name.scope = "row";
    const label = document.createElement("span");
    label.className = "comp-name";
    label.textContent = COMPONENT_NAMES[c.key];
    name.append(label);
    if (c.tier) name.append(" ", tierBadge(c.tier));
    const notes = notesFor(c, b.context);
    if (notes.length) {
      const ul = document.createElement("ul");
      ul.className = "notes";
      ul.append(...notes.map((n) => Object.assign(document.createElement("li"), { textContent: n })));
      name.append(ul);
    }
    if (c.methods?.length) {
      const details = methodDetails();
      fillMethod(details, c.methods);
      name.append(details);
    }
    const amount = document.createElement("td");
    const share = document.createElement("td");
    if (c.status === "ok") {
      amount.className = share.className = "num";
      amount.textContent = `${c.lowerBound ? "≥ " : ""}${formatMoney(c.amount)}`;
      share.textContent = annual > 0 ? formatPercent(c.amount / annual) : "";
    } else {
      amount.className = "is-missing";
      amount.colSpan = 2;
      amount.textContent = STATUS_TEXT[c.status];
    }
    tr.append(name, amount);
    if (c.status === "ok") tr.append(share);
    return tr;
  });
  $("rows").replaceChildren(...rows);
}

function renderContext(ctx) {
  const state = ctx.stateIsDefault ? `${STATE_NAMES[ctx.state]} (principal city's state)` : STATE_NAMES[ctx.state];
  const status = ctx.filingStatus === "married_joint" ? "Married filing jointly, one earner" : "Single";
  const housing = ctx.housing === "own" ? "Owning" : "Renting";
  $("context").replaceChildren(`${state} · ${status} · ${housing} · Tax year ${ctx.taxYear} rates with ACS ${ctx.acsYear} property data`);
}

function render() {
  const inputs = readInputs();
  const b = burden(inputs, data);
  if (!b) {
    $("wage-used").replaceChildren("No median wage is available for this metro. Enter your wage above.");
    $("wage-method").hidden = true;
    for (const p of ["sl", "total"]) {
      $(`${p}-amount`).textContent = "—";
      $(`${p}-figures`).textContent = "";
      $(`${p}-partial`).hidden = true;
    }
    $("rows").replaceChildren();
    $("context").replaceChildren();
    return;
  }
  renderWage(b, inputs.cbsa);
  renderTotal("sl", b.stateAndLocal);
  renderTotal("total", b.total);
  renderContext(b.context);
  renderRows(b, b.context.wage.annual);
}

init();
