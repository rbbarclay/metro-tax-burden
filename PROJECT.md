# PROJECT.md

## Purpose

Estimate the total state and local tax burden a household would pay in each U.S. metro area, shown as dollars, effective rate, and hours of work. Plan: [docs/plans/v1.md](docs/plans/v1.md). Build plan: [docs/plans/v1-build.md](docs/plans/v1-build.md).

## Current state

- **M0 scaffolding done (2026-11-20).** Folder structure, CLAUDE.md, PROJECT.md, DATA.md, `.gitignore`, `pipeline/` (requirements, empty `tests/`), `web/` (placeholder `index.html`, `package.json`, `tests/`), and the GitHub Pages workflow. No data or calculations yet.
- `web/tests/site.test.mjs` checks that the page carries the "Estimate for planning. Not tax advice." note (plan section 8).
- **M1 data schema done (2026-11-20).** `pipeline/tiers.py` is copied from time-to-afford, with one addition: every method input must name its `source`, `url` and `license`. `pipeline/taxtables.py` validates the hand-entered tax tables in `data/tax/<year>/*.yml`:
  - Each table needs `kind`, `jurisdiction`, `tax_year` (must be 2026) and a `methods` table.
  - `income_tax` tables have exactly `single` and `married_joint`. Each has a `standard_deduction`, a `personal_exemption` and `brackets`, and every value carries a tier and a method.
  - Bracket rows are `{over, rate}`. The first row starts at 0, thresholds increase, and rates run from 0 to under 1. An empty list means no tax on wages.
  - Other kinds (FICA, sales, local, property) get their checks in the milestones that need them.
  - **Snapshot:** the canonical JSON of each table is hashed into `pipeline/tests/snapshots/tax_tables.json`. Tests fail if any table changes, appears or disappears until `.venv/bin/python pipeline/taxtables.py --update-snapshot` is run and committed (plan section 7). Comments and formatting don't change the hash.
  - No real tables yet; they come in M2. The CI pytest step no longer tolerates "no tests collected."
- **M2 part 1 done: federal and FICA (2026-11-20).**
  - `data/tax/2026/federal.yml`: 2026 brackets and standard deductions from Rev. Proc. 2025-32; personal exemption $0.
  - `data/tax/2026/fica.yml`: Social Security 6.2% up to $184,500, Medicare 1.45%, Additional Medicare 0.9% over $200,000 single / $250,000 joint.
  - `taxtables.py` adds the `fica` table type, and `--build` writes `web/data/tax-2026.json` (tables keyed by jurisdiction and kind). The tests fail if that bundle falls out of sync with the YAML.
  - `web/calc.js` has `bracketTax`, `taxableIncome`, `incomeTax` (works for any income_tax table, federal or state) and `fica`. Tests check tax at every bracket threshold against the base amounts printed in Rev. Proc. 2025-32, plus FICA examples.
  - Next: state income tax tables and the metro-to-state mapping, then the wage fallback.
