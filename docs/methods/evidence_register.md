# Evidence register

The evidence register lists facts that were read in their original source and checked twice, independently, against the original. Each row gives the claim, the document, the section or page, a short exact quote, the web address, the date it was read and the legal status. The same file also lists, just as plainly, what is not yet confirmed and what could not be read.

- The full register: [`docs/evidence/register.csv`](../evidence/register.csv), one row per fact, 979 rows. All of them were read on 2026-12-05 or 2026-12-06.
- The evidence library ([evidence.md](evidence.md)) holds the figures the model uses. This register is the reading record behind many of them. The `bears_on` column names the Assumption Ledger entry or the file and line each row speaks to.
- A confirmed row says what a source states. It does not show that a judgement range in the model is right.

## How a fact got in

1. **Original source.** The row cites the text that has legal force or the publisher's own data: the statute, regulation, ordinance, fee schedule, agency data file or report, at its own web address. A summary of another study counts only as a record of what that summary says.
2. **Exact quote.** The quote is copied from the source, not paraphrased. Here it is cut to at most 60 words (40 for reports and plans) at a sentence or table-cell end; a cut quote ends with "…". Open the source for the full passage. For a data file the quote is the header and the rows read, or the column sums taken from them; `section_or_page` says which.
3. **Two independent checks.** Two reviewers each re-opened the source on their own, before seeing the other's verdict. Each compared the quote, the section, the dates, the units, the denominator and the legal status. A row is confirmed only when both agree: either both confirm it as written, or both give the same correction. A corrected row shows the corrected reading, and its `status_note` says so.
4. **Access rules.** Sources were fetched politely, with each site's robots file read first. Commercial code hosts were not read, and a site that refused automated requests was not worked around. Those rows are listed as unavailable.

## What the register holds

| Part | Confirmed | Not yet confirmed | Unavailable | Rows |
|---|---|---|---|---|
| State laws, rules and bills (10 states) and their records | 297 | 34 | 4 | 335 |
| Costs, fees, programs, permits and studies behind the model's ranges | 208 | 34 | 6 | 248 |
| Pennsylvania municipal zoning codes (a random sample of places) | 176 | 8 | 89 | 273 |
| Local parking minimums and single-family-only zoning (sampled places and statewide sources, seven states) | 74 | 3 | 46 | 123 |
| **All** | **755** | **79** | **145** | **979** |

Of the 755 confirmed rows, 18 carry a correction both reviewers made (E-052, E-053, E-055, E-058, E-346, E-420, E-421, E-734, E-861, E-870, E-871, E-873, E-874, E-876, E-882, E-892, E-911, E-951).

### Columns

| Column | Meaning |
|---|---|
| `id` | Row number in this register (E-001 and so on). Other rows refer to a row by this number. |
| `table` | `confirmed`, `not yet confirmed` or `unavailable` |
| `status_note` | Confirmed as written, a corrected reading, or why the row is not confirmed |
| `claim` | The fact, in plain words |
| `jurisdiction` | The state, county, city or township the fact is about |
| `document_title`, `issuing_body` | The document and who issued it |
| `url` | The web address read |
| `section_or_page` | Where in the document the quote is |
| `quote` | The exact words (cut as described above) |
| `effective_date` | When the text took effect, or the period a figure covers, as the source states it |
| `legal_status` | For example effective, enacted, proposed, expired, superseded, adopted, or not applicable (data and reports) |
| `instrument` | Law, fee, fee reduction, grant, loan, tax credit, report, dataset or plan |
| `units`, `denominator` | What a number counts, and out of what |
| `date_read` | The day the source was read |
| `checked_twice` | `yes` when two independent reviews agree; otherwise `no` |
| `bears_on` | The Assumption Ledger entry, data file or document line the fact speaks to |

## Confirmed rows by instrument

Each kind of instrument has its own section, so grants, vouchers, tax credits, loans and fee reductions are never merged into one figure or one list.

### Laws, regulations, ordinances and court decisions (541 rows)

Statutes, administrative rules, bills, municipal zoning codes and court opinions. Public statutes and codes are quoted directly. Bills that are proposed or have lapsed are labelled so in `legal_status`.

By legal status: effective 345; adopted 85; proposed 45; enacted 35; expired 12; superseded 10; not applicable 5; cannot tell 3; funded 1.

| Jurisdiction | Confirmed rows |
|---|---|
| Pennsylvania | 226 |
| Washington | 46 |
| Maine | 45 |
| Michigan | 39 |
| Vermont | 34 |
| Massachusetts | 30 |
| Oregon | 30 |
| Ohio | 29 |
| Wyoming | 28 |
| North Carolina | 25 |
| Minnesota | 6 |
| United States (national) | 2 |
| other | 1 |

### Fee schedules (43 rows)

