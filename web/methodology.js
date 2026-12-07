// Methodology page: lists generated from the site's data files, so they stay in step with the calculator.
import { STATE_NAMES } from "./names.js";
import { formatPercent } from "./ui.js";

const $ = (id) => document.getElementById(id);
const el = (tag, text) => Object.assign(document.createElement(tag), text == null ? {} : { textContent: text });
const load = async (file) => {
  const resp = await fetch(`data/${file}`);
  if (!resp.ok) throw new Error(`${file}: HTTP ${resp.status}`);
  return resp.json();
};

async function init() {
  let bundle, property, local, sales, metros;
  try {
    [bundle, property, local, sales, metros] = await Promise.all(
      ["tax-2026.json", "property_tax.json", "local_tax.json", "sales_tax.json", "metros.json"].map(load));
  } catch (err) {
    $("local-list").replaceChildren(el("p", `Could not load data (${err.message}).`));
    return;
  }

  const creditStates = Object.entries(bundle.tables)
    .filter(([, t]) => Object.values(t.income_tax?.filing_status ?? {}).some((fs) => "personal_exemption_credit" in fs))
    .map(([k]) => STATE_NAMES[k.replace("state:", "")]).sort();
  $("credit-states").textContent = creditStates.join(", ") || "none so far";

  const lower = Object.values(property.metros).filter((m) => m.rate.status === "lower_bound").map((m) => m.name).sort();
  $("lower-bound").textContent = lower.join("; ") || "none";

  const list = Object.entries(local.metros).sort((a, b) => a[1].name.localeCompare(b[1].name)).map(([, m]) => {
    const block = el("div");
    block.append(el("h3", m.name));
    const ul = el("ul");
    for (const [st, side] of Object.entries(m.states)) {
      const taxes = side.jurisdictions.map((j) =>
        j.weight.value < 1 ? `${j.name} (${formatPercent(j.weight.value, 0)} of residents)` : j.name);
      ul.append(el("li", `${STATE_NAMES[st]}: ${taxes.join("; ") || "none listed"}`));
    }
    block.append(ul);
    return block;
  });
  $("local-list").replaceChildren(...list);

  const sources = [
    ["Tax tables", `Federal, state, and local tax agencies; tax year ${bundle.tax_year}`],
    ["Property tax", `${property.attribution} (${property.reference_period})`],
    ["Sales tax", `${sales.attribution} (${sales.reference_period})`],
    ["Local income tax weights", `${local.attribution} (${local.reference_period})`],
    ["Metros and wages", `${metros.attribution} (${metros.basis}; wages ${metros.wage_reference_period})`],
  ];
  $("source-list").replaceChildren(...sources.map(([what, text]) => {
    const li = el("li");
    li.append(el("strong", `${what}:`), ` ${text.replace(/^Sources?: /, "")}`);
    return li;
  }));
}

init();