- **M2 part 2: first state tables (2026-11-20).** Eleven tables after this part: federal, FICA, and nine states.
  - No wage tax: AK, SD, WA.
  - Flat, 2026 figures: PA (3.07%, no deductions); KY (3.5% per KRS 141.020(2)(f), $3,360 standard deduction); IL (4.95%, $2,925 exemption per person, none above $250,000/$500,000 AGI, a 2025 limit).
  - Graduated: NJ (current schedules, $1,000 exemption per person); KS and MO (all 2025 figures).
  - **Format additions:**
    - Per-value `year`: 2025 marks a prior-year fallback (plan 13.12).
    - Optional `personal_exemption_income_limit`.
    - Optional published `base` per bracket row. Missouri's chart rounds its bases, and NJ's Table B has a 50-cent step, so adding rates up from zero can't reproduce either.
  - **Tests:** KS and NJ against official tax-table rows; MO against the 2025 Tax Chart's worked examples; NJ against every row of its rate schedules. PA, KY and IL are checked by hand from the published rate and deductions. Worksheet tests for these are pending until the 2026 forms are out.
  - **Labeled `estimated`:** the KY joint-return standard deduction (assumed one per return) and MO's lack of a personal exemption. Neither was confirmed against the return instructions.
  - **M2 part 3 (2026-11-20):** TX (no wage tax; Texas Constitution Art. 8 §24-a) and IN (2.95% per the DOR rates page; $1,000 exemption per person from the 2025 IT-40 booklet, marked `year: 2025`; no standard deduction). A secondary source (EY) says a 2025 law moved Indiana's 2.90% rate up to 2026; the DOR page says 2.95%, so recheck against the 2026 booklet. Indiana county income taxes come in M5.
  - **Exemption credits (2026-11-20):** new optional `personal_exemption_credit` per filing status: dollars off the tax for the whole return, never below zero (plan 13.10). `incomeTax` in `web/calc.js` subtracts it.
  - **DE (2026-11-20):** statute rates (2.2% to 6.6%, unchanged since 2014), $3,250 / $6,500 standard deduction, $110 credit per person ($220 joint, per the 2025 PIT-RES instructions). Tested against rows of the 2025 tax table and the $60,000+ schedule. Below $60,000 the return uses $50-row tables; computing from the rates differs by under $2.
  - **Exemption phase-outs (2026-11-20):** new optional `personal_exemption_phaseout` per filing status: `{over, value}` steps giving the exemption for the whole return once income is over each threshold. A filing status uses this or `personal_exemption_income_limit`, not both.
  - **MD (2026-11-20):** § 10-105 bands, 2% to 6.5%, including the 2025 law's 6.25% and 6.5% brackets (tax years after 2024, per the Comptroller's Dec. 22, 2025 alert). Standard deduction: single $3,400 for 2026 (indexed; from the 2026 withholding guide); joint $6,700, the 2025 figure marked `year: 2025` until the indexed 2026 joint amount is published. $3,200 exemption per person, stepping to $1,600, $800, then $0 (single over $100,000 / $125,000 / $150,000 AGI; joint over $150,000 / $175,000 / $200,000). Tested by hand from the statute bands; no published worked examples were readable. County income taxes come in M5.
  - **Federal tax subtraction and credit limit (2026-11-20):** new optional `federal_tax_subtraction` per filing status: `{at_least, value}` steps capping the federal income tax that may be subtracted (first row at 0). New optional `personal_exemption_credit_income_limit`: no credit above it. `incomeTax(table, wage, status, federalTax)` takes the federal tax as a fourth argument and throws if a table needs it and it's missing; M6 passes the federal table's result.
  - **OR (2026-11-20):** all 2026 figures from the DOR's 2026 withholding formulas (Rev. 12-31-25): brackets 4.75% / 6.75% / 8.75% / 9.9% at $4,550 / $11,400 / $125,000 single (double for joint), standard deduction $2,910 / $5,820, $263 credit per person (none over $100,000 / $200,000 AGI, ORS 316.085(5)), federal tax subtraction up to $8,750, stepping to $0 from $125,000 to $145,000 single ($250,000 to $290,000 joint). Tested against the formulas' bracket bases and by hand. Local taxes (Portland Metro SHS, Multnomah PFA) come in M5.
  - **Recheck when 2026 forms are out:** IN rate (2.95% vs. 2.90%); MD joint standard deduction; OR figures against the 2026 OR-40 instructions (the withholding formulas are an employer publication); NY recapture and standard deduction against the 2026 IT-201 instructions. Detroit's 2.4% and $600 exemption against the 2026 return; the result of Kansas City's April 2026 earnings tax renewal vote (for 2027). Sales tax: an official source that Maryland has no local sales tax (the Comptroller's pages moved; deferred by the owner 2026-12-01); PA's rates (quoted from a page summary) and NY Pub. 718 if a 2026 revision appears; refresh the Q4 2026 rate files each quarter.
  - **NY and benefit recapture (2026-12-01):** new optional `recapture` per filing status, `{start, phase_in, flat_above}`; `recaptureTax` in `web/calc.js` derives each worksheet's Recapture Base and Incremental Benefit from the brackets (fully phased in, all taxable income at its bracket's rate). Tests show the rule reproduces the 2025 IT-201 worksheet amounts within $1.50. NY 2026: § 601 (vii) schedules (3.9% to 10.9%, bases as printed), standard deduction $8,000 / $16,050 (2025 figures, `year: 2025`), no personal exemption, recapture over $107,650 AGI labeled `estimated` because the enacted 2026 recapture text (§ 601(d-5)) wasn't readable. NYC and Yonkers taxes come in M5.
  - **MI (2026-12-01):** 4.25% and $5,900 per person ($11,800 joint), no standard deduction, from Treasury's 2026 withholding guide (Form 446), which the user downloaded.
  - **All pilot states done (2026-12-01).** The other no-tax states (FL, NV, NH, TN, WY) and the remaining states follow in M8.
  - **OH (2026-12-01):** one schedule for all filing statuses: no tax to $26,050, then $332 plus 2.75% (ORC 5747.02 as amended by H.B. 96, for 2026). Exemption per person $2,400 / $2,150 / $1,900 by MAGI (2025 IT 1040 booklet, downloaded by the user; `year: 2025`), none at $500,000 or more (2026 statute limit). $20 exemption credit per person when MAGI less exemptions is under $30,000 (plan 13.10). The joint filing credit doesn't apply to a single-earner couple. "Or more" and "less than" limits are written as $0.01 below the dollar figure, since the steps use "over".