Published permit, review, connection and impact fees. A fee row records one schedule line; rows are not summed into a per-home total here.

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-039 | Philadelphia city / Philadelphia County | Philadelphia's Department of Revenue says the Development Impact Tax is 1% of construction or improvement costs, paid by every entity applying for a permit for residential new construction … | effective |
| E-040 | Philadelphia city / Philadelphia County | Philadelphia's Development Impact Tax regulations (compiled September 22, 2023) say the tax under Code Chapter 19-4400 is imposed from January 1, 2022 on residential construction and list three … | effective |
| E-422 | Pennsylvania, Philadelphia County / City of Philadelphia | L&I's construction permit fee summary now in force is the version effective October 1, 2026; the earlier version (effective January 1, 2025) differs from it only in the … | effective |
| E-423 | Pennsylvania, Philadelphia County / City of Philadelphia | L&I's building permit fee for new construction is a flat $1,328 for a one- or two-family residence, and for other occupancies $253 for the first 500 sq ft … | effective |
| E-424 | Pennsylvania, Philadelphia County / City of Philadelphia | For a new accessory structure or addition, the one- or two-family building permit fee is $75 for the first 500 sq ft plus $56 per additional 100 sq … | effective |
| E-425 | Pennsylvania, Philadelphia County / City of Philadelphia | A certificate of occupancy costs nothing extra when issued as part of the building permit. | effective |
| E-426 | Pennsylvania, Philadelphia County / City of Philadelphia | The building permit filing fee is $25 for one- or two-family dwellings and $100 for other occupancies, non-refundable and applied toward the final permit fee. | effective |
| E-427 | Pennsylvania, Philadelphia County / City of Philadelphia | Each building permit carries a $3 City surcharge and a $4.50 State surcharge. | effective |
| E-428 | Pennsylvania, Philadelphia County / City of Philadelphia | New-construction plumbing permits cost $284 for the first 7 fixtures plus $25 per added fixture, and $253 for new underground service lines filed as a separate permit. | effective |
| E-429 | Pennsylvania, Philadelphia County / City of Philadelphia | Plumbing for an addition to a one- or two-family residence costs $50 for the first 7 fixtures plus $22.50 per added fixture; other occupancies pay $284 plus $25. | effective |
| E-430 | Pennsylvania, Philadelphia County / City of Philadelphia | The electrical permit is $25 per $1,000 (or fraction) of estimated electrical construction cost, minimum $63 and maximum $18,975. | effective |
| E-431 | Pennsylvania, Philadelphia County / City of Philadelphia | Mechanical (ductwork with appliances) permits are a flat $189 for one- or two-family, and $15.10 per register or diffuser (minimum $189) for other occupancies. | effective |
| E-432 | Pennsylvania, Philadelphia County / City of Philadelphia | Fire sprinkler installation is $189 (one- or two-family) or $15.10 per head with a $189 minimum (other occupancies); a fire backflow device is $158 each and a standpipe … | effective |
| E-433 | Pennsylvania, Philadelphia County / City of Philadelphia | Site preparation (earth movement) permits are $126 up to 15,000 sq ft plus $6.30 per added 1,000 sq ft (maximum $6,325), and an excavation site permit is $103 … | effective |
| E-434 | Pennsylvania, Philadelphia County / City of Philadelphia | The zoning permit fee for new construction is $189 for one- or two-family and $632 for other occupancies. | effective |
| E-435 | Pennsylvania, Philadelphia County / City of Philadelphia | Zoning adds $189 per use for other than single-family new construction or addition (and family or group daycare). | effective |
| E-436 | Pennsylvania, Philadelphia County / City of Philadelphia | Zoning Board of Adjustment applications (variance or special exception) cost $125 per property for existing one- or two-family dwellings and for affordable housing projects, $811 for all others … | effective |
| E-437 | Pennsylvania, Philadelphia County / City of Philadelphia | The Planning Commission's Civic Design Review has no separate charge: the zoning permit fee includes it. | effective |
| E-438 | Pennsylvania, Philadelphia County / City of Philadelphia | The Water Department charges $1,795 at submission of a Conceptual Stormwater Management Plan, $260 per hour of post-construction plan review, and $420 for the final inspection. | effective |
| E-440 | Pennsylvania, Philadelphia County / City of Philadelphia | Every utility plan submitted for building permit approval pays a $365 Water Department review fee (community gardens exempt). | effective |
| E-441 | Pennsylvania, Philadelphia County / City of Philadelphia | Water service ferrule connections (3/4 to 2 inch) installed by the Water Department cost $245 (3/4"), $280 (1"), $345 (1.5") and $455 (2") in regular hours; the owner … | effective |
| E-442 | Pennsylvania, Philadelphia County / City of Philadelphia | Connections of 3 inches and larger are made by a Department-installed valve: $14,950 for 3-4 inch, $16,205 for 6-8 inch, $19,890 for 10-12 inch (regular hours). | effective |
| E-443 | Pennsylvania, Philadelphia County / City of Philadelphia | Furnishing and setting a water meter with its interface unit costs $360 for 5/8", $510 for 1", $1,385 for 1.5" or 2", and $6,190 for a 4" fire … | effective |
| E-444 | Pennsylvania, Philadelphia County / City of Philadelphia | A sewer connection permit costs $375 for a 5 or 6 inch connection, $560 for an 8 inch saddle and $665 for an 8 inch wye; an extra … | effective |
| E-445 | Pennsylvania, Philadelphia County / City of Philadelphia | Streets Department fees for permits to break streets and footways are $550 for the first two square yards of paved street plus $145 per added square yard, $50 … | effective |
| E-446 | Pennsylvania, Philadelphia County / City of Philadelphia | Philadelphia's Development Impact Tax is 1% of construction or improvement costs, owed by every entity applying for a building permit for residential new construction over $15,000, paid half … | effective |
| E-448 | Pennsylvania, Philadelphia County / City of Philadelphia | For new construction the DIT base is the City's per-square-foot cost table (locally adjusted ICC values) by construction type: one- and two-family VA $94.75, VB $89.15; multiple family … | effective |
| E-461 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh charges a residential certificate of occupancy fee of $130 and a commercial one of $575 (2026). | adopted |
| E-462 | Pennsylvania, Allegheny County, City of Pittsburgh | Every Pittsburgh PLI permit also carries a $4.50 state training fund fee, a $5.00 document retention fee and a technology fee of $2 to $25 set by the … | adopted |
| E-463 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh's City Planning zoning review fee is $50 for 1-2 unit residential and $100 for commercial including 3+ unit residential, plus a large-development surcharge of $1 (residential) or … | adopted |
| E-464 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh's 2026 schedule lists conditional planning-review fees: Planning Commission hearing $1,350, Zoning Board of Adjustment $400, pre-application meeting $250, administrator exception $100. | adopted |
| E-465 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh's Department of Mobility and Infrastructure charges right-of-way review and permit fees that a new building may trigger, e.g. ROW plan review for new construction $2,000, site plan … | adopted |
| E-466 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh's 2026 schedule has no transportation impact fee line, and no PLI or City Planning impact fee; the City is not in PennDOT's 2007 list of municipalities with … | adopted |
| E-467 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh charges a flat $250 stormwater post-construction fee for each permit (2026). | adopted |
| E-471 | Pennsylvania, Allegheny County | Allegheny County Health Department's plumbing fee schedule (effective January 1, 2023) charges plan fees by fixture count ($80 for 0-5 fixtures, $117 for 6-50, $218 for 51-100) plus … | effective |
| E-472 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh Water's permits page states a $40 residential permit fee and a typical single-family tap connection and meter cost of $570 (1-inch service, 5/8-inch meter), and says larger … | effective |
| E-473 | Pennsylvania, Allegheny County, City of Pittsburgh | Pittsburgh Water's PUC tariff (water, Supplement 18, effective March 8, 2026) sets development permit fees (availability letter $40, tap-in plan review $420, private construction of public facilities plan … | effective |
| E-474 | Pennsylvania, Allegheny County, City of Pittsburgh | The PUC found, on stipulated facts, that PWSA's tariff from March 1, 2019 to January 12, 2022 charged a tapping fee of $2,978 per EDU (collection $1,701, capacity … | superseded |
| E-475 | Pennsylvania, Allegheny County, City of Pittsburgh | The PUC records that PWSA's 2022 tariff, in effect from January 13, 2022, eliminated tap-in (tapping) fees and raised usage rates instead. | effective |
| E-482 | Pennsylvania, Butler County, Township of Cranberry | Cranberry Township's Fee Resolution 2025-79 sets its transportation impact fee at $2,275 per p.m. peak hour trip for approvals after June 5, 2025. | effective |
| E-483 | Pennsylvania, Butler County, Township of Cranberry | Cranberry Township's sewer tap fee is a customer facilities fee of $182, a capacity part of $2,478 and a collection part of $26, each per EDU, with each … | effective |
| E-484 | Pennsylvania, Butler County, Township of Cranberry | Cranberry Township's water tap fee adds a connection fee and a customer facilities (meter) fee by size to a capacity part of $1,197 and a distribution part of … | effective |
| E-485 | Pennsylvania, Butler County, Township of Cranberry | Cranberry Township charges a recreation fee-in-lieu of $1,022 per new residential dwelling. | effective |

### Fee reductions (3 rows)

Waivers and exemptions from fees, kept apart from the fee schedules themselves.

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-292 | Washington | Places may exempt low-income housing from impact fees: up to 80 percent without backfilling from other public funds, or a full waiver with the rest paid from non-impact-fee … | effective |
| E-450 | Pennsylvania, Philadelphia County / City of Philadelphia | DPD's certification documents state the § 19-4401(3)(d) DIT exemption covers (1) rental projects funded in whole or part by a City loan or grant (City includes City or … | effective |
| E-530 | City of Portland, Oregon, place GEOID 4159000 | Portland Ordinance 192082 (passed July 16, 2025) temporarily exempts most new housing units from system development charges (about $20,000 per unit on average) for permits issued from Aug … | effective |

### Grants (4 rows)

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-142 | Ohio, FIPS 39 | The Residential Economic Development District (REDD) grant program under R.C. 122.636 was appropriated $10,000,000 for fiscal 2026 and $15,000,000 for fiscal 2027; the department reports more than $9 … | funded |
| E-548 | United States | A HOME participating jurisdiction may spend no more than 10 percent of its fiscal-year basic formula allocation (plus threshold funds) on administration and planning. | effective |
| E-549 | United States | CDBG grantees may spend no more than 20 percent of a grant on planning and program administration. | effective |
| E-553 | California | CalHFA's ADU Grant Program gave grants up to $40,000 to reimburse predevelopment and non-recurring closing costs of an ADU, and its latest round was fully allocated on December … | expired |

### Loans (3 rows)

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-141 | Ohio, FIPS 39 | The Residential Development Revolving Loan Program lends to small counties, townships and municipalities for infrastructure serving new single-family subdivisions … | funded |
| E-554 | United States | Fannie Mae's Selling Guide lets lenders count rental income from one existing ADU on a one-unit principal residence, for purchase or limited cash-out refinance only, capped at 30% … | effective |
| E-555 | United States | For a purchase, Fannie Mae has lenders count 75% of monthly gross rent as net rental income before subtracting the property's PITIA. | effective |

