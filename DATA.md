# Data sources and terms

Only public or clearly licensed sources are used, preferring primary government sources (plan section 9). Every value carries a tier (`observed`, `estimated`, `scenario`), a method, a tax year where relevant, and an as-of date. Missing data is shown as missing.

**"Checked"** means the URL, table or series ID, and terms were confirmed on the publisher's own site on the date shown. Anything not yet confirmed is marked **UNVERIFIED**.

## In use

### IRS: federal income tax, tax year 2026 (`data/tax/2026/federal.yml`)
- **Publisher:** Internal Revenue Service
- **Primary source:** Rev. Proc. 2025-32 (https://www.irs.gov/pub/irs-drop/rp-25-32.pdf), section 4.01 (tax rate tables: Table 1 for married filing jointly, Table 3 for unmarried individuals) and section 4.14 (standard deduction). The tests check that tax at every threshold equals the "$X plus Y% of the excess" base amount printed in section 4.01.
- **Cross-check:** IR-2025-103, Oct. 9, 2025 (https://www.irs.gov/newsroom/irs-releases-tax-inflation-adjustments-for-tax-year-2026-including-amendments-from-the-one-big-beautiful-bill): same thresholds and standard deductions; states that the personal exemption remains $0. The page is labeled "Historical Content" but covers tax year 2026.
- **Checked 2026-11-20** on irs.gov.
- **Terms:** U.S. government work (17 U.S.C. § 105). **UNVERIFIED:** no IRS page on reuse of its content was found (irs.gov/copyright returns 404).
- **Attribution text:** "Source: Internal Revenue Service"

### IRS: FICA, 2026 wages (`data/tax/2026/fica.yml`)
- **Publisher:** Internal Revenue Service
- **Sources:** Topic no. 751 (https://www.irs.gov/taxtopics/tc751; page updated 2026-11-09): employee Social Security 6.2%, Medicare 1.45%, and "For earnings in 2026, this base limit is $184,500." Additional Medicare Tax Q&A (https://www.irs.gov/businesses/small-businesses-self-employed/questions-and-answers-for-the-additional-medicare-tax): rate 0.9%, thresholds $200,000 single and $250,000 married filing jointly.
- **Checked 2026-11-20** on irs.gov.
- **Not confirmed with the original publisher:** SSA's wage base page (https://www.ssa.gov/oact/cola/cbb.html) refused automated access (HTTP 403), so the $184,500 wage base is the IRS's statement of it. Whether the Additional Medicare thresholds are indexed for inflation wasn't confirmed; the 2026 values are used as published.
- **Terms:** as for the IRS entry above.
- **Attribution text:** "Source: Internal Revenue Service"

### State revenue departments and statutes: state income tax (`data/tax/2026/state-*.yml`)
Checked 2026-11-20. Each table's YAML header quotes its sources, and its `methods` entries carry URLs. A `year: 2025` value is a prior-year fallback (plan 13.12). **Reuse terms:** the sites show copyright notices, often "All rights reserved", but none of their terms pages were reviewed (**UNVERIFIED**). Only the tax figures, which are facts of law, are used.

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
| MI | 2026 | Treasury 2026 Withholding Guide (Form 446, Rev. 02-26; downloaded by the user, michigan.gov refuses automated fetches); MCL 206.30, 206.51 | 4.25%, $5,900 per person |
| NY | 2026 brackets; standard deduction 2025 | Tax Law § 601(a)(1)(vii), (c)(1)(vii) (nysenate.gov); 2025 IT-201 instructions (line 34 table; tax computation worksheets over $107,650) | Recapture rule checked against the 2025 worksheets; applied to 2026 rates as `estimated`. **Recheck** against the 2026 worksheets |

**Not yet entered:** OH. tax.ohio.gov returns 404 to automated fetches; ORC 5747.02 and 5747.025 were read on codes.ohio.gov, but the 2026 indexed exemption amounts are not in the statute. The 2026 employer withholding percentage method (effective Aug. 1, 2026, downloaded by the user) uses its own approximation ($650 per exemption, 1.6% / 2.99% / 3.4%) and doesn't give the return's figures. Needs the IT 1040 instructions.

### BLS Occupational Employment and Wage Statistics (OEWS): wage fallback (`pipeline/wages.py` → `data/wages.json`)
- **Publisher:** U.S. Bureau of Labor Statistics
- **URL:** https://www.bls.gov/oes/ (data file: `https://www.bls.gov/oes/special-requests/oesm25ma.zip`, the same file time-to-afford uses)
- **Table / series:** `MSA_M2025_dl.xlsx`; occupation `00-0000` (all occupations); field `H_MEDIAN`. May 2025 reference period. All 393 metros have a median.
- **Terms:** checked 2026-11-09 for time-to-afford on the BLS copyright page (https://www.bls.gov/opub/copyright-information.htm): public domain; cite BLS.
- **Attribution text:** "Source: U.S. Bureau of Labor Statistics, OEWS"

### Census Bureau / OMB: metro delineation (`pipeline/metros.py` → `web/data/metros.json`)
- **Publisher:** U.S. Census Bureau, from OMB Bulletin 23-01 (July 2023 delineations), the definitions ACS 2025 and OEWS May 2025 both use.
- **URL:** https://www2.census.gov/programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx (List 1: CBSAs, counties and states). Downloaded 2026-12-01.
- **Use:** 393 metropolitan statistical areas (387 in the states and DC, 6 in Puerto Rico); 43 span more than one state. The states list and default state come from the CBSA title (first state = first principal city's state, plan 13.7); the build checks the title's states equal the counties' states.
- **Terms:** U.S. government work (17 U.S.C. § 105). **UNVERIFIED:** no Census reuse page was reviewed for this file.
- **Attribution text:** "Source: U.S. Census Bureau, OMB metropolitan delineations (July 2023)"

## Planned

All **UNVERIFIED**: URLs, table IDs and terms must be checked on the publisher's site before use.

- **State revenue departments:** income tax tables for the remaining states; sales tax rate files.
- **Local jurisdictions:** ordinances and rate notices for local income taxes (plan section 5).
- **Census ACS 1-year (2025):** B25103 median real estate taxes paid, B25077 median home value.
- **Census:** county population estimates for weighting county-level taxes (M5).