- **M2 metros and wages (2026-12-01):**
  - `pipeline/wages.py` (copied from time-to-afford, inputs now carry a license) reads the May 2025 OEWS file into `data/wages.json`.
  - `pipeline/metros.py` reads the Census List 1 delineation file (July 2023) and `data/wages.json` into `web/data/metros.json`: each metro's name, states (title order), default state (the first, the first principal city's state, plan 13.7) and OEWS median hourly wage. 393 metros, 43 spanning states, all with a median wage. The build fails if a title's states differ from its counties' states.
  - `wageFor(entry, metro)` in `web/calc.js`: entered hourly, or annual ÷ 2,080, else the metro median, labeled `source: "metro_median"` (plan 13.2).
  - Pipeline now needs `certifi`, `pandas` and `openpyxl`, as in time-to-afford.
  - The 6 Puerto Rico metros have no state income tax table; deciding how to show them is open (M8).
- **M3 property tax (2026-12-01):** `pipeline/property_tax.py` reads ACS 2025 1-year B25103 (median real estate taxes paid) and B25077 (median home value) into `web/data/property_tax.json`: both inputs `observed`, the rate (taxes ÷ value) `estimated`, for all 393 metros (the national file costs nothing extra; the build plan scheduled the other 383 for M8). Parsing helpers copied from time-to-afford's rent.py. `propertyTax(housing, metro)` in `web/calc.js`: renters $0 (plan 13.5); owners pay the rate on the metro median or an entered home value. New York and San Jose have taxes paid top-coded at "$10,000 or more", so their rate is a labeled lower bound (see Decisions); Guayama, PR is missing. Pilot values are listed in DATA.md.
- **M4 sales tax, pilot metros (2026-12-01):** `pipeline/sales_tax.py` writes `web/data/sales_tax.json`: for each pilot metro and each state it spans (for the state picker), the combined state and local general sales tax rate, population-weighted (Census Vintage 2025 sub-county estimates). Within a county, each incorporated place gets its own rate and the unincorporated balance the county's rate. Tier `estimated` with a per-state `sales_weighted_xx` method; `observed` with the source's method where every part has the same rate (DE, OR, MD, MI, KY, IN, NJ).
  - Rates: WA, TX, MO and KS from the revenue departments' Q4 2026 rate files (downloaded; city-level). The other pilot states are hand-entered YAML in `data/sales/2026/state-xx.yml` (`default`, `counties` by FIPS, `places` exceptions by Census place FIPS): OH county and COTA rates (Q4 2026, page saved by the user), NY Pub. 718 (effective March 1, 2025, the current revision; Yonkers 8.875%), PA (6%, Philadelphia 8%), NJ 6.625%, MD/MI/KY 6%, IN 7%, DE and OR 0%.
  - Left out: special districts (TX ESDs and other SPDs except where they cover a whole city or county; MO CIDs/TDDs; KS CIDs/TDDs; WA tribal areas), the parts of King, Pierce and Snohomish outside Sound Transit (the RTA rate is used), lower food rates (MO, KS), and NJ's Salem County and UEZ half rates (they depend on the store, not the buyer's home).
  - Places matched by name (MO by name via the DOR breakdown report, then code; Missouri's city codes aren't always Census FIPS). Unmatched places get the county rate and are listed; the build fails over 1% of a state side's population. Now: 9 unmatched, the largest Shoreacres TX (1,535).
  - Pilot rates: New York NY 8.785% / NJ 6.625%; Philadelphia PA 6.743% / NJ 6.625% / DE 0% / MD 6%; Columbus 7.653%; Detroit 6%; Baltimore 6%; Louisville KY 6% / IN 7%; Kansas City MO 8.427% / KS 9.256%; Portland OR 0% / WA 8.472%; Seattle 10.130%; Houston 7.835%.
  - `salesTax(spending, rate)` in `web/calc.js`: null until spending is entered (plan 13.6), else spending × rate, with `approximate` when the rate is `estimated`.