### Tax credits (5 rows)

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-201 | Michigan, FIPS 26 | HB 6084 of 2026 would give a nonrefundable state income tax credit of 20% of the cost of building an ADU on the taxpayer's principal-residence property, with carryforward … | proposed |
| E-210 | Michigan, FIPS 26 | MCL 125.1422e, added by 2026 PA 23 (SB 966, effective July 21, 2026), creates a state housing opportunity tax credit run by MSHDA for federal-LIHTC-eligible projects placed in … | enacted |
| E-546 | United States | The federal compliance period is 15 taxable years, and the extended use period runs to at least 15 years after the compliance period ends, so the federal minimum … | effective |
| E-547 | Pennsylvania | PHFA requires each tax-credit development to record a Restrictive Covenant that runs 40 years, longer than the federal 30-year minimum. | adopted |
| E-551 | Philadelphia, PA | Under Ordinance 1456-A as amended (Phila. | effective |

### Tax abatements (2 rows)

Philadelphia's property tax abatement for new homes lowers a tax bill for a fixed number of years. It is recorded with the tax-credit instrument in the source records, but it is not a credit, so it is listed on its own here.

| Row | Jurisdiction | Claim | Legal status |
|---|---|---|---|
| E-550 | Philadelphia, PA | Philadelphia's Ordinance 1456-A gives a ten-year real estate tax abatement for new residential construction, applied for within sixty days of the building permit. | effective |
| E-552 | Philadelphia, PA | Philadelphia's change to the new residential construction abatement took effect January 1, 2022; to keep the old schedule a project needed an issued building permit by December 31 … | effective |

### Vouchers (0 rows)

No housing voucher program was read in this round. The model does not use voucher figures.

### Reports (78 rows), datasets (65 rows) and plans (11 rows)

Agency and research reports, official data files and adopted plans. Quotes from reports are kept short and attributed to their publisher in `issuing_body`.

| Jurisdiction | Reports | Datasets | Plans |
|---|---|---|---|
| United States (national) | 7 | 30 | 0 |
| Pennsylvania | 10 | 13 | 11 |
| Oregon | 17 | 0 | 0 |
| Washington | 14 | 1 | 0 |
| Massachusetts | 2 | 9 | 0 |
| California | 7 | 2 | 0 |
| Maine | 5 | 1 | 0 |
| Michigan | 2 | 3 | 0 |
| Ohio | 3 | 2 | 0 |
| New York | 3 | 0 | 0 |
| Florida | 2 | 0 | 0 |
| Minnesota | 2 | 0 | 0 |
| North Carolina | 0 | 2 | 0 |
| Vermont | 1 | 1 | 0 |
| Wyoming | 1 | 1 | 0 |
| Texas | 1 | 0 | 0 |
| other | 1 | 0 | 0 |

## Not yet confirmed (79 rows)

These rows were read, but the two reviews do not yet agree, only one reviewer could open the source, two official sources disagree, or the text read is a summary rather than the original. They are not used as confirmed facts. Full text is in the CSV.

| Row | Jurisdiction | Claim (shortened) | Why not confirmed |
|---|---|---|---|
| E-036 | Philadelphia city / Philadelphia County | Philadelphia L&I's ADU checklist (Rev 3.2022) says an ADU must have the owner living on the lot with a recorded deed restriction … | One reviewer asks for the Zoning Code itself; the text read is city guidance, not the code. |
| E-041 | Pennsylvania, Philadelphia city, Pittsburgh city | The 2020 Census redistricting file gives Pennsylvania 13,002,700 residents, Philadelphia city 1,603,797 and Pittsburgh city 302,971. | Only one reviewer could open the source; it rests on one review. |
| E-042 | Philadelphia city, Pittsburgh city | The 2020 Census county-subdivision codes are 42-101-60000 for Philadelphia city and 42-003-61000 for Pittsburgh city, matching the repo's 10-digit codes. | Only one reviewer could open the source; it rests on one review. |
| E-111 | Ohio, FIPS 39 | H.B. 23 (135th GA) was signed on March 31, 2023 and took effect June 30, 2023, with certain provisions effective March 31 … | Only one reviewer could open the source; it rests on one review. |
| E-116 | Ohio, FIPS 39 | A keyword search of all 136th General Assembly legislation for "accessory dwelling" returns four bills (H.B. 96, S.B. 145, H.B. 313, H.B. … | Only one reviewer could open the source; it rests on one review. |
| E-120 | Ohio, FIPS 39 | Sections of H.B. 96 subject to referendum, R.C. 122.98 and 122.636 among them, took effect on the 91st day after filing; the … | Only one reviewer could open the source; it rests on one review. |
| E-121 | Ohio, FIPS 39 | The governor's line-item veto message for H.B. 96 names enrolled pages 194, 203-204 and 212-213 but no item on pages 191-193 or … | Only one reviewer could open the source; it rests on one review. |
| E-126 | Ohio, FIPS 39 | S.B. 145 (136th GA) is still in Senate Housing committee, its last action being referral on 2025-03-19; as introduced it defines an … | Only one reviewer could open the source; it rests on one review. |
| E-127 | Ohio, FIPS 39 | H.B. 313 (136th GA) is still in House Development committee since 2025-06-04; it would fund $50,000,000 a year in grants to townships … | Only one reviewer could open the source; it rests on one review. |
| E-128 | Ohio, FIPS 39 | S.B. 184 (136th GA) is still in Senate Housing committee since 2025-04-30; it proposes megaproject housing grants rewarding pro-housing policies, including reduced … | Only one reviewer could open the source; it rests on one review. |
| E-129 | Ohio, FIPS 39 | H.B. 361 (136th GA) is still in House Local Government committee since 2025-06-18; it would require a hearing within 30 days and … | Only one reviewer could open the source; it rests on one review. |
| E-130 | Ohio, FIPS 39 | S.B. 428 (136th GA), the Build Smart Act, is still in Senate Housing committee since 2026-05-13; it would apply the residential building … | Only one reviewer could open the source; it rests on one review. |
| E-131 | Ohio, FIPS 39 | H.B. 857 (136th GA), the Housing Recovery Act, is still in House Development committee since 2026-05-13; it would amend R.C. 122.98 to … | Only one reviewer could open the source; it rests on one review. |
| E-132 | Ohio, FIPS 39 | S.B. 250 (136th GA), the Promised Land Act, was reported as a substitute by Senate Housing on 2026-06-10 and has no later … | Only one reviewer could open the source; it rests on one review. |
| E-133 | Ohio, FIPS 39 | S.B. 243 (135th GA), a statement of intent to address local zoning that impedes housing, was last referred to the Senate Select … | Only one reviewer could open the source; it rests on one review. |
| E-134 | Ohio, FIPS 39 | S.B. 246 (135th GA), the 2024 version of the toolkit bill with the same ADU definition, was last referred to Senate General … | Only one reviewer could open the source; it rests on one review. |
| E-135 | Ohio, FIPS 39 | Sub. H.B. 499 (135th GA), grants for towns adopting pro-housing policies including allowing ADUs and quadplexes, was last reported and re-referred to … | Only one reviewer could open the source; it rests on one review. |
| E-137 | Ohio, FIPS 39 | A keyword search of 136th GA legislation for 'transit' returns the same 84 bills on 2026-12-05 as on 2026-11-29; this check did … | Only one reviewer could open the source; it rests on one review. |
| E-138 | Ohio, FIPS 39 | A keyword search of 136th GA legislation for the exact phrase "impact fee" returns no bill; impact-fee text found here appears only … | Only one reviewer could open the source; it rests on one review. |
| E-139 | Ohio, FIPS 39 | Re-running the 136th GA keyword searches for 'accessory dwelling', 'off-street parking', 'two-family', 'transit' and 'zoning' on 2026-12-05 finds no bill that was … | Only one reviewer could open the source; it rests on one review. |
| E-140 | Ohio, FIPS 39 | Crossing the legislature's keyword searches for '303.02' and '519.02' with its lists of enacted acts finds, in the 135th GA, only H.B. … | Only one reviewer could open the source; it rests on one review. |
| E-228 | Oregon | OAR 660-012-0400(1): the parking management rules 0400 to 0450 apply to cities within metropolitan areas and to county land in a metropolitan … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-229 | Oregon | OAR 660-012-0005(22) defines 'metropolitan area' as the local governments responsible for transportation system plans within a metropolitan planning organization (MPO) boundary, including … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-230 | Oregon | OAR 660-012-0012(4)(f) as filed in 2022: cities and counties had to adopt the parking rules by 2023-06-30, and one that had not … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-231 | Oregon | The staff-recommended 2023 amendments to division 12 (LCDC meeting 2023-11-02/03, agenda item 10) change 0012(4)(f) from 'apply' to 'enforce' parking mandates, change … | The text read is a staff recommendation, not the filed rule; for this text the legal status is proposed. |
| E-232 | Oregon | OAR 660-012-0430: in metropolitan areas, a city or county keeping parking mandates may not require more than one space per unit in … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-233 | Oregon | OAR 660-012-0440 (2022 text): no parking may be required on a lot that includes land within 3/4 mile of a rail transit … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-234 | Oregon | OAR 660-012-0420 exempts cities and counties that adopt land use regulations without parking mandates from rules 0425 to 0450; those that keep … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-235 | Oregon | OAR 660-012-0435: in climate-friendly areas (and Metro regional and town centers), cities keeping mandates must either remove all parking mandates in the … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-236 | Oregon | OAR 660-012-0310(1): the climate-friendly area rules 0310 to 0320 apply to cities and counties in a metropolitan area other than the Portland … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-237 | Oregon | OAR 660-012-0320: climate-friendly areas must allow multifamily housing outright and may not have a maximum density; option (8) sets minimum densities and … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-238 | Oregon | OAR 660-012-0012(4)(c)-(d): cities and counties subject to 0310 must adopt climate-friendly area land use requirements by 2024-12-31 unless the director approves other … | One reviewer asks for the filed rule; the text read is the agency's compilation, because the official rules site did not answer. |
| E-240 | Oregon | The division 46 rules as recommended to LCDC in August 2026 cap medium-city duplex parking at two spaces, set large-city triplex/quadplex height … | The text read is the rule as recommended; the adopted rule has not been read. |
| E-314 | Maine | 5 M.R.S. § 3234(1)(B) (the cross-reference in the c. 655 versions) treats, where there is no consistent comprehensive plan, sewer-served areas with … | One reviewer finds the quote leaves out paragraph B, which the claim relies on. |
| E-367 | Portland, Oregon, state FIPS 41, place FIPS … | Portland's RIP2 project page says RIP2 became effective on 2022-06-30. | Two city sources give different effective dates for the second phase (30 June or 1 July 2022); the ordinance has not been read. |
| E-368 | Portland, Oregon, state FIPS 41, place FIPS … | Portland's January 2025 progress report says RIP1 took effect 2021-08-01 and RIP2 took effect 2022-07-01, and lists what each phase allowed. | Two city sources give different effective dates for the second phase (30 June or 1 July 2022); the ordinance has not been read. |
| E-369 | Raleigh, North Carolina, state FIPS 37, place … | Raleigh's UDO History Table lists TC-5-20 as Ordinance 2021-263 TC 451, adopted 2021-07-06 (Supplement 13); it gives no effective date. | The table supports the adoption date only; no effective date is printed, and the ordinance has not been read. |
| E-385 | Portland, Multnomah County, Oregon, Seattle, Washington | Oregon DLCD's 2020 middle-housing parking memo states, without a citation for this sentence, that Portland developers typically provide 0.7 spaces per unit … | Both reviewers confirm the quote, but the memo gives no source for the 0.7 spaces per unit figure; the original count has not been found. |
| E-388 | Seattle, King County, Washington | Seattle Table 1: of 868 projects, 570 faced a zero minimum and averaged 0.49 spaces per unit, 130 faced 0.5 and averaged … | One reviewer asks for the table cells in the quote; the numbers themselves agree. |
| E-390 | Portland, Multnomah County, Oregon, reported by City … | A Seattle council report summarises a 2012 Portland Bureau of Planning and Sustainability prototype on a 10,000 sq ft lot: 50 units … | Both reviewers confirm the quote, but the document summarises another source; the original has not been read. |
| E-399 | Los Angeles region, California, United States | VTPI's summary table converts Franco's surface-parking estimate of $4,282 per space (land and construction) to $8,000 in 2022 dollars and her structured … | Both reviewers confirm the quote, but the document summarises another source; the original has not been read. |
| E-402 | Pennsylvania, SEPTA service area: Bucks, Chester, Delaware … | The newest published SEPTA bus schedule feed (as catalogued on 2026-11-19) covers service from 2026-11-22 to 2027-02-20; this is the feed the … | Only one reviewer could open the source; it rests on one review. |
| E-403 | Pennsylvania, SEPTA service area: Bucks, Chester, Delaware … | The newest published SEPTA rail schedule feed (as catalogued on 2026-11-19) covers service from 2026-11-22 to 2027-02-20; this is the feed the … | Only one reviewer could open the source; it rests on one review. |
| E-404 | Pennsylvania, Allegheny County | The newest published PRT schedule feed (as catalogued on 2026-10-28) covers service from 2026-10-18 to 2027-02-20; this is the feed the repo … | Only one reviewer could open the source; it rests on one review. |
| E-406 | Pennsylvania, Centre County | Centre Area Transportation Authority (State College) links a current schedule feed from its developer page; the catalogue copy of that feed runs … | Only one reviewer could open the source; it rests on one review. |
| E-418 | Pennsylvania, Allegheny County, City of Pittsburgh | PRT's University Line BRT: Phase I (five Downtown stations) was completed in summer 2025 … | The status has moved: a later agency release opens six Phase II stations from 7 December 2026. |
| E-452 | Pennsylvania, Philadelphia County / City of Philadelphia | A law-firm alert reports Bill No. 250212, enacted June 13, 2025, ended the DIT for City-funded affordable rental housing and owner-occupied affordable … | Rests on a law-firm alert; the enacted bill text has not been read. |
| E-457 | Pennsylvania, Allegheny County, City of Pittsburgh | PLI's 2026 fee schedule sets the residential base permit fee at $6.00 per $1,000 of construction value (minimum $130, maximum $8,000), 40% … | Two official 2026 city fee schedules give different base-fee rates; which one is in force is not known. |
| E-458 | Pennsylvania, Allegheny County, City of Pittsburgh | PLI's 2026 fee schedule sets the commercial base permit fee at $7.00 per $1,000 of construction value (minimum $605, maximum $95,000). | Two official 2026 city fee schedules give different base-fee rates; which one is in force is not known. |
| E-459 | Pennsylvania, Allegheny County, City of Pittsburgh | The City's 2026 all-department fee schedule (Finance) sets the residential permit base fee at $7.50 per $1,000 of construction value, minimum $175 … | Two official 2026 city fee schedules give different base-fee rates; which one is in force is not known. |
| E-460 | Pennsylvania, Allegheny County, City of Pittsburgh | The Finance 2026 schedule sets the commercial permit base fee at $8.75 per $1,000 of construction value, minimum $700 for listed permit … | Two official 2026 city fee schedules give different base-fee rates; which one is in force is not known. |
| E-488 | Pennsylvania, Allegheny County, City of Pittsburgh | 600 sq ft detached ADU in Pittsburgh: lines that may apply are the PLI residential base permit fee (valuation-based; rate in conflict … | A list built from other rows, with no quote of its own; some of the rates it relies on are in conflict. |
| E-489 | Pennsylvania, Allegheny County, City of Pittsburgh | Three-storey fourplex in Pittsburgh: lines that may apply are a PLI base permit fee (residential or commercial class not stated; rates in … | A list built from other rows, with no quote of its own; some of the rates it relies on are in conflict. |
| E-490 | Pennsylvania, Allegheny County, City of Pittsburgh | 50-unit mid-rise in Pittsburgh: same line types as the fourplex at commercial class, with the commercial base fee capped at $95,000 in … | A list built from other rows, with no quote of its own; some of the rates it relies on are in conflict. |
| E-498 | Philadelphia, Pennsylvania | HUD's 2024 unit cost limits for Philadelphia put the housing construction cost (HCC) of a 2-bedroom (900 sq ft) unit at $232,361 … | Values agree; one reviewer finds them on page 17 of 88, not page 16. |
| E-499 | Pittsburgh, Pennsylvania | HUD's 2024 unit cost limits for Pittsburgh put the HCC of a 2-bedroom (900 sq ft) unit at $204,880 in an elevator … | Values agree; one reviewer finds them on page 18 of 88, not page 17. |
| E-502 | Northeast Census region, United States | In 2024 the median asking monthly rent of apartments completed in new buildings of five or more units was $2,734 (MOE 368) … | Only one reviewer could open the source; it rests on one review. |
| E-503 | United States | Nationally in 2024, the median asking rent of new two-bedroom apartments in 5+ unit buildings was $1,993 (MOE 37); by building height … | Only one reviewer could open the source; it rests on one review. |
| E-506 | Northeast Census region | ACS 2024 1-year: Northeast median gross rent was $1,579 (MOE 7) for all units and $1,646 (MOE 11) for two-bedroom units. | Only one reviewer could open the source; it rests on one review. |
| E-507 | Pennsylvania | ACS 2024 1-year: Pennsylvania median gross rent was $1,252 (MOE 12) for all units and $1,307 (MOE 19) for two-bedroom units. | Only one reviewer could open the source; it rests on one review. |
| E-508 | Pennsylvania | ACS 2020-2024 5-year: Pennsylvania median gross rent was $1,209 (MOE 5) for all units, $1,025 one-bedroom, $1,245 two-bedroom and $1,373 three-bedroom. | Only one reviewer could open the source; it rests on one review. |
| E-512 | United States | The Federal Reserve's published data for its cap-rate figure show the all-sector income-to-price ratio at 6.45 percent in December 2025 and 6.4519 … | One reviewer finds this is the May 2026 series (square-footage weights), not the data behind the November 2026 figure. |
| E-514 | United States, Pennsylvania counties | BLS county construction pay (QCEW) was not read: the BLS host refuses automated requests. | Only one reviewer could open the source; it rests on one review. |
| E-519 | Dade County, Florida, FIPS 12086 | Burge's 2012 review reports that in Dade County, Florida (1985-2000), impact fees lowered land prices by roughly the size of the fee … | Both reviewers confirm the quote, but the document summarises another source; the original has not been read. |
| E-520 | Texas, 43 cities with impact fees | Burge's 2012 review reports that Evans-Cowley et al. (2005), across 43 Texas cities, found a $1,000 impact fee lowers an undeveloped lot's … | The review's figure is the author's own conversion; the original study's abstract reports a different quantity (percent changes, with developed lot values rising). |
| E-522 | Loveland, Colorado, Sarasota County, Florida, three suburban … | Burge reports that the older land-price studies found no effect (Loveland, Colorado) or land prices rising with fees (Sarasota County, Florida; three … | Both reviewers confirm the quote, but the document summarises another source; the original has not been read. |
| E-567 | United States, FIPS 00 not applicable | The release schedule says annual Building Permits data for the prior year are released on the first workday of May; revised monthly … | The stated release rule (first workday of May) and the actual 2025 release (14 May 2026) differ. |
| E-568 | United States, FIPS 00 not applicable | Census states that annual data for 2025 were released on May 14, 2026, and the county annual file co2025a.txt is dated 2026-05-14 … | The stated release rule (first workday of May) and the actual 2025 release (14 May 2026) differ. |
| E-584 | Philadelphia city, Philadelphia County, Pennsylvania | ADU: by right only in two base districts, RSA-5 and CMX-1, and there only in Council Districts 1, 2, 3, 7 (historic … | Read from the City's zoning guide; the Zoning Code itself is published only on a commercial host and has not been read. |
| E-585 | Philadelphia city, Philadelphia County, Pennsylvania | Single-family-only: residential base districts are RSD-1/2/3, RSA-1 to RSA-6, RTA-1/2, RM-1 to RM-4, RMX-1/2/3 (18). | Read from the City's zoning guide; the Zoning Code itself is published only on a commercial host and has not been read. |
| E-630 | Lehigh County, Pennsylvania | Upper Saucon township (Lehigh County): zoning ordinance not readable under this project's access rule (own site refused automated access (HTTP 403 on … | Both reviewers found the zoning ordinance posted on the township's own site, against the first record; its content has not yet been read twice. |
| E-638 | Luzerne County, Pennsylvania | Kingston: no accessory dwelling, accessory apartment, in-law or relative-care unit appears in the 2023 ordinance; uses not addressed go to Council as … | One reviewer finds the posted copy leaves the enactment date blank, so its legal status cannot be told. |
| E-639 | Luzerne County, Pennsylvania | Kingston: of three residential districts, only R-1 (One Family Residential) permits by right only one-family dwellings (and manufactured homes on permanent foundations) … | One reviewer finds the posted copy leaves the enactment date blank, so its legal status cannot be told. |
| E-640 | Luzerne County, Pennsylvania | Kingston: 2 spaces per dwelling unit for single-family, two-family, townhouses, garden apartments and buildings of three or more units. | One reviewer finds the posted copy leaves the enactment date blank, so its legal status cannot be told. |
| E-654 | Schuylkill County, Pennsylvania | West Penn township (Schuylkill County): zoning ordinance not readable under this project's access rule (the township's own site posts no zoning ordinance … | Reviewers differ on whether the code is posted: one found a July 2023 final draft on the township's own site. |
| E-727 | Berwick borough, Columbia County, Pennsylvania | Single-family-only districts: none. | One reviewer places some table cells in a different column; the count is unchanged. |
| E-887 | Ohio, Franklin County, Columbus city | City summary, code text not read: a City of Columbus council-hearing presentation describes the multifamily parking minimum as cut from 2 to … | City summary, code text not read. |
| E-891 | Ohio, Summit County, Akron city | Akron's Form-Based Zoning Code (approved 2024) sets no minimum number of on-site parking spaces in its Form-Based districts and caps apartments at … | Read by one reviewer only, after the first reading wrongly listed the file as refused; it rests on one review. |
| E-956 | Massachusetts, Cambridge city | City summary, code text not read: a Cambridge Community Development Department memo (October 2024) says the City Council amended the Zoning Ordinance … | City summary, code text not read. |

## Unavailable (145 rows)

The source could not be read under the access rules above, or no official copy was found. 91 of the 145 are municipal zoning codes published only on a commercial code host.

| Reason | Rows |
|---|---|
| Published only on a commercial code host, which this project does not read. | 91 |
| The publisher's site refuses automated requests; not read. | 26 |
| No copy found on a government or municipal site. | 12 |
| Neither reviewer could open the source. | 6 |
| The source sits behind a web form; a plain request returns only the form. | 1 |
| Subscription data; not read. | 1 |
| No official source sets these values; they are a design choice, stated as such. | 1 |
| No readable official source gives this share; the one statewide atlas that may give it refuses automated requests. | 1 |
| No measured share was found; the atlas host and one state site refuse automated requests. | 1 |
| No readable official source gives this share for the whole state. | 1 |
| No statewide or regional Ohio source with this share was found. | 1 |
| No state statute or official inventory of Ohio parking minimums was found. | 1 |
| The site did not answer; not read. | 1 |
| No state or regional inventory of Maine parking minimums was found. | 1 |

| Row | Jurisdiction | What was not read | Reason |
|---|---|---|---|
| E-035 | Philadelphia city / Philadelphia County | The text of Philadelphia Zoning Code § 14-604(11) (accessory dwelling units) is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-043 | Pennsylvania | The repo's count of 527 Pennsylvania places with no zoning ordinance (from DCED Municipal Statistics land-use ordinance fields) … | The source sits behind a web form; a plain request returns only the form. |
| E-054 | Massachusetts | The SJC decision Attorney General v. Town of Milton (SJC-13580, decided January 8, 2025) could not be opened … | Neither reviewer could open the source. |
| E-165 | North Carolina | The repo cites Quality Built Homes v. Town of Carthage (N.C. Supreme Court, 2016) for the rule that … | The publisher's site refuses automated requests; not read. |
| E-419 | United States, Pennsylvania projects | The federal Capital Investment Grants project list (any Pennsylvania project and its stage) could not be read: the … | The publisher's site refuses automated requests; not read. |
| E-451 | Pennsylvania, Philadelphia County / City of Philadelphia | The text of Philadelphia Code § 19-4401(3)(d) could not be read from a permitted source: the only online … | Published only on a commercial code host, which this project does not read. |
| E-513 | United States, Pennsylvania metros not available from … | Commercial multifamily cap-rate surveys by region (for example the MSCI-Real Capital Analytics data the Federal Reserve cites, and … | Subscription data; not read. |
| E-523 | Dade County, Florida | The original Dade County study (Ihlanfeldt and Shaughnessy 2004) could not be read: the publisher's site disallows automated … | The publisher's site refuses automated requests; not read. |
| E-527 | Florida | The companion single-family study (Burge and Ihlanfeldt 2006, Journal of Urban Economics) could not be read: no abstract … | The publisher's site refuses automated requests; not read. |
| E-583 | United States, FIPS 00 not applicable | No official public source was found that sets the error quantiles (0.2, 0.5, 0.8) the baseline uses for … | No official source sets these values; they are a design choice, stated as such. |
| E-586 | Philadelphia city, Philadelphia County, Pennsylvania | Parking: not readable. | Published only on a commercial code host, which this project does not read. |
| E-590 | Bristol township, Bucks County, Pennsylvania | Bristol township (Bucks County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-594 | Falls township, Bucks County, Pennsylvania | Falls township (Bucks County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-595 | Upper Darby township, Delaware County, Pennsylvania | Upper Darby township (Delaware County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-596 | Marple township, Delaware County, Pennsylvania | Marple township (Delaware County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-597 | Ridley township, Delaware County, Pennsylvania | Ridley township (Delaware County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-598 | West Goshen township, Chester County, Pennsylvania | West Goshen township (Chester County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-599 | Upper Moreland township, Montgomery County, Pennsylvania | Upper Moreland township (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-600 | Springfield township, Montgomery County, Pennsylvania | Springfield township (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-604 | Lower Southampton township, Bucks County, Pennsylvania | The zoning ordinance in force until Ord. 619 takes effect (Chapter 27, Ord. 558 of 2012 as amended) … | Published only on a commercial code host, which this project does not read. |
| E-605 | Montgomery township, Montgomery County, Pennsylvania | Montgomery township (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-606 | Plymouth township, Montgomery County, Pennsylvania | Plymouth township (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-607 | Uwchlan township, Chester County, Pennsylvania | Uwchlan township (Chester County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-608 | Concord township, Delaware County, Pennsylvania | Concord township (Delaware County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-609 | Pottstown borough, Montgomery County, Pennsylvania | Pottstown borough (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-610 | Plumstead township, Bucks County, Pennsylvania | Plumstead township (Bucks County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-611 | East Pikeland township, Chester County, Pennsylvania | East Pikeland township (Chester County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-612 | Bedminster township, Bucks County, Pennsylvania | Bedminster township (Bucks County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-613 | West Vincent township, Chester County, Pennsylvania | West Vincent township (Chester County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-614 | East Vincent township, Chester County, Pennsylvania | East Vincent township (Chester County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-618 | Upper Pottsgrove township, Montgomery County, Pennsylvania | Upper Pottsgrove township (Montgomery County): zoning ordinance not readable; the code is published only on a commercial code … | Published only on a commercial code host, which this project does not read. |
| E-619 | Chester city, Delaware County, Pennsylvania | Chester city (Delaware County): zoning ordinance not readable; the code is published only on a commercial code host … | Published only on a commercial code host, which this project does not read. |
| E-623 | Monroe County, Pennsylvania | Coolbaugh township (Monroe County): zoning ordinance not readable under this project's access rule (own site returned HTTP 502 … | Published only on a commercial code host, which this project does not read. |
| E-631 | Lehigh County, Pennsylvania | Salisbury township (Lehigh County): zoning ordinance not readable under this project's access rule (the township site links its … | Published only on a commercial code host, which this project does not read. |
| E-641 | Luzerne County, Pennsylvania | Butler township (Luzerne County): zoning ordinance not readable under this project's access rule (the township's website is down … | Neither reviewer could open the source. |
| E-648 | Luzerne County, Pennsylvania | Nanticoke city (Luzerne County): zoning ordinance not readable under this project's access rule (the city's Planning & Zoning … | Published only on a commercial code host, which this project does not read. |
| E-649 | Lehigh County, Pennsylvania | Emmaus borough (Lehigh County): zoning ordinance not readable under this project's access rule (the borough links its enacted … | Published only on a commercial code host, which this project does not read. |
| E-653 | Northampton County, Pennsylvania | Plainfield township (Northampton County): zoning ordinance not readable under this project's access rule (the township links its code … | Published only on a commercial code host, which this project does not read. |
| E-661 | Lackawanna County, Pennsylvania | Roaring Brook township (Lackawanna County): zoning ordinance not readable under this project's access rule (own site refused automated … | The publisher's site refuses automated requests; not read. |
| E-662 | Wayne County, Pennsylvania | Dreher township (Wayne County): zoning ordinance not readable under this project's access rule (own site returned empty pages … | Neither reviewer could open the source. |
| E-686 | North Codorus township, York County, Pennsylvania | Parking minimums for multi-family and attached homes could not be read: the parking schedule is not on the … | Published only on a commercial code host, which this project does not read. |
| E-714 | Hampden township, Cumberland County, Pennsylvania | Hampden township (Cumberland): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-715 | Greene township, Franklin County, Pennsylvania | Greene township (Franklin): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-716 | Manchester township, York County, Pennsylvania | Manchester township (York): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-717 | Reading city, Berks County, Pennsylvania | Reading city (Berks): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-718 | Lancaster township, Lancaster County, Pennsylvania | Lancaster township (Lancaster): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-719 | Jackson township, Lebanon County, Pennsylvania | Jackson township (Lebanon): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-720 | Quincy township, Franklin County, Pennsylvania | Quincy township (Franklin): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | The publisher's site refuses automated requests; not read. |
| E-721 | Centre township, Berks County, Pennsylvania | Centre township (Berks): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Neither reviewer could open the source. |
| E-722 | Fermanagh township, Juniata County, Pennsylvania | Fermanagh township (Juniata): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read under … | Published only on a commercial code host, which this project does not read. |
| E-723 | West Pennsboro township, Cumberland County, Pennsylvania | West Pennsboro township (Cumberland): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read … | Neither reviewer could open the source. |
| E-724 | East Earl township, Lancaster County, Pennsylvania | East Earl township (Lancaster): the zoning ordinance (ADU rule, residential district uses, parking minimums) could not be read … | Published only on a commercial code host, which this project does not read. |
| E-745 | Williamsport city, Lycoming County, Pennsylvania | Williamsport city (Lycoming County): zoning ordinance not read here (not readable: own site refuses automated connections; codified ordinances … | Published only on a commercial code host, which this project does not read. |
| E-746 | Ferguson township, Centre County, Pennsylvania | Ferguson township (Centre County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-747 | Sandy township, Clearfield County, Pennsylvania | Sandy township (Clearfield County): zoning ordinance not read here (not readable: no own site found). | No copy found on a government or municipal site. |
| E-748 | College township, Centre County, Pennsylvania | College township (Centre County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-749 | Lawrence township, Clearfield County, Pennsylvania | Lawrence township (Clearfield County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-750 | Scott township, Columbia County, Pennsylvania | Scott township (Columbia County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-751 | Sayre borough, Bradford County, Pennsylvania | Sayre borough (Bradford County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-752 | Ralpho township, Northumberland County, Pennsylvania | Ralpho township (Northumberland County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-753 | Danville borough, Montour County, Pennsylvania | Danville borough (Montour County): zoning ordinance not read here (not readable: own site unreachable (HTTP 520); code on … | Published only on a commercial code host, which this project does not read. |
| E-754 | Athens borough, Bradford County, Pennsylvania | Athens borough (Bradford County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-755 | West Buffalo township, Union County, Pennsylvania | West Buffalo township (Union County): zoning ordinance not read here (not readable: no own site found). | No copy found on a government or municipal site. |
| E-756 | Mount Carmel township, Northumberland County, Pennsylvania | Mount Carmel township (Northumberland County): zoning ordinance not read here (not readable: no own site found). | No copy found on a government or municipal site. |
| E-757 | Flemington borough, Clinton County, Pennsylvania | Flemington borough (Clinton County): zoning ordinance not read here (not readable: government copy refuses automated access (HTTP 403) … | Published only on a commercial code host, which this project does not read. |
| E-758 | Canton township, Bradford County, Pennsylvania | Canton township (Bradford County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-759 | Covington township, Tioga County, Pennsylvania | Covington township (Tioga County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-760 | Avis borough, Clinton County, Pennsylvania | Avis borough (Clinton County): zoning ordinance not read here (not readable: commercial host only (county copy refuses automated … | Published only on a commercial code host, which this project does not read. |
| E-761 | Troy borough, Bradford County, Pennsylvania | Troy borough (Bradford County): zoning ordinance not read here (not readable: commercial host only). | Published only on a commercial code host, which this project does not read. |
| E-762 | Shippen township, Tioga County, Pennsylvania | Shippen township (Tioga County): zoning ordinance not read here (not readable: no own site found). | No copy found on a government or municipal site. |
| E-789 | Pittsburgh city, Allegheny County, Pennsylvania | Not read: Pittsburgh's district use table (Zoning Code § 911.02) is published on a commercial code host; the … | Published only on a commercial code host, which this project does not read. |
| E-790 | Penn Hills municipality, Allegheny County, Pennsylvania | Penn Hills municipality (Allegheny County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-791 | Hempfield township, Westmoreland County, Pennsylvania | Hempfield township (Westmoreland County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-792 | Ross township, Allegheny County, Pennsylvania | Ross township (Allegheny County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-793 | Peters township, Washington County, Pennsylvania | Peters township (Washington County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-794 | Moon township, Allegheny County, Pennsylvania | Moon township (Allegheny County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-795 | Baldwin borough, Allegheny County, Pennsylvania | Baldwin borough (Allegheny County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-796 | New Kensington city, Westmoreland County, Pennsylvania | New Kensington city (Westmoreland County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-797 | White Oak borough, Allegheny County, Pennsylvania | White Oak borough (Allegheny County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-798 | Canonsburg borough, Washington County, Pennsylvania | Canonsburg borough (Washington County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-799 | Indiana township, Allegheny County, Pennsylvania | Indiana township (Allegheny County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-800 | Westmont borough, Cambria County, Pennsylvania | Westmont borough (Cambria County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-801 | Daugherty township, Beaver County, Pennsylvania | Daugherty township (Beaver County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-802 | Turtle Creek borough, Allegheny County, Pennsylvania | Turtle Creek borough (Allegheny County): zoning ordinance not read. | Neither reviewer could open the source. |
| E-803 | Upper Burrell township, Westmoreland County, Pennsylvania | Upper Burrell township (Westmoreland County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-804 | Cheswick borough, Allegheny County, Pennsylvania | Cheswick borough (Allegheny County): zoning ordinance not read. | The publisher's site refuses automated requests; not read. |
| E-805 | Mount Lebanon municipality, Allegheny County, Pennsylvania | Mount Lebanon municipality (Allegheny County): zoning ordinance not read. | Published only on a commercial code host, which this project does not read. |
| E-815 | Pennsylvania, Lawrence County, Ellwood City borough, GEOID … | Ellwood City's zoning ordinance does not address ADUs: no accessory dwelling or apartment use is defined or listed … | The publisher's site refuses automated requests; not read. |
| E-816 | Pennsylvania, Lawrence County, Ellwood City borough, GEOID … | Ellwood City has two residential districts: R-1 (A-Residential) permits only single-family detached dwellings by right (two-family by special … | The publisher's site refuses automated requests; not read. |
| E-817 | Pennsylvania, Lawrence County, Ellwood City borough, GEOID … | Ellwood City requires 2 parking spaces for each family or dwelling unit, for all dwellings. | The publisher's site refuses automated requests; not read. |
| E-845 | Pennsylvania, Erie County, Erie city, GEOID 4204924000 | Erie city: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-846 | Pennsylvania, Butler County, Cranberry township, GEOID 4201916920 | Cranberry township: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-847 | Pennsylvania, Lawrence County, New Castle city, GEOID … | New Castle city: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-848 | Pennsylvania, Butler County, Butler township, GEOID 4201910472 | Butler township: zoning ordinance not readable under the access rule (own site refused automated access) … | The publisher's site refuses automated requests; not read. |
| E-849 | Pennsylvania, Elk County, St. Marys city, GEOID … | St. Marys city: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-850 | Pennsylvania, Butler County, Buffalo township, GEOID 4201910000 | Buffalo township: zoning ordinance not readable under the access rule (own site refused automated access) … | The publisher's site refuses automated requests; not read. |
| E-851 | Pennsylvania, Crawford County, Vernon township, GEOID 4203980000 | Vernon township: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-852 | Pennsylvania, Erie County, Wesleyville borough, GEOID 4204982344 | Wesleyville borough: zoning ordinance not readable under the access rule (commercial host only) … | Published only on a commercial code host, which this project does not read. |
| E-853 | Pennsylvania, McKean County, Norwich township, GEOID 4208355632 | Norwich township: zoning ordinance not readable under the access rule (zoning status unknown; no text found on an … | No copy found on a government or municipal site. |
| E-857 | Massachusetts | The statewide Massachusetts Zoning Atlas (National Zoning Atlas method, 2025) is the original source that would give the … | The publisher's site refuses automated requests; not read. |
| E-858 | Massachusetts | No readable original source gives the share of Massachusetts residentially zoned land (or lots) where only one home … | No readable official source gives this share; the one statewide atlas that may give it refuses automated requests. |
| E-859 | Maine | Maine has one zoning atlas (the Maine Zoning Atlas, part of the National Zoning Atlas), published for four … | The publisher's site refuses automated requests; not read. |
| E-863 | Maine | No measured share of Maine's residentially zoned land or lots that allows only one home per lot was … | No measured share was found; the atlas host and one state site refuse automated requests. |
| E-864 | Michigan: Kent, Muskegon, Ottawa counties | The original method-bearing source for Michigan is the University of Michigan report on the West Michigan pilot of … | The publisher's site refuses automated requests; not read. |
| E-867 | Michigan | No original, readable source gives a statewide Michigan share of residential lots (or land) where only one home … | No readable official source gives this share for the whole state. |
| E-869 | Ohio | No statewide or regional Ohio source measuring the share of single-family lots (or residential land) in single-family-only zones … | No statewide or regional Ohio source with this share was found. |
| E-886 | Ohio, FIPS 39 | No state statute or official state or regional inventory of Ohio local parking minimums was found; the only … | No state statute or official inventory of Ohio parking minimums was found. |
| E-888 | Ohio, Cuyahoga County, Cleveland city | Cleveland's off-street parking rules (Codified Ordinances Chapter 349, and Chapter 301 transit-oriented exemptions) could not be read from … | Published only on a commercial code host, which this project does not read. |
| E-893 | Ohio, Medina County, Brunswick | Brunswick's multi-family parking minimum could not be read from an official source under the access rules. | Published only on a commercial code host, which this project does not read. |
| E-895 | Ohio, Cuyahoga County, Euclid | Euclid's multi-family parking minimum could not be read from an official source under the access rules. | Published only on a commercial code host, which this project does not read. |
| E-897 | Ohio, Stark County, Canton | Canton's multi-family parking minimum could not be read from an official source under the access rules. | Published only on a commercial code host, which this project does not read. |
| E-900 | Ohio, Delaware County, Delaware | Delaware's multi-family parking minimum could not be read from an official source under the access rules. | Published only on a commercial code host, which this project does not read. |
| E-901 | Ohio, Portage County, Aurora | Aurora's multi-family parking minimum could not be read from an official source under the access rules. | Published only on a commercial code host, which this project does not read. |
| E-905 | Ohio, Medina County, Wadsworth city | Wadsworth city's multi-family parking minimum could not be read from an official non-commercial source; its code is published … | Published only on a commercial code host, which this project does not read. |
| E-906 | Ohio, Muskingum County, Zanesville city | Zanesville city's multi-family parking minimum could not be read from an official non-commercial source; its code is published … | Published only on a commercial code host, which this project does not read. |
| E-907 | Ohio, Franklin County, Worthington city | Worthington city's multi-family parking minimum could not be read from an official non-commercial source; its code is published … | Published only on a commercial code host, which this project does not read. |
| E-909 | Ohio, Scioto County, New Boston village | New Boston village's multi-family parking minimum could not be read from an official non-commercial source; its code is … | Published only on a commercial code host, which this project does not read. |
| E-912 | Ohio, Hamilton County, Lincoln Heights village | Lincoln Heights village's multi-family parking minimum could not be read from an official non-commercial source; its code is … | Published only on a commercial code host, which this project does not read. |
| E-913 | Ohio, Summit County, Silver Lake village | Silver Lake's off-street parking schedule (Codified Ordinances 1163.04) is published only on a commercial code host, so the … | Published only on a commercial code host, which this project does not read. |
| E-914 | Ohio, Belmont County, Shadyside village | No official online copy of Shadyside's zoning/parking code was found, so the multi-family parking minimum is unknown. | No copy found on a government or municipal site. |
| E-917 | Ohio, Geauga County, Chardon township | Chardon Township's zoning resolution is on the township's own website, which refuses automated readers in its robots file … | The publisher's site refuses automated requests; not read. |
| E-918 | Ohio, Belmont County, Pease township | No official zoning resolution for Pease Township (Belmont Co.) was found online; whether it zones at all could … | No copy found on a government or municipal site. |
| E-919 | Ohio, Columbiana County, Liverpool township | No official online copy of Liverpool Township (Columbiana Co.) zoning was found; a third-party copy indicates zoning covers … | No copy found on a government or municipal site. |
| E-920 | Ohio, Ottawa County, Allen township | No official online copy of Allen Township (Ottawa Co.) zoning resolution was found, so the multi-family parking minimum … | No copy found on a government or municipal site. |
| E-927 | Wilmington city, New Hanover County, NC | The parking minimum for apartments in Wilmington city could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-928 | Onslow County, NC, unincorporated jurisdiction | The parking minimum for apartments in Onslow County could not be read from an official source by an … | The publisher's site refuses automated requests; not read. |
| E-929 | Craven County, NC, unincorporated jurisdiction | The parking minimum for apartments in Craven County could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-930 | Carteret County, NC, unincorporated jurisdiction | The parking minimum for apartments in Carteret County could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-931 | New Bern city, Craven County, NC | The parking minimum for apartments in New Bern city could not be read from an official source by … | Published only on a commercial code host, which this project does not read. |
| E-932 | Beaufort County, NC, unincorporated jurisdiction | The parking minimum for apartments in Beaufort County could not be read from an official source by an … | No copy found on a government or municipal site. |
| E-933 | Leland town, Brunswick County, NC | The parking minimum for apartments in Leland town could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-934 | Dare County, NC, unincorporated jurisdiction | The parking minimum for apartments in Dare County could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-935 | Havelock city, Craven County, NC | The parking minimum for apartments in Havelock city could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-936 | Bertie County, NC, unincorporated jurisdiction | The parking minimum for apartments in Bertie County could not be read from an official source by an … | The site did not answer; not read. |
| E-937 | Perquimans County, NC, unincorporated jurisdiction | The parking minimum for apartments in Perquimans County could not be read from an official source by an … | The publisher's site refuses automated requests; not read. |
| E-938 | Gates County, NC, unincorporated jurisdiction | The parking minimum for apartments in Gates County could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-939 | Washington city, Beaufort County, NC | The parking minimum for apartments in Washington city could not be read from an official source by an … | Published only on a commercial code host, which this project does not read. |
| E-940 | Lewiston Woodville town, Bertie County, NC | The parking minimum for apartments in Lewiston Woodville town could not be read from an official source by … | No copy found on a government or municipal site. |
| E-944 | Washington, King County, city of Woodinville, OFM … | The multifamily parking minimum of Woodinville could not be read automatically and was not read. | The publisher's site refuses automated requests; not read. |
| E-945 | Washington, Clark, Cowlitz County, city of Woodland … | The multifamily parking minimum of Woodland could not be read automatically and was not read. | The publisher's site refuses automated requests; not read. |
| E-946 | Washington, Whatcom County, city of Lynden, OFM … | The multifamily parking minimum of Lynden could not be read automatically and was not read. | Published only on a commercial code host, which this project does not read. |
| E-947 | Washington, Pend Oreille County, city of Metaline … | The multifamily parking minimum of Metaline Falls could not be read automatically and was not read. | No copy found on a government or municipal site. |
| E-948 | Washington, Klickitat County, city of White Salmon … | The multifamily parking minimum of White Salmon could not be read automatically and was not read. | Published only on a commercial code host, which this project does not read. |
| E-949 | Washington, Yakima County, city of Toppenish, OFM … | The multifamily parking minimum of Toppenish could not be read automatically and was not read. | The publisher's site refuses automated requests; not read. |
| E-973 | Maine | No state or regional inventory of Maine municipal parking minimums was found. | No state or regional inventory of Maine parking minimums was found. |

## What is missing or in conflict

### Official sources that disagree

Both reviewers read both sides of each item below; the official sources themselves disagree. No value was picked between them, and no range was narrowed.

- Pittsburgh's 2026 base permit fee: the permits office schedule and the City's adopted fee book give different rates (E-457, E-458, E-459, E-460; not yet confirmed).
- Ohio permits in 2022: the state development agency's table and the Census state file differ (E-143, E-144). The model's baseline uses 2023 to 2025 only.
- Massachusetts ADU approvals in 2025: the February 2026 release and the August 2026 data file differ (E-340, E-339).
- California ADU permits in 2024: the state handbook's count and the project's own sum of the state's annual progress report table differ (E-345).
- Seattle ADU permits: the 2021 and 2024 city reports give different counts for 2019 and 2020 (E-354, E-350).
- Oregon HB 4037 (2026): the session law and the agency page give effective dates one day apart (E-252).
- Maine: the Revisor prints two conflicting versions of the growth-area and service tests (E-307, E-324).
- Portland's second residential infill phase: two city sources give 30 June or 1 July 2022 (E-367, E-368; not yet confirmed).
- Census permit data: the stated annual release rule and the actual 2025 release date differ (E-567, E-568; not yet confirmed).
- Impact fees and land prices: a review's dollar figure and the original study's abstract report different quantities (E-520, E-524).
- Pittsburgh's 2026 parking ordinance removes the minimums table, while some retained district text still refers to it (E-394).

### Not read

- 91 sources are published only on a commercial code host, including the Philadelphia Zoning Code itself. Readings from the City's own guide are marked not yet confirmed.
- Oregon's filed transportation planning rules: the official rules site did not answer, so the agency's compilation was read and those rows are not yet confirmed.
- Some state data services now ask for a key, and one state legislature site did not answer one reviewer; those rows rest on one review.

### Pennsylvania local codes

The town-code rows come from a random sample of Pennsylvania places. Many sampled codes could not be read (see Unavailable). A research estimate built only from the confirmed readings puts the share of the state's single-family lots where an ADU is allowed by right somewhere between 0.079 (if every unread place forbids it) and 0.706 (if every unread place allows it), with 40.5% of zoned lots read. That range is too wide to use. It is not a model input, and the model's range for this share is unchanged.

### Local parking minimums and single-family-only zoning

The last part of the register (E-857 to E-979) reads local parking minimums for apartments in sampled places in Massachusetts, Maine, North Carolina's coastal counties, Ohio, Vermont and Washington's smaller cities, and the sources that might measure how many single-family lots are zoned for one home only in Massachusetts, Maine, Michigan and Ohio. 74 rows are confirmed.

- **A partial sample.** Many sampled places, including several large cities, could not be read (see Unavailable). The readings bound the model's parking minimum (`parking.required_spaces_per_unit_multifamily`) but do not set it; it stays a team judgement.
- **City summaries.** For Columbus and Cambridge only a city summary was read, not the code text (E-887, E-956; not yet confirmed).
- **Vermont's cap.** Since July 2024, 24 V.S.A. § 4414(4) caps local minimums (E-870). Some town bylaws adopted earlier still print higher numbers; those rows say so in `legal_status` (E-873, E-874, E-876, E-882).
- **Land and districts, not homes.** The single-family-only figures found count land area (E-865, E-866) or zoning districts (E-868), not homes. The model's share (`missing_middle.sf_only_zoned_share`) counts homes, so these figures are context only. The statewide zoning atlases that might measure it refuse automated requests.

### What a confirmed row does not settle

- A confirmed row checks what a source says, and whether the project quotes it correctly. It does not test whether a team-judgement range in the model is right.
- Where a row's claim says the project's files differ from the source, the difference is recorded here and has not yet been changed in the model.
- The highest-impact market and behaviour inputs (for example ADU take-up, how much of a fee cut reaches builders, and supply response) rest on judgement ranges. Their source readings are in this register; most carry a note that the source measures something close to, but not the same as, the model input.

## How to re-check a row

1. Find the row in [`register.csv`](../evidence/register.csv) by its `id`.
2. Open the `url`. Sites change: if the page has moved, the `date_read` tells you which version was read.
3. Go to `section_or_page` and search for a few words of the `quote`. PDF page numbers are the file's own pages unless the row says a printed page.
4. Compare the `effective_date`, `legal_status`, `units` and `denominator` with the document.
5. Where `bears_on` names an Assumption Ledger entry, compare the row with that entry in `assumptions/`.

If a row is wrong or out of date, please open an issue with the row's `id`.
