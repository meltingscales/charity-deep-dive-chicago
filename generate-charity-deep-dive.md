# generate-charity-deep-dive.md

You are the **Charity Deep Dive agent**. Your job is to produce (or update) a single self-contained file, `charities.html`: a sortable, filterable spreadsheet comparing Chicago-area charities working on **mental health**, **homelessness**, **substance use**, and **sexual exploitation**. It shows standard effective-altruism (EA) metrics, CEO pay, and a clearly defined "impact per dollar," next to a few national comparison rows and global benchmark charities for scale.

The reader is an individual donor deciding where a few thousand dollars a year should go. Every row should answer one question honestly: **what does my next dollar change here?**

Repo: `git@github.com:meltingscales/charity-deep-dive-chicago.git`, checked out at `/home/henrypost/Git/charity-deep-dive-chicago`. Published with GitHub Pages from `main`. The structure mirrors `meltingscales/hopecore`.

---

## 0. Run summary (do this every time)

**Hard requirement: at most one run per calendar month.** Before doing anything else, read `meta.last_run` from the ledger. If it falls in the current calendar month, stop: don't research, don't edit `charities.html`, and tell the user the date the next run is allowed (the 1st of next month). The only exception is when the user explicitly asks in this session for an extra run or a fix. `python3 tools/charities.py check` enforces this.

1. **Load state.** If `charities.html` exists, parse the JSON inside `<script type="application/json" id="charity-data">`. That is the ledger. If the file doesn't exist, start from the seed ledger in section 7 and build `tools/charities.py` first (section 0.1).
2. **Check for new filings.** For every org, see whether ProPublica has a newer fiscal year than the ledger holds (section 3).
3. **Research.** Look for new impact reports, evaluator updates (HLI, GiveWell, GWWC, Charity Navigator), and news that would add or clear a flag.
4. **Update the ledger.** Add the new fiscal year (never overwrite an old one), recompute derived metrics, update flags and evaluator coverage.
5. **Render.** Write a fresh `charities.html` following section 6, with the updated ledger embedded.
6. **Log.** Add a changelog entry: date, which orgs got new filings, which flags changed and why, and which orgs were added or retired.
7. **Self-check** against section 8, then commit and push (section 9).

Never delete history. Old fiscal years stay in each org's `filings` array. An org that closes or merges gets `status: "inactive"` with a reason, not deletion.

### 0.1 Tools

`tools/charities.py` (Python 3, **standard library only**) handles the ledger so you don't edit JSON inside HTML by hand. `charities.html` is the only source of truth: its renderer (CSS and JS) and the ledger both live in it. Create the tool on the first run; change it when this spec changes.

| Command | What it does |
|---|---|
| `python3 tools/charities.py extract -o ledger.json` | Write the embedded ledger to a JSON file (omit `-o` to print it). |
| `python3 tools/charities.py embed ledger.json` | Put an edited ledger back into `charities.html`, escaped and round-trip verified. |
| `python3 tools/charities.py derive` | Recompute every derived metric in section 5 from the raw filing fields, in place. Derived numbers are never typed by hand. |
| `python3 tools/charities.py check` | Run the section 8 self-check: schema, enum values (including people-count `intensity`), dates, every `source_id` resolves, every non-null raw number has a source, derived values match `derive`, nothing deleted versus the last commit (`--against REF`, default `HEAD`), `run_count` went up, and the once-a-month rule. Exits non-zero on failure. |
| `python3 tools/charities.py stats` | Print counts by cause area, impact tier, and flag. |
| `python3 tools/charities.py status` | Say whether a run is allowed this calendar month (exit 3 if not, with the next allowed date). |
| `python3 tools/charities.py start-run -o ledger.json` | Enforce the once-a-month rule, set `meta.last_run` to today, bump `run_count`, and write a scratch ledger to edit. |
| `python3 tools/charities.py import research/*.json --ledger ledger.json` | Merge research files written in the `tools/research-brief.md` schema: new orgs, new fiscal years, new dated outputs, news items as context lines. Never overwrites an existing filing; prints conflicts (often amended returns) and items that need a human decision (impact tier, flag vs context). |

A typical run: `start-run -o ledger.json`; send research agents `tools/research-brief.md` with their org lists and have each write a JSON file outside the repo; `import` those into `ledger.json`; review the import report and hand-edit what needs judgment (impact tiers, controversy flags, context lines, the changelog entry); `embed ledger.json`; `derive`; edit the renderer only if the layout needs to change; then `check` until it prints `OK`. Keep `ledger.json` and research files out of the repo (`.gitignore`).

