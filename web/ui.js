// Shared DOM helpers (tier badges, method details) and number formatting. DOM is built with nodes, never
// HTML strings. Adapted from time-to-afford's ui.js.

export const TIER_LABELS = {
  observed: ["Observed", "Published directly by the tax agency or survey for this place and period"],
  estimated: ["Estimated", "Approximated from published figures (a weighted average, an averaged rate, or a ratio of medians)"],
  scenario: ["Scenario", "Calculated from your inputs and stated assumptions"],
};

export function setTier(el, tier) {
  const [label, title] = TIER_LABELS[tier] ?? ["", ""];
  el.className = tier ? `tier tier-${tier}` : "tier";
  el.textContent = label;
  el.title = title;
  el.hidden = !tier;
}

export function tierBadge(tier) {
  const el = document.createElement("span");
  setTier(el, tier);
  return el;
}

function describeInput(input) {
  const li = document.createElement("li");
  const parts = Object.entries(input).filter(([k]) => k !== "url" && k !== "source")
    .map(([k, v]) => `${k.replace(/_/g, " ")} ${v}`);
  li.append(`${input.source ?? "source"}${parts.length ? `: ${parts.join(", ")}` : ""}`);
  if (input.url) {
    const a = document.createElement("a");
    a.href = input.url;
    a.textContent = "link";
    a.rel = "noopener";
    li.append(" (", a, ")");
  }
  return li;
}

/** Fill a <details class="method"> (with a <div> body) from method entries {description, as_of, inputs}. Hidden if none. */
export function fillMethod(details, entries) {
  const body = details.querySelector("div");
  details.hidden = entries.length === 0;
  body.replaceChildren(...entries.map((m) => {
    const block = document.createElement("div");
    block.className = "method-entry";
    const desc = document.createElement("p");
    desc.textContent = m.description;
    const asOf = document.createElement("p");
    asOf.className = "hint";
    asOf.textContent = `As of ${m.as_of}`;
    const inputs = document.createElement("ul");
    inputs.append(...m.inputs.map(describeInput));
    block.append(desc, inputs, asOf);
    return block;
  }));
}

/** A new, empty <details class="method"> with the given summary text. */
export function methodDetails(summary = "How is this calculated?") {
  const d = document.createElement("details");
  d.className = "method";
  const s = document.createElement("summary");
  s.textContent = summary;
  d.append(s, document.createElement("div"));
  return d;
}

/** A positive number from text like "25", "$52,000" or "1,200.50"; null otherwise. */
export function parseAmount(text) {
  const cleaned = text.replace(/[$,\s]/g, "");
  if (!/^\d+(\.\d+)?$|^\.\d+$/.test(cleaned)) return null;
  const n = Number(cleaned);
  return n > 0 ? n : null;
}

/** Whole dollars, or cents when asked: "$1,234" / "$29.18". */
export function formatMoney(n, { cents = false } = {}) {
  return n.toLocaleString("en-US", { style: "currency", currency: "USD",
    minimumFractionDigits: cents ? 2 : 0, maximumFractionDigits: cents ? 2 : 0 });
}

/** A share as a percent with one decimal ("23.1%"); rates with up to three ("8.785%"). */
export function formatPercent(share, digits = 1) {
  return `${(share * 100).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;
}

export function formatRate(rate) {
  return `${+(rate * 100).toFixed(3)}%`;
}

/** Hours of work, one decimal: "40.1 hours". */
export function formatHours(h) {
  return `${h.toFixed(1)} ${h.toFixed(1) === "1.0" ? "hour" : "hours"}`;
}
