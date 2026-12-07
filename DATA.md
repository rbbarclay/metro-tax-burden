# Data sources and terms

Only public or clearly licensed sources are used, preferring primary government sources (plan section 9). Every value carries a tier (`observed`, `estimated`, `scenario`), a method, a tax year where relevant, and an as-of date. Missing data is shown as missing.

**"Checked"** means the URL, table or series ID, and terms were confirmed on the publisher's own site on the date shown. Anything not yet confirmed is marked **UNVERIFIED**.

## In use

### IRS: federal income tax, tax year 2026 (`data/tax/2026/federal.yml`)
- **Publisher:** Internal Revenue Service
- **Primary source:** Rev. Proc. 2025-32 (https://www.irs.gov/pub/irs-drop/rp-25-32.pdf), section 4.01 (tax rate tables: Table 1 for married filing jointly, Table 3 for unmarried individuals) and section 4.14 (standard deduction). The tests check that tax at every threshold equals the "$X plus Y% of the excess" base amount printed in section 4.01.
- **Cross-check:** IR-2025-103, Oct. 9, 2025 (https://www.irs.gov/newsroom/irs-releases-tax-inflation-adjustments-for-tax-year-2026-including-amendments-from-the-one-big-beautiful-bill): same thresholds and standard deductions; states that the personal exemption remains $0. The page is labeled "Historical Content" but covers tax year 2026.
- **Checked 2026-11-20** on irs.gov.
- **Terms:** U.S. government work (17 U.S.C. § 105); the tax figures are also facts of law, not copyrightable (owner decision 2026-12-01). No IRS page on reuse of its content was found (irs.gov/copyright returns 404).
- **Attribution text:** "Source: Internal Revenue Service"

### IRS: FICA, 2026 wages (`data/tax/2026/fica.yml`)
- **Publisher:** Internal Revenue Service
- **Sources:** Topic no. 751 (https://www.irs.gov/taxtopics/tc751; page updated 2026-11-09): employee Social Security 6.2%, Medicare 1.45%, and "For earnings in 2026, this base limit is $184,500." Additional Medicare Tax Q&A (https://www.irs.gov/businesses/small-businesses-self-employed/questions-and-answers-for-the-additional-medicare-tax): rate 0.9%, thresholds $200,000 single and $250,000 married filing jointly.
- **Checked 2026-11-20** on irs.gov.
- **Not confirmed with the original publisher:** SSA's wage base page (https://www.ssa.gov/oact/cola/cbb.html) refused automated access (HTTP 403), so the $184,500 wage base is the IRS's statement of it. Whether the Additional Medicare thresholds are indexed for inflation wasn't confirmed; the 2026 values are used as published.
- **Terms:** as for the IRS entry above.
- **Attribution text:** "Source: Internal Revenue Service"

### State revenue departments and statutes: state income tax (`data/tax/2026/state-*.yml`)
Checked 2026-11-20. Each table's YAML header quotes its sources, and its `methods` entries carry URLs. A `year: 2025` value is a prior-year fallback (plan 13.12). **Reuse terms:** the sites show copyright notices, often "All rights reserved". **Decided 2026-12-01 (owner):** only the tax figures are used, and they are facts of law, not copyrightable, so the sites' terms don't restrict them.

| State | Tax year of figures | Sources | Notes |
|---|---|---|---|
| AK | 2026 | tax.alaska.gov Personal Income page | No individual income tax |
| SD | 2026 | dor.sd.gov Individuals → Taxes | No state income tax |
| WA | 2026 | dor.wa.gov Income tax page | No individual income tax; a 9.9% tax on AGI over $1M begins 2028 |
| PA | 2026 (current law) | pa.gov personal income tax page | 3.07%, no deductions. Quotes came from a page summary; **recheck** against PA-40 2026 instructions |
| KY | 2026 | KRS 141.020 (effective 2025-06-27); DOR 2026 standard deduction release; DOR withholding page | The joint-return standard deduction is an assumption (`estimated`) |
| IL | 2026; AGI limit 2025 | IL-700-T 2026; 2025 IL-1040 instructions, Step 4 | |
| NJ | Current schedules (2020 and after) | njtaxratesch.pdf; njit13 Exemptions and Deductions page; 2018-and-after tax table (test rows) | |
| KS | 2025 | 2025 Kansas Individual Income Tax booklet (HTML) | |
| MO | 2025 | DOR year-changes page; 2025 Tax Chart | No personal exemption assumed (`estimated`) |
| TX | 2026 | Texas Constitution Art. 8 § 24-a (statutes.capitol.texas.gov) | No individual income tax |
| IN | 2026 rate; exemption 2025 | in.gov/dor income tax rates page; 2025 IT-40 booklet (SP 265), Schedule 3 | 2.95% per the DOR; EY says 2025 SB 451 moved 2.90% up to 2026. **Recheck** against the 2026 booklet |
| DE | 2026 (statute) | 30 Del. C. §§ 1102, 1108, 1110 (delcode.delaware.gov); 2025 PIT-RES instructions; 2025 tax table | $110 personal credit per person; tested against 2025 tax table rows |
| MD | 2026; joint standard deduction 2025 | Tax-General §§ 10-105, 10-211, 10-217 (mgaleg.maryland.gov); Comptroller tax alert (Dec. 22, 2025); 2026 Employer Withholding Guide | Single standard deduction $3,400 from the withholding guide; **recheck** the joint amount |
| OR | 2026 | DOR 2026 Withholding Tax Formulas (150-206-436, Rev. 12-31-25); ORS 316.085 | Employer publication; **recheck** against the 2026 OR-40 instructions |
| OH | 2026 rate and exemption limit; exemption amounts 2025 | ORC 5747.02, 5747.025, 5747.022 (codes.ohio.gov); 2025 IT 1040 instructions (downloaded by the user; tax.ohio.gov refuses automated fetches) | The statute page's exemption amounts ($2,350 / $2,100 / $1,850) don't match the booklet's ($2,400 / $2,150 / $1,900); the booklet is used. **Recheck** against the 2026 booklet |
| MI | 2026 | Treasury 2026 Withholding Guide (Form 446, Rev. 02-26; downloaded by the user, michigan.gov refuses automated fetches); MCL 206.30, 206.51 | 4.25%, $5,900 per person |
| NY | 2026 brackets; standard deduction 2025 | Tax Law § 601(a)(1)(vii), (c)(1)(vii) (nysenate.gov); 2025 IT-201 instructions (line 34 table; tax computation worksheets over $107,650) | Recapture rule checked against the 2025 worksheets; applied to 2026 rates as `estimated`. **Recheck** against the 2026 worksheets |

### BLS Occupational Employment and Wage Statistics (OEWS): wage fallback (`pipeline/wages.py` → `data/wages.json`)
- **Publisher:** U.S. Bureau of Labor Statistics
- **URL:** https://www.bls.gov/oes/ (data file: `https://www.bls.gov/oes/special-requests/oesm25ma.zip`, the same file time-to-afford uses)
- **Table / series:** `MSA_M2025_dl.xlsx`; occupation `00-0000` (all occupations); field `H_MEDIAN`. May 2025 reference period. All 393 metros have a median.
- **Terms:** checked 2026-11-09 for time-to-afford on the BLS copyright page (https://www.bls.gov/opub/copyright-information.htm): public domain; cite BLS.
- **Attribution text:** "Source: U.S. Bureau of Labor Statistics, OEWS"

### Census ACS 1-year: property tax (`pipeline/property_tax.py` → `web/data/property_tax.json`)
- **Publisher:** U.S. Census Bureau, American Community Survey 2025 1-year estimates (paired with tax year 2026, plan 13.4)
- **Files:** keyless table-based summary files, `https://www2.census.gov/programs-surveys/acs/summary_file/2025/table-based-SF/data/1YRData/acsdt1y2025-b25103.dat` (downloaded 2026-12-01) and `acsdt1y2025-b25077.dat` plus `documentation/Geos20251YR.txt` (copied from time-to-afford's 2026-11-09 download).
- **Tables:** **B25103** `E001` median real estate taxes paid, owner-occupied units (top code 10001 = "$10,000 or more"); **B25077** `E001` median value, owner-occupied units (top code 2000001). Effective rate = B25103 ÷ B25077, tier `estimated` (a ratio of medians).
- **Coverage:** 390 of 393 metros have a rate. **New York** and San Jose have taxes paid top-coded ("$10,000 or more"), so their rate is a lower bound, $10,000 ÷ median home value (New York: at least 1.446%), status `lower_bound`. Guayama, PR is missing from both tables.
- **Checks (2026-12-01):** for all 532 metro and micro areas with complete values, the overall median taxes paid (E001) lies between the with-mortgage (E002) and without-mortgage (E003) medians, as it must. Pilot values (taxes paid / home value / rate): Philadelphia $5,083 / $395,900 / 1.284%; Columbus $4,433 / $347,600 / 1.275%; Detroit $3,658 / $284,200 / 1.287%; Baltimore $4,107 / $419,800 / 0.978%; Louisville $2,337 / $288,400 / 0.810%; Kansas City $3,555 / $331,600 / 1.072%; Portland $5,103 / $575,500 / 0.887%; Seattle $6,511 / $771,100 / 0.844%; Houston $4,913 / $329,000 / 1.493%; New York $10,000 or more / $691,700 / at least 1.446%. **Not yet compared** with data.census.gov.
- **Terms:** U.S. government work (17 U.S.C. § 105); time-to-afford checked the Census terms for the same summary files on 2026-11-09.
- **Attribution text:** "Source: U.S. Census Bureau, American Community Survey"

### Census Bureau / OMB: metro delineation (`pipeline/metros.py` → `web/data/metros.json`)
- **Publisher:** U.S. Census Bureau, from OMB Bulletin 23-01 (July 2023 delineations), the definitions ACS 2025 and OEWS May 2025 both use.
- **URL:** https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx (List 1: CBSAs, counties and states). Downloaded 2026-12-01.
- **Use:** 393 metropolitan statistical areas (387 in the states and DC, 6 in Puerto Rico); 43 span more than one state. The states list and default state come from the CBSA title (first state = first principal city's state, plan 13.7); the build checks the title's states equal the counties' states.
- **Terms:** U.S. government work (17 U.S.C. § 105). **UNVERIFIED:** no Census reuse page was reviewed for this file.
- **Attribution text:** "Source: U.S. Census Bureau, OMB metropolitan delineations (July 2023)"

### State revenue departments and Census: sales tax, pilot metros (`pipeline/sales_tax.py` → `web/data/sales_tax.json`)
Combined state and local general sales tax rates, weighted by population within each metro's counties in each state. Downloaded 2026-12-01 into `data/raw/sales/` unless noted. **Reuse terms:** each site shows a copyright notice; no terms page granting reuse was found. **Decided 2026-12-01 (owner):** only the rates are used, and they are facts of law, not copyrightable, so the sites' terms don't restrict them. Kansas's terms of service say "Some of the information may be protected by copyright" and that the user "must assume any and all responsibility for obtaining appropriate permission". **Decided 2026-12-01 (owner):** keep using the file; tax rates are facts of law and not copyrightable, and only the rates are taken.

| State | Source | Rates in effect | Notes |
|---|---|---|---|
| WA | DOR location codes and rate tables, `https://dor.wa.gov/sites/default/files/2026-08/Rates_26Q4.zip` (`Name, Code, State, Local, RTA, Rate`) | Oct 1 - Dec 31, 2026 | Codes CC00 = unincorporated county; codes 40-42 (outside Sound Transit) left out. Footer: "All rights reserved." |
| TX | Comptroller city rate file, `https://comptroller.texas.gov/taxes/sales/docs/city-rates.xlsx` (sheet Oct26) | Oct 2026 | `TotalTax` includes the 6.25% state rate. Unincorporated: most common rate of the county's unincorporated communities |
| MO | DOR Jurisdiction and Total Rate Database Q4 2026 (`dor-jurisdiction-total-rate-q4-2026.xlsx`); city names from the Q4 2026 Tax Rates Breakdown report | Q4 2026 | `Sales` column (combined); jurisdiction codes ending `-000` |
| KS | DOR Publication 1700, `https://www.ksrevenue.gov/pdf/pub17001026.xlsx` (no longer a PDF) | Oct 1, 2026 | `Total Tax Rate Non Food`; rows flagged "Special Districts" left out. Saved by the fetch tool on 2026-12-01 |
| OH | "Sales and Use Tax Rates by County - October 1, 2026 - December 31, 2026" (tax.ohio.gov; saved by the user, the site refuses automated fetches) | Q4 2026 | County and COTA transit-area rates, hand-entered |
| NY | Publication 718 (2/25), `https://www.tax.ny.gov/pdf/publications/sales/pub718.pdf` | Mar 1, 2025 (current revision) | Hand-entered |
| PA | pa.gov Sales, Use and Hotel Occupancy Tax page | 2026 | 6%, +1% Allegheny, +2% Philadelphia; quoted from a page summary, **recheck** |
| NJ | Tax Topic Bulletin S&U-4 (Rev. 07/22) | Current | 6.625%. Salem County half rate (in-person goods sales at Salem County stores) and UEZ rate not applied |
| MD | Tax-General § 11-104(a) (mgaleg.maryland.gov) | Current | 6%; "no local sales tax" not confirmed from an official page (**UNVERIFIED**) |
| MI | MCL 205.52 (legislature.mi.gov) | Current | 6% |
| KY | revenue.ky.gov Sales & Use Tax page | Current | 6%; "There are no local sales and use taxes in Kentucky." |
| IN | in.gov/dor sales tax page | Current | 7% |
| DE | Division of Revenue Exemption Certificates page (revenue.delaware.gov) | Current | 0%: "There are no state or local sales taxes in Delaware" (checked 2026-12-01) |
| OR | oregon.gov/dor Sales tax page | Current | 0%: "Oregon doesn't have a general sales or use/transaction tax." |

- **Weights:** Census Vintage 2025 sub-county population estimates, `https://www2.census.gov/programs-surveys/popest/datasets/2020-2025/cities/totals/sub-est2025.csv` (SUMLEV 050 county totals, 157 places within counties; the balance is total minus places). U.S. government work.
- **Checks (2026-12-01):** spot rates match the source files (Seattle 10.55%, Houston 8.25%, unincorporated Harris 7.25%, Olathe 9.475%, Kansas City MO in Jackson County 8.975%, Vancouver WA 8.9%). 9 small places are unmatched (largest: Shoreacres TX, 1,535 people) and use their county's rate.
- **Attribution text:** "Sources: state revenue departments; U.S. Census Bureau"

### Local income taxes, pilot metros (`data/tax/2026/local-*.yml` → bundle; `pipeline/local_tax.py` → `web/data/local_tax.json`)
Hand-entered tables, one per jurisdiction, each quoting its source in the YAML header. Fetched 2026-12-07. **Reuse terms:** as for the state tables, only tax figures are used, which are facts of law, not copyrightable (owner decision 2026-12-01).

| Jurisdiction | Base | 2026 figures | Source |
|---|---|---|---|
| New York City | NY taxable income | 3.078% / 3.762% / 3.819% / 3.876% (single over $12,000 / $25,000 / $50,000; joint $21,600 / $45,000 / $90,000) | 2025 IT-201 instructions p. 40; Tax Law § 1304(a) (rates since 2017, × 1.14 additional tax) |
| Philadelphia | Wages | 3.7375%: average of 3.74% (from July 1, 2025) and 3.735% (from July 1, 2026), `estimated` | phila.gov Wage Tax (employers) |
| Columbus | Wages | 2.5% | columbus.gov Income Tax Division, General Income Tax Information |
| Detroit | Wages less $600 per person | 2.4% | detroitmi.gov Income Tax Information ("2013 and subsequent years ... unless otherwise notified"); **recheck** against the 2026 return |
| Maryland counties (Baltimore metro; Cecil for Philadelphia's MD side) | MD taxable income | Baltimore City, Baltimore Co., Howard, Queen Anne's 3.20%; Harford 3.06%; Carroll 3.03%; Cecil 2.74%; Anne Arundel 2.70% / 2.94% / 3.20% (single over $50,000 / $400,000; joint $75,000 / $480,000) | DLS "Local Income Tax Rates in Maryland", CY 2026 column (dls.maryland.gov); Anne Arundel from the Comptroller's 2026 Employer Withholding Guide p. 9 (labeled taxable year 2025; no 2026 change in the Comptroller's alert) |
| Indiana counties (Louisville's IN side) | State taxable income | Clark 2%, Floyd 1.89%, Harrison 1%, Washington 2% | DOR Departmental Notice #1 (R47 / 10-26), effective Oct. 1, 2026, unchanged since Jan. 1 |
| Louisville Metro | Wages (W-2 box 5 or 18; no cap) | 2.2% for residents: 1.45% Louisville Metro and TARC + 0.75% school boards (2025 rates, `year: 2025`) | Form OL-3, Tax Year 2025 (downloaded by the user; louisvilleky.gov refuses automated fetches) |
| Kansas City, MO | Wages | 1% (the April 7, 2026 renewal vote covers 2027 onward) | "Have You Paid Your KCMO Earnings Tax (E-Tax)?" page and earnings tax election flyer (REV 02/26), saved by the user; kcmo.gov refuses automated fetches |
| Wilmington, DE | Wages | 1.25% | Earned Income Tax Regulations of the City of Wilmington, sections 201 and 205 (revised 5/25/2023), downloaded by the user; wilmingtonde.gov refuses automated fetches |
| Metro SHS (Portland) | Oregon taxable income | 1% over $128,000 single / $205,000 joint (indexed from 2026) | portland.gov/revenue/personal-tax |
| Multnomah PFA (Portland) | Oregon taxable income | 1.5% over $125,000 / $200,000, plus 1.5% over $250,000 / $400,000 | portland.gov/revenue/personal-tax |
| Portland Arts Tax | Flat | $50 single / $100 joint at Oregon taxable income of at least $20,000 / $40,000 (Ordinance 192185) | portland.gov/revenue/arts-tax |
| Oregon statewide transit tax | Wages | 0.1% | oregon.gov/dor Statewide Transit Tax page (ORS 320.550) |

- **Unconfirmed:** whether Columbus City Schools levies a school district income tax (tax.ohio.gov).
- **Principal cities:** Census List 2 (`https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list2_2023.xlsx`), downloaded 2026-12-07. U.S. government work.
- **Weights:** Census Vintage 2025 county estimates (as for sales tax).

## Planned

All **UNVERIFIED**: URLs, table IDs and terms must be checked on the publisher's site before use.

- **State revenue departments:** income tax tables and sales tax rates for the remaining states.
- **Local jurisdictions:** local income taxes for the remaining states (plan section 5).