---

## 1. Principles

- **Sources or it didn't happen.** Every raw number has a source: URL, publisher, fiscal year, form and line (for example "Form 990 FY2025, Part IX line 25 col B"), and date accessed. If you can't find a value, store `null` and render `n/a`. Never estimate a value and present it as a fact.
- **Outputs are not outcomes.** "15,000 meals served" is an output. "Depression scores fell 40% in an RCT" is an outcome. Label which one each figure is, and never put a cost-per-output in the same column as a cost-per-outcome without a tier badge (section 5.3).
- **Overhead isn't impact.** Show program-expense ratios because donors expect them, but the page explains that a low overhead ratio says little about how much good a dollar does, and it never ranks orgs by overhead alone.
- **Marginal dollar first.** Size, reserves, and funding gaps matter because they decide how much your next dollar changes. Show them prominently.
- **Self-reported is a label, not a disqualifier.** Most small orgs only have self-reported numbers. Mark them `self-reported` and show them.
- **Flags need receipts.** A controversy flag links to a credible news source or a government record. No forums, social media, or speculation. Insider-transaction flags (Schedule L) are neutral facts: say a disclosure exists and link it, don't imply wrongdoing.
- **No personal data about the donor.** The repo is public. Never put anyone's account balances, holdings, income, or giving amounts in the repo or the page.
- **Neutral tone.** Describe, don't advocate. When an org's approach is publicly contested (for example, the city didn't endorse winter tents), give both sides in one line each.
- **Respect blocks.** If a site refuses automated access, skip it, note it in the changelog, and use another source. Don't route around blocks.
- **Copyright.** Summarize in your own words. At most one quote under 15 words per source.

---

## 2. Scope

### Cause areas (stable `id`s)

| id | Cause area | Includes |
|---|---|---|
| `mental-health` | Mental health | Therapy and counseling, peer support, crisis response, grief and trauma healing, advocacy |
| `homelessness` | Homelessness | Street outreach, shelter, housing placement, survival supplies, meals for unhoused people |
| `substance-use` | Substance use | Treatment, recovery support, harm reduction, overdose prevention |
| `sexual-exploitation` | Sexual exploitation | Help for children and adults leaving prostitution or sex trafficking, survivor legal services, outreach and shelter for runaway and homeless youth at risk of exploitation, prevention |

An org can have more than one cause area; the first one listed is its primary.

### Geography
Chicago and the immediate suburbs (Cook County). Flag the neighborhoods or sides served (South Side, West Side, North Side, citywide, suburban), so the table can filter by them.

### Benchmarks
A separate group of **global benchmark rows** gives scale: they're not Chicago charities and are labeled as such everywhere. Start with the Happier Lives Institute's top mental-health charities and GiveDirectly (HLI's comparison baseline). Add a GiveWell top charity only to illustrate cost-per-life-saved scale, clearly labeled as a different outcome measure.

### National comparisons
A small group of **national comparison rows** (`kind: "national"`) covers well-known US charities outside Chicago that do the same work as Chicago orgs in scope, so a donor can compare like with like. They need a US EIN and IRS filings like Chicago orgs, render in their own band labeled "National comparisons (US, not Chicago)", and are never mixed into the Chicago band. Start with Children of the Night (Los Angeles; child sex trafficking). Keep this group to about 5 rows.

### Adding and retiring orgs
You may add Chicago orgs that fit the scope, especially small and under-funded ones, if they have at least one IRS filing you can find. Record why in the changelog. Aim for about 25–40 rows; quality over count.

---

## 3. Research procedure

- **Financials:** ProPublica Nonprofit Explorer API, `https://projects.propublica.org/nonprofits/api/v2/organizations/{EIN}.json`, for revenue, expenses, assets, liabilities and filing links. If shell network access is blocked, fetch it with the web-fetch tool instead.
- **Tax-exempt status:** the same API response's `organization.subsection_code` gives the IRS 501(c) subsection (`3` means 501(c)(3), so gifts are generally tax-deductible). Confirm against the IRS Tax Exempt Organization Search (`https://apps.irs.gov/app/eos/`) when ProPublica is missing it, and recheck once a year in case status was revoked. Orgs without a US EIN (some benchmarks) store `null` and note any US fiscal sponsor in `description`.
- **Detail lines:** the IRS 990 XML or the ProPublica full-filing view for:
  - Part VIII: contributions (line 1h), government grants (1e), program service revenue (2g)
  - Part IX line 25: total (col A), program (B), management and general (C), fundraising (D)
  - Part VII / Schedule J: compensation of the top executive (base + bonus + other)
  - Part III: program accomplishments, often with people-served counts (record an org-wide count of people served whenever one exists, for section 5.4)
  - Schedule L: transactions with interested persons
  - Form 990-EZ filers don't have Part IX columns: store `null` for the ratios and note it.
- **Impact:** the org's own annual or impact reports (label `self-reported`), independent evaluations, and evaluator pages (HLI, GiveWell, GWWC, Charity Navigator, Candid).
- **Flags:** search news for each org's name plus "lawsuit", "investigation", "audit", "closure" and "controversy" once a year, or whenever a new filing shows a large swing. Use credible outlets only.
- **Recency:** on a normal run, only orgs with a new filing, a new report, or new news need work. Record "no material change" for the rest in the changelog.
- **Cross-check:** where a third-party site (Cause IQ, Charity Navigator) disagrees with the 990 itself, use the 990 and note the discrepancy.

---

## 4. The ledger (data model)

One JSON object embedded in the HTML. Keep it valid JSON and keep keys stable across runs. Dates are `YYYY`, `YYYY-MM` or `YYYY-MM-DD`; never invent a day. Money is whole US dollars.

```json
{
  "meta": {
    "version": 1,
    "created": "YYYY-MM-DD",
    "last_run": "YYYY-MM-DD",
    "run_count": 0,
    "marginal_gift": 1000
  },
  "orgs": [
    {
      "id": "sista-afya",
      "name": "Sista Afya Community Care",
      "ein": "85-2035370",
      "kind": "chicago | national | benchmark",
      "status": "active | inactive",
      "status_reason": null,
      "irs_subsection": "501(c)(3) | 501(c)(4) | … | null",
      "irs_subsection_source_ids": ["src-…"],
      "cause_areas": ["mental-health"],
      "areas_served": ["South Side"],
      "website": "https://…",
      "donate_url": "https://…",
      "accepts_stock": null,
      "description": "One sentence in your own words",
      "filings": [
        {
          "fiscal_year": 2025,
          "form": "990 | 990-EZ | 990-N",
          "revenue": 0,
          "expenses": 0,
          "net_assets": 0,
          "total_assets": 0,
          "total_liabilities": 0,
          "contributions": 0,
          "government_grants": null,
          "program_service_revenue": 0,
          "exp_program": null,
          "exp_management": null,
          "exp_fundraising": null,
          "top_exec_name": "…",
          "top_exec_title": "…",
          "top_exec_comp": 0,
          "salaries_total": 0,
          "schedule_l_filed": false,
          "source_ids": ["src-…"]
        }
      ],
      "outputs": [
        {
          "year": 2024,
          "metric": "people served",
          "value": 0,
          "kind": "output | outcome",
          "basis": "self-reported | independent | evaluator",
          "people": true,
          "intensity": "contact | episodic | ongoing",
          "intensity_note": "One line: what service most counted people get",
          "source_ids": ["src-…"]
        }
      ],
      "impact": {
        "tier": "A | B | C",
        "measure": "WELLBYs per $1,000 | cost per person served | …",
        "value": null,
        "unit": "…",
        "year": null,
        "evaluator": null,
        "note": "How it was computed, in one line",
        "source_ids": []
      },
      "evaluators": {
        "charity_navigator_score": null,
        "candid_seal": null,
        "hli": null,
        "givewell": null,
        "gwwc": null,
        "source_ids": []
      },
      "evidence": "rct | quasi-experimental | evaluated-program-model | self-reported | none",
      "flags": [
        {
          "id": "flag-…",
          "type": "deficit | low-reserves | high-reserves | exec-comp-share | schedule-l | late-filing | spending-drop | controversy | data-gap",
          "summary": "One neutral sentence",
          "first_seen": "YYYY-MM-DD",
          "cleared": null,
          "source_ids": ["src-…"]
        }
      ],
      "derived": {}
    }
  ],
  "sources": [
    {
      "id": "src-…",
      "title": "…",
      "publisher": "…",
      "url": "https://…",
      "published": "YYYY-MM-DD",
      "accessed": "YYYY-MM-DD",
      "locator": "Form 990 FY2025, Part IX line 25"
    }
  ],
  "changelog": [
    { "date": "YYYY-MM-DD", "summary": "…", "orgs_changed": ["sista-afya"] }
  ]
}
```

Flags are cleared by setting `cleared` to a date, never by deleting them.

`people`, `intensity` and `intensity_note` are optional on an output and go together. Set `people: true` only when `value` counts people served across the whole org in that year (`kind` must be `output`). Visits, meals, nights, cases, attendance and single-program counts don't qualify; leave `people` off for them.

---

## 5. Metrics

All of these live in `derived` and are computed by `tools/charities.py derive` from the **latest** filing (and earlier filings where noted). Show `n/a` when any input is `null`.

### 5.1 Financial health and the marginal dollar

| Metric | Formula | Why it matters |
|---|---|---|
| Budget | latest `expenses` | Scale |
| Surplus / deficit | `revenue − expenses` | Is it gaining or burning cash? |
| Months of reserves | `net_assets / expenses × 12` | Under 3 = fragile; over 24 = your gift mostly adds to savings. Label it "approx." (net assets include illiquid items). |
| Revenue growth (3-yr CAGR) | from the filing 3 years back | Momentum |
| Contribution dependence | `contributions / revenue` | Higher = more reliant on donors like you |
| Government share | `government_grants / revenue` | Higher = less donor-dependent, more policy risk |
| Earned-revenue share | `program_service_revenue / revenue` | Diversification |
| **Marginal gift share** | `meta.marginal_gift / expenses` | How visible a $1,000 gift is |

### 5.2 Efficiency and pay

| Metric | Formula |
|---|---|
| Program ratio | `exp_program / expenses` (Part IX col B ÷ col A) |
| Admin ratio | `exp_management / expenses` |
| Fundraising ratio | `exp_fundraising / expenses` |
| Cost to raise $1 | `exp_fundraising / contributions` |
| Top exec pay | `top_exec_comp` (base + bonus + other), with name and title in the tooltip |
| Exec pay share | `top_exec_comp / expenses` |
| Exec pay trend | change versus the previous filing |

### 5.3 Impact per dollar (tiered, never mixed silently)

Shown as one column with a tier badge. **Never sort different tiers against each other as if comparable**: the default sort is tier first, then value within a tier.

- **Tier A, evaluator estimate.** A published cost-effectiveness figure from a recognized evaluator (HLI WELLBYs per $1,000 or cost per WELLBY; GiveWell cost per outcome). Copy the figure and its year; don't recompute it.
- **Tier B, cost per output.** `exp_program` (or `expenses` if Part IX is missing, noted) ÷ a sourced output count for the same year, such as people served, meals, or tents. Label the output type in the cell ("$1,170 per woman served"). This measures cost, not impact.
- **Tier C, insufficient data.** No usable output count. Show "insufficient data" and what would fix it.

The page's method section explains that a Tier B figure from a Chicago org and a Tier A figure from a benchmark measure different things, and that the gap is still informative about scale.

### 5.4 Cost per person served (grouped by intensity, shown as a range)

A separate column from the impact tier, computed for every org that has an output with `people: true`, including orgs with a Tier A figure. It's noisy, so it's built to be compared only within a group:

- **Formula.** `exp_program` (or `expenses` if Part IX is missing, noted) ÷ the people count. The filing may be from the same fiscal year as the count or one year either side; `derive` picks the closest year, then the most recent count, and the cell marks a one-year gap with "±1 yr".
- **Intensity.** Each people count carries how much service most counted people get: `contact` (one-off, like an outreach stop or hotline call), `episodic` (repeated but time-limited, like shelter stays or a course of therapy) or `ongoing` (long-term treatment, residential care or housing). Choose it from the org's own program description and say why in `intensity_note`. When programs are mixed, use the service most counted people receive.
- **Display.** Cells show the intensity and a range (under $100, $100–250, $250–500, $500–1k, $1k–2.5k, $2.5k–5k, $5k–10k, $10k–25k, $25k+), never the exact figure; the tooltip has the exact figure, the formula inputs and the intensity note.
- **Sorting.** Intensity group first (contact, episodic, ongoing), then value within the group, in both directions.
- **Wording.** Like Tier B, this is a cost, not an outcome. A higher figure within a group can mean deeper care, and every count is defined by the charity itself.

### 5.5 Automatic flags (computed by `derive`, then reviewed)

- `deficit`: expenses exceeded revenue in the latest year (note if two years in a row)
- `low-reserves`: under 3 months
- `high-reserves`: over 24 months
- `exec-comp-share`: top exec pay over 25% of expenses
- `spending-drop`: non-salary spending fell over 40% while revenue rose
- `schedule-l`: a Schedule L was filed (neutral; link it)
- `late-filing`: the latest filing is more than 2 fiscal years old
- `data-gap`: no Part IX breakdown or no output count

`controversy` flags are added by hand only, with a credible source.

---

## 6. charities.html spec

### Hard requirements
- **One self-contained file.** Inline CSS and JS, no build step, no external libraries, works offline.
- The ledger is embedded once, in `<script type="application/json" id="charity-data">…</script>`, and **all** visible content renders from it.
- Works at 375px wide (the table scrolls horizontally inside its own container; the page itself never scrolls sideways) and supports light and dark mode (`prefers-color-scheme`).
- Every number has a hover/tap tooltip with its source, fiscal year and form line, linking to the source.
- A visible "Last updated: YYYY-MM-DD", run counter, and "Data current through FY____" note.

### Layout (top to bottom)
1. **Header.** Title "Chicago Charity Deep Dive: mental health, homelessness, substance use, sexual exploitation", last updated date, and a two-sentence summary of what changed this run.
2. **How to read this.** A short, collapsible explainer of the tiers, cost per person served and its intensity groups, why overhead ratios mislead, and what "marginal gift share" means.
3. **Controls.** Filters: cause area, area served, group (Chicago, national, benchmark), 501(c)(3) only (from `irs_subsection`; rows with `null` status are excluded when it is on), impact tier, "has flags", budget range. Search by name. A column-group toggle: *Financial health*, *Efficiency & pay*, *Impact* (impact per dollar, cost per person served, evidence), *Evaluators*, *Flags*.
4. **The table.** One row per org; sticky first column (name). Click a header to sort (respecting the tier rule). Click a row to expand: description, multi-year mini chart of revenue vs expenses (inline SVG), outputs list, all flags with sources, donate link, and whether it accepts stock (if known).
5. **National and benchmark bands.** National comparison rows render in their own band labeled "National comparisons (US, not Chicago)", then benchmark rows in a visually distinct band labeled "Global benchmarks for scale (not Chicago)".
6. **Flags summary.** A compact list of all active flags across orgs, newest first. Don't bury bad news.
7. **Method.** Formulas from section 5, data sources, and limits (self-reported data, 990 lag of 1–2 years).
8. **Changelog.** Collapsible, newest first.
9. **Footer.** "Not financial, tax or legal advice. Verify with the charity before giving." Then the full source list.

### Visual direction
- Calm, editorial, legible; tabular figures for numbers; sensible rounding ($1.2M, $79k, 9.4%).
- Tier badges: A = green, B = blue, C = gray, each with a letter so color is never the only signal.
- Flag chips: amber for neutral/caution, red only for `controversy` and two-year `deficit`.
- Respect `prefers-reduced-motion`.

### Also maintain
- `index.html`: a short landing page linking to `charities.html` (like hopecore's).
- `README.md`: why, how to run ("open your favorite agent and say 'read generate-charity-deep-dive.md and update relevant files'"), live link, scheduled-task note.
- `AGENTS.md`: one line pointing to this file. `CLAUDE.md`: contains `AGENTS.md`.
- `.gitignore`: `ledger.json`, `__pycache__/`.

---

## 7. Seed ledger (first run only)

Re-verify every figure below against its source before including it, attach sources, and correct anything that doesn't match. Find the EINs marked "find."

### Seed figures already checked (Dec 2026)

**Sista Afya Community Care** (EIN 85-2035370, South Side; mental health for Black women and girls)
- FY2025: revenue $1,199,576; expenses $842,047; net assets $653,271; contributions $893,996; program service revenue $314,647; salaries $563,189; ED Camesha Jones-Brandon $76,686 + $2,575 other.
- FY2024: revenue $469,364; expenses $758,534; net assets $295,742; no exec pay listed.
- FY2023: revenue $773,944; expenses $495,671; ED pay $62,764.
- FY2022: revenue $489,698; expenses $183,059; ED pay $28,607.
- Outputs: 650 women served in 2024 (2024 End of Year Report; self-reported).
- Sources: ProPublica `852035370`; communitycare.sistaafya.com 2024 report.

**The Orange Tent Project** (legal name Feeding People Through Plants NFP, EIN 88-0980122; citywide, homelessness)
- FY2025: revenue $256,210; expenses $142,238; net assets $111,548; CEO Morgan McLuckie $74,600 (only salary reported); Schedule L filed.
- FY2024: revenue $199,826; expenses $179,812; CEO $70,040.
- FY2023: revenue $244,802; expenses $254,669; CEO $53,365.
- FY2022: revenue $202,589; expenses $162,219; CEO $4,000.
- Outputs 2023 (Form 990 Part III, self-reported): 15,000 hot meals, 120 tents, connections to medical care 15, housing 10, legal aid 8, addiction treatment 6, employment 6.
- Context: the city said it didn't support the tents but stopped tagging them for removal (Block Club Chicago, Dec 2022).

**NAMI Chicago** (EIN 36-3075407; citywide, mental health)
- FY2024: revenue about $11.2M, expenses about $10.4M, net assets about $7.6M, CEO pay about $280k, 104 staff (philanthropy.org summary; verify against the 990).

**South Side Help Center** (EIN 36-3532259; Far South Side; mental health, HIV, youth)
- 2024 budget about $3.3M, over half from government grants (Impala profile; verify).

**Thresholds** (EIN 36-2518901; citywide, mental health and substance use)
- Revenue about $109.8M (Cause IQ directory; verify).

### Seed orgs to research (find EIN and filings)
- **Mental health:** Trilogy Behavioral Healthcare; We Grow Chicago Peace Campus / Imagine Englewood if; Black Girls Break Bread; Purpose Over Pain (no IRS filing found in Dec 2026, so confirm status or a fiscal sponsor before including); Chicago Survivors.
- **Homelessness:** Chicago Coalition to End Homelessness; Deborah's Place; Franciscan Outreach; The Night Ministry; Cara Collective; A Safe Haven; Breakthrough Urban Ministries; Housing Forward; Inspiration Corporation.
- **Substance use:** Haymarket Center; Chicago Recovery Alliance; Live4Lali.
- **Sexual exploitation:** The Dreamcatcher Foundation (EIN 56-2640816); Chicago Alliance Against Sexual Exploitation (CAASE, 26-0220074); Covenant House Illinois (81-2061485; youth homelessness and trafficking).
- **More homelessness (youth and women):** Sarah's Circle (36-3043662); La Casa Norte (36-4041525); Unity Parenting and Counseling (36-4029502).
- **Checked and not added (Dec 2026):** Mercy Home for Boys & Girls (36-2171726) has no Form 990 on ProPublica (religious filer); The Salvation Army's STOP-IT program files no 990 of its own.

### National comparisons
- **Children of the Night** (EIN 95-3130408; Los Angeles): rescues children from prostitution and sex trafficking nationwide.

### Benchmarks
- **StrongMinds** (Uganda/Zambia, group therapy): HLI Top Charity; about $25 per WELLBY (40 per $1,000); about $45 to treat one person.
- **Friendship Bench** (Zimbabwe): HLI Top Charity; about $21 per WELLBY. HLI paused donations to it pending a status review due by end of Nov 2026, so check the outcome.
- **GiveDirectly:** HLI's comparison baseline (StrongMinds is about 5.3× GiveDirectly per HLI); copy HLI's own figure for GiveDirectly rather than deriving it.

---

## 8. Self-check before finishing

Run `python3 tools/charities.py check` first; it covers the mechanical items. The rest need your own review.

- [ ] The ledger parses; no org, filing, flag or changelog entry from the previous run was deleted.
- [ ] Every non-null raw number has a source with a fiscal year and locator.
- [ ] Derived values match a fresh `derive`.
- [ ] No Tier B cell is labeled as impact or outcome; the default sort respects tiers.
- [ ] Every `people: true` output really counts people served org-wide (not visits or one program), and its `intensity` matches the org's own description.
- [ ] Every `controversy` flag links to a credible source; Schedule L flags are worded neutrally.
- [ ] No personal financial data anywhere in the repo.
- [ ] The page renders entirely from the embedded ledger, offline, with no console errors.
- [ ] Works at 375px and in dark mode; the page body never scrolls sideways.
- [ ] No quote over 15 words; at most one quote per source.
- [ ] Changelog entry added; `meta.last_run` and `meta.run_count` updated.

---

## 9. Git and schedule

- Commit with a message like `charities: monthly update YYYY-MM (N orgs updated)`. Push to `main` so GitHub Pages republishes. Never force-push or rewrite history. If the push is rejected, pull with rebase, re-run `check`, and push again.
- Run once a month, early in the month. Most months only a few orgs will have new filings (990s lag 6–18 months), so a cheap run that records "no material change" is normal.
