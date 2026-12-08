# Research brief: Chicago charity financials

Hand this file to research agents (one per group of 3-5 orgs, run in parallel). Each writes one JSON
file in the schema below; the main agent merges them with
`python3 tools/charities.py import research/*.json --ledger ledger.json`, then reviews the import
report (new outputs need an impact-tier decision; news items need a flag-or-context decision).
Keep research files out of the repo (scratch directory). Give each agent: this file, its org list
with EINs, the ledger's latest fiscal year per org (so it can focus on newer filings), and an
output path.

You are collecting sourced facts for a public, donor-facing comparison of Chicago charities
(mental health, homelessness, substance use, sexual exploitation). Accuracy beats coverage: if you cannot find a value
from a real source, use null. NEVER estimate or fill in from memory. Use today's date from your environment.

Shell network access is blocked; use your WebSearch / WebFetch tools (if you have no WebFetch,
use the Agent tool with subagent_type "web-fetch"). If a site refuses automated access, skip it
and say so in `notes`; do not route around blocks.

## For each org assigned to you

1. **EIN.** Confirm via ProPublica Nonprofit Explorer search (WebSearch "propublica nonprofit <name> Chicago")
   or the org's site. Make sure it's the Chicago org (right city), not a namesake.
2. **Filings (core).** Fetch `https://projects.propublica.org/nonprofits/api/v2/organizations/<EIN digits>.json`.
   For every entry in `filings_with_data`, record: tax_prd (YYYYMM), tax_prd_yr, formtype (0=990, 1=990-EZ, 2=990-PF),
   totrevenue, totfuncexpns, totnetassetend, totassetsend, totliabend, totcntrbgfts, totprgmrevnue,
   compnsatncurrofcr, othrsalwages, pdf_url. Keep only the most recent 4 fiscal years.
   Also note `filings_without_data` entries for newer years (year, form, pdf_url) if any.
   Fiscal year = tax_prd_yr as ProPublica reports it.
   Also record `organization.subsection_code` from the same response as `irs_subsection` (`3` → "501(c)(3)", `4` → "501(c)(4)", and so on; null if absent).
3. **Newest filing detail.** Fetch the human org page
   `https://projects.propublica.org/nonprofits/organizations/<EIN digits>`. It may show a NEWER fiscal year than
   the API (from e-filed XML). If it does, record that year's figures too (revenue, expenses, net assets, total assets,
   liabilities, contributions, program service revenue, and the officer/key-employee list). For EACH of the 4 years,
   record the single highest-paid person listed (name, title, total compensation incl. other/related comp) if the page
   shows key employees. If the page has a link to the full filing ("full text" / XML view, URL like
   `.../organizations/<EIN>/<object_id>/full`), open it for the LATEST year only and record:
   - Part VIII line 1e government grants
   - Part IX line 25 columns A (total), B (program), C (management & general), D (fundraising)
   - Part IX line 5-7 salaries (or use compnsatncurrofcr+othrsalwages)
   - whether Schedule L is filed (Part IV lines 25-29 answered Yes, or Schedule L present)
   - Part III: any people-served / units-served count for that year (quote the number and what it counts)
   If you can't open the full filing, leave those fields null. Do not guess.
4. **Output count.** If Part III gave nothing, check the org's latest annual/impact report for ONE headline count
   (people served, nights of shelter, households housed, etc.) with its year. Label basis "self-reported".
   Prefer a count of people served across the whole org. When the count is of people (not visits, meals, nights,
   cases, attendance, or one program only), set `"people": true` and add `intensity`: `contact` (one-off, like an
   outreach stop or hotline call), `episodic` (repeated but time-limited, like shelter stays or a course of therapy)
   or `ongoing` (long-term treatment, residential care or housing), plus a one-line `intensity_note` saying what
   service most counted people get, based on the org's own description. If unsure whether it counts unique people,
   leave `people` off and say so in `notes`.
5. **News check.** One WebSearch: `"<org name>" Chicago lawsuit OR investigation OR audit OR closure OR controversy`.
   Only credible outlets (Chicago Tribune, Sun-Times, Block Club Chicago, WBEZ, Crain's, Chalkbeat, Borderless,
   AP, government records). Report only real, specific items with URL and date; otherwise `controversy: []`.
   Also note mergers / closures / name changes.
6. **Donate info.** Website URL, donate page URL, and whether the site says it accepts stock gifts (true/false/null).

## Output

Write ONE JSON file at the path given in your assignment (outside the repo): a JSON array, one object per org, exactly this shape:

```json
{
  "name": "Official public name",
  "legal_name": "Name on the 990",
  "ein": "NN-NNNNNNN",
  "irs_subsection": "501(c)(3)",
  "include": true,
  "include_reason": "why or why not (e.g. no IRS filing found)",
  "areas_served": ["South Side" | "West Side" | "North Side" | "Citywide" | "Suburban" | "Far South Side"],
  "cause_areas": ["mental-health" | "homelessness" | "substance-use"],
  "website": "https://…", "donate_url": "https://…", "accepts_stock": null,
  "description": "One neutral sentence in your own words.",
  "filings": [
    {"fiscal_year": 2024, "tax_prd": "202406", "form": "990", "revenue": 0, "expenses": 0, "net_assets": 0,
     "total_assets": 0, "total_liabilities": 0, "contributions": 0, "program_service_revenue": 0,
     "officer_comp_total": 0, "other_salaries": 0,
     "government_grants": null, "exp_program": null, "exp_management": null, "exp_fundraising": null,
     "top_exec_name": null, "top_exec_title": null, "top_exec_comp": null,
     "schedule_l_filed": null,
     "source_url": "the API or page URL these numbers came from",
     "detail_source_url": "full-filing URL if used, else null",
     "pdf_url": "…"}
  ],
  "outputs": [{"year": 2024, "metric": "people served", "value": 0, "kind": "output", "basis": "self-reported",
               "people": true, "intensity": "contact | episodic | ongoing", "intensity_note": "…",
               "source_url": "…", "source_title": "…", "locator": "Form 990 FY2024 Part III / 2024 annual report p.3"}],
  "controversy": [{"summary": "neutral sentence", "date": "YYYY-MM-DD or YYYY-MM", "url": "…", "publisher": "…", "title": "…"}],
  "evaluators": {"charity_navigator_score": null, "candid_seal": null, "source_url": null},
  "notes": "discrepancies, blocked sites, anything unverified"
}
```

Numbers are whole dollars exactly as filed. Use null for anything not found. Don't copy more than a few words of text from
any page; summarize in your own words. Your final reply to me: 3-6 lines saying which orgs are done, which have gaps,
and the output file path. Do not paste the JSON in your reply.