- **M5 local income tax, pilot metros (done 2026-12-07):**
  - New table kind `local_income_tax` (`data/tax/2026/local-*.yml`, validated, snapshot-hashed and bundled by `taxtables.py`): `covers` (state; city by Census place FIPS, counties by FIPS, or the whole state), `base` (wages, or the state's taxable income), per filing status `brackets`, optional `exemption` (wages base), `flat_amount` and `flat_amount_income_floor`.
  - 23 tables: NYC; Wilmington (1.25%); Kansas City MO (1%); Louisville (2.2% of wages, 2025 Form OL-3); Philadelphia (3.7375%, the average of the two 2026 rates, `estimated`); Columbus; Detroit; 8 Maryland counties; 4 Indiana counties; Metro SHS, Multnomah PFA and the Portland Arts Tax; Oregon's statewide transit tax (0.1% of wages, a state tax kept here). Figures and sources in DATA.md.
  - `pipeline/local_tax.py` writes `web/data/local_tax.json`: per pilot metro and state side, the principal city (first title city in that state per OMB List 2: Wilmington for DE, Camden for NJ, none for Philadelphia's MD side), the applicable jurisdictions with weights (1 for statewide or principal-city taxes; county population share for county taxes) and status `listed` / `none_listed`.
  - `localTableTax` and `localIncomeTax(tables, side, wage, status, stateTaxable)` in `web/calc.js`; state-taxable-income bases take the state's `taxableIncome` (Oregon's needs federal tax, M6).
  - Louisville, Kansas City MO and Wilmington came from documents the user downloaded (the sites block automated fetches). Still to confirm: Columbus City Schools has no school district income tax.
- **M6 burden calculation (2026-12-07):** `burden(inputs, data)` in `web/calc.js` combines the parts: wage (entered or metro median), federal income tax and FICA, state income tax (given the federal tax, for Oregon), local income tax (on the state's taxable income where the table says so, so federal -> Oregon -> Portland's SHS/PFA/Arts taxes chain), property tax and sales tax. Each component has an amount and a status (`ok`, `needs_input`, `not_yet_covered`, `missing`) plus flags (`lowerBound`, `approximate`, `principalCity`). Returns a full `total` and a `stateAndLocal` subtotal, each with amount, effective rate, hours per month, `complete`, `excludes` and `lowerBound`, and a `context` (state used and whether it's the default, wage and its source, filing status, one earner, housing, tax year 2026, ACS 2025, tier `scenario`). Tests: Columbus and Portland worked by hand, every pilot metro and state side, and partial / lower-bound / uncovered / Puerto Rico cases.
- **M7 front end (2026-12-07):** `web/index.html` + `app.js` (calculator), `methodology.html` + `methodology.js`, `ui.js` (tier badges, method panels, parsing and formatting; adapted from time-to-afford), `names.js` (state and component names), `styles.css` (time-to-afford's base plus additions). Inputs: metro (pilot only), state (only for multi-state metros), wage (hourly or annual, blank = metro median), filing status, rent or own with optional home value, taxable spending. Results: state-and-local and all-taxes cards (dollars, effective rate, hours a month, partial and "at least" labels), a context line, and a breakdown table with tier badges, notes and "How is this calculated?" panels. `burden()` components now carry `tier` and `methods`. The methodology page builds its local-tax list, exemption-credit states, lower-bound metros and sources from the data files. Checked in Chrome: the Columbus test case matches ($14,445, 23.1%, 40.1 hours), plus New York's lower bound, Philadelphia's DE side, Portland, a bad wage entry, and no overflow at 390px.
- Check tables and rebuild the site bundle: `.venv/bin/python pipeline/taxtables.py --build` (add `--update-snapshot` after a deliberate table change)
- Build property tax: `.venv/bin/python pipeline/property_tax.py` (downloads the ACS files on first run)
- Build sales tax: `.venv/bin/python pipeline/sales_tax.py` (downloads the rate and population files on first run; needs List 1 from the metros build)
- Build local tax weights: `.venv/bin/python pipeline/local_tax.py` (after the tables and sales tax inputs; downloads List 2 on first run)
- Build metros: `.venv/bin/python pipeline/wages.py --file data/raw/oesm25ma.zip && .venv/bin/python pipeline/metros.py` (downloads List 1 on first run)
- Setup: `uv venv .venv && uv pip install -p .venv -r pipeline/requirements.txt`
- Tests: `.venv/bin/pytest pipeline` and `cd web && node --test tests/`
- Local preview: `python3 -m http.server -d web` and open http://localhost:8000

## Decisions

Full list in plan section 13. In short:

- **Architecture:** static site, same shape as time-to-afford. A Python pipeline writes JSON; plain HTML, CSS and JavaScript with no framework, build step or npm packages. All tax math runs in the browser in `web/calc.js`.
- **Tiers:** every value carries `tier` (`observed`, `estimated`, `scenario`), a `method` key into a `methods` table, and source, license and as-of fields, as in time-to-afford.
- **Deductions:** standard deduction and personal exemption only; no itemized deductions, SALT deduction or credits.
- **Wage:** user-entered (hourly, or annual ÷ 2,080), otherwise the metro's OEWS median hourly wage, clearly labeled.
- **Filing status:** Single (default) or Married filing jointly.
- **Tax year:** 2026, with ACS 2025 1-year data; the mismatch is labeled.
- **Renters:** $0 property tax, with a note that some may be passed through in rent.
- **Taxable spending:** required for sales tax; no default.
- **Metros spanning states:** state picker within the metro, defaulting to the principal city's state.
- **Local income tax:** county-level taxes population-weighted; city-level taxes at the principal city's rate, labeled.
- **Coverage:** 10-metro pilot, then all 393 ACS 1-year metros for the base components, then sales and local income tax state by state ("not yet covered" until done).
- **Personal exemption credits (decided 2026-11-20):** where a state gives its personal exemption as a credit (e.g. California), it is applied as part of the personal exemption, an exception to excluding credits; the methodology page lists those states (plan 13.10).
- **One earner (decided 2026-11-20):** the wage is one earner's pay; Married filing jointly means a single-earner couple, so FICA and the Social Security wage base apply to that one wage. Labeled in results; a second-earner input may come later (plan 13.11).
- **Prior-year fallback (decided 2026-11-20):** where a state hasn't published a 2026 figure, the 2025 figure is used as is and labeled; each value records its year (plan 13.12, amends 13.4).
- **Tax tables are hand-entered YAML (decided 2026-11-20),** not downloaded, because tax law comes as PDFs, worksheets and statutes. YAML lets each figure carry a comment citing its page or line. The pipeline validates them and hashes their parsed content for the snapshot test.
- **Top-coded property taxes (decided 2026-12-01):** where the Census reports a metro's median taxes paid only as "$10,000 or more" (2025: New York, San Jose), the rate is shown as a lower bound, $10,000 ÷ median home value, with status `lower_bound` and its own method. `propertyTax` returns `lowerBound: true`, and the site must show the amount as "at least $X" with a note that the Census caps reported taxes at $10,000. An exception to showing special values as missing, because the bound is what the data says.
- **Partial totals and a state-and-local subtotal (decided 2026-12-07):** when a component has no amount (sales tax before spending is entered, a component not yet covered, missing data), totals are shown for what is available and labeled with what they leave out; a lower-bound property tax makes them "at least". Besides the full total (federal + FICA + state + local + property + sales, build plan M6), a state-and-local subtotal (state, local, property, sales) gets its own effective rate and hours, since the site's purpose is state and local burden; this adds to the build plan's single total. Hours of work per month = annual total ÷ 12 ÷ hourly wage.
- **Pilot-only picker; state-and-local leads (decided 2026-12-07):** the metro picker lists only the 10 pilot metros until M8 opens all 393; the state-and-local card comes first, the all-taxes card beside it.
- **Privacy:** user inputs never leave the browser or go into URLs.
- **License:** MIT for code; data under each source's terms (DATA.md).
- **Hosting:** GitHub Pages via `.github/workflows/pages.yml`, tests first, publishing `web/` without tests and `package.json`.

## To-do

- [x] M0: Scaffolding
- [x] M1: Data schema (tiers, tax year, filing status, snapshot-hash test)
- [x] M2: Federal, FICA and state income tax, with worksheet tests; metro-to-state mapping; wage fallback
  - [x] Federal income tax and FICA (2026), tested against IRS figures
  - [x] State income tax (pilot states; the rest in M8) (and list which states give exemption credits): 17 done (AK, SD, TX, WA, PA, KY, IL, IN, NJ, KS, MO, DE, MD, OR, NY, MI, OH); exemption-credit states found so far: IA, UT, DE, OR, OH
  - [x] Metro-to-state mapping
  - [x] Median-wage fallback (OEWS)
- [x] M3: Property tax (ACS B25103 ÷ B25077), all 393 metros (New York and San Jose as lower bounds)
- [x] M4: Sales tax, pilot metros
- [x] M5: Local income tax, pilot metros
- [x] M6: Burden calculation
- [x] M7: Front end and methodology page
  - Show partial totals with what they leave out (e.g. "excludes sales tax: enter taxable spending"), the state-and-local subtotal beside the full total, and "at least" for lower-bound totals.
  - Label city taxes "principal city rate; suburbs may differ"; show "none listed" where no local tax applies.
  - Label sales tax as an approximation when `approximate`; show "Enter taxable spending to calculate" until spending is entered.
  - Show `lowerBound` property tax as "at least $X" with the Census $10,000 cap note; list the lower-bound metros on the methodology page.
- [ ] M8: National base, all 393 metros
- [ ] M9: State-by-state rollout of sales and local income tax
- [x] Enable GitHub Pages for the repo (first deploy succeeded 2026-11-20)

## Open questions

See plan section 12.
