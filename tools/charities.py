#!/usr/bin/env python3
"""Ledger tool for charities.html (standard library only).

Commands:
  extract [-o FILE]        print / write the embedded ledger JSON
  embed FILE               put a ledger back into charities.html (escaped, round-trip verified)
  derive                   recompute derived metrics, Tier B impact values, cost per person served
                           and automatic flags, in place
  check [--against REF] [--allow-extra-run]
                           run the self-check (spec section 8); exits non-zero on failure
  stats                    counts by cause area, impact tier, cost-per-person intensity and flag type
  status [--date D]        say whether a run is allowed this month (exit 3 if not)
  start-run [-o ledger.json] [--date D] [--allow-extra-run]
                           enforce once-a-month, bump last_run/run_count, write a scratch ledger
  import FILE... [--ledger ledger.json] [--accessed D]
                           merge research JSON (tools/research-brief.md schema): new orgs, new
                           fiscal years, new dated outputs, news context; never overwrites

See generate-charity-deep-dive.md for the spec.
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML = os.path.join(ROOT, "charities.html")
TAG_RE = re.compile(
    r'(<script type="application/json" id="charity-data">)(.*?)(</script>)', re.S
)

CAUSES = {"mental-health", "homelessness", "substance-use", "sexual-exploitation"}
KINDS = {"chicago", "national", "benchmark"}
STATUSES = {"active", "inactive"}
FORMS = {"990", "990-EZ", "990-N"}
TIERS = {"A", "B", "C"}
EVIDENCE = {"rct", "quasi-experimental", "evaluated-program-model", "self-reported", "none"}
FLAG_TYPES = {
    "deficit", "low-reserves", "high-reserves", "exec-comp-share", "schedule-l",
    "late-filing", "spending-drop", "controversy", "data-gap",
}
AUTO_TYPES = FLAG_TYPES - {"controversy"}
OUTPUT_KINDS = {"output", "outcome"}
# how much service one counted person gets (spec section 5.4); the order is the sort order
INTENSITIES = ["contact", "episodic", "ongoing"]
# display buckets for cost per person served: (upper bound exclusive, label); None = no upper bound
PER_PERSON_BUCKETS = [
    (100, "under $100"), (250, "$100–250"), (500, "$250–500"), (1000, "$500–1k"),
    (2500, "$1k–2.5k"), (5000, "$2.5k–5k"), (10000, "$5k–10k"), (25000, "$10k–25k"), (None, "$25k+"),
]
IRS_SUBSECTION_RE = re.compile(r"^501\(c\)\(\d{1,2}\)$")
BASES = {"self-reported", "independent", "evaluator"}
DATE_RE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
RAW_NUM_FIELDS = [
    "revenue", "expenses", "net_assets", "total_assets", "total_liabilities",
    "contributions", "government_grants", "program_service_revenue", "exp_program",
    "exp_management", "exp_fundraising", "top_exec_comp", "salaries_total",
]


# ---------------------------------------------------------------- io

def read_html(path=HTML):
    with open(path, encoding="utf-8") as f:
        return f.read()


def ledger_from_html(text):
    m = TAG_RE.search(text)
    if not m:
        raise SystemExit("charity-data script tag not found")
    return json.loads(m.group(2))


def dump(ledger):
    s = json.dumps(ledger, indent=1, ensure_ascii=False)
    # keep the HTML parser from ending the script early; "\/" is a valid JSON escape
    return s.replace("</", "<\\/").replace("<!--", "<\\u0021--")


def cmd_extract(a):
    led = ledger_from_html(read_html())
    s = json.dumps(led, indent=1, ensure_ascii=False)
    if a.o:
        with open(a.o, "w", encoding="utf-8") as f:
            f.write(s + "\n")
    else:
        print(s)


def cmd_embed(a):
    with open(a.file, encoding="utf-8") as f:
        led = json.load(f)
    text = read_html()
    payload = "\n" + dump(led) + "\n"
    new = TAG_RE.sub(lambda m: m.group(1) + payload + m.group(3), text, count=1)
    if ledger_from_html(new) != led:
        raise SystemExit("round-trip verification failed; charities.html not written")
    with open(HTML, "w", encoding="utf-8") as f:
        f.write(new)
    print("embedded %d orgs, %d sources" % (len(led["orgs"]), len(led["sources"])))


# ---------------------------------------------------------------- derive

def ratio(a, b, nd=4):
    if a is None or b in (None, 0):
        return None
    return round(a / b, nd)


def latest_filings(org):
    return sorted(org.get("filings", []), key=lambda f: f["fiscal_year"], reverse=True)


def derive_org(org, meta):
    today = meta["last_run"]
    fs = latest_filings(org)
    d = {}
    if fs:
        f = fs[0]
        prev = fs[1] if len(fs) > 1 else None
        exp, rev = f.get("expenses"), f.get("revenue")
        d["latest_fy"] = f["fiscal_year"]
        d["budget"] = exp
        d["surplus"] = rev - exp if rev is not None and exp is not None else None
        d["reserves_months"] = (
            round(f["net_assets"] / exp * 12, 1)
            if f.get("net_assets") is not None and exp else None
        )
        base = next((x for x in fs if x["fiscal_year"] == f["fiscal_year"] - 3), None)
        if base and base.get("revenue") and rev is not None and base["revenue"] > 0 and rev > 0:
            d["revenue_cagr_3y"] = round((rev / base["revenue"]) ** (1 / 3) - 1, 4)
        else:
            d["revenue_cagr_3y"] = None
        d["contribution_share"] = ratio(f.get("contributions"), rev)
        d["government_share"] = ratio(f.get("government_grants"), rev)
        d["earned_share"] = ratio(f.get("program_service_revenue"), rev)
        d["marginal_gift_share"] = ratio(meta["marginal_gift"], exp, 6)
        d["program_ratio"] = ratio(f.get("exp_program"), exp)
        d["admin_ratio"] = ratio(f.get("exp_management"), exp)
        d["fundraising_ratio"] = ratio(f.get("exp_fundraising"), exp)
        d["cost_to_raise_1"] = ratio(f.get("exp_fundraising"), f.get("contributions"))
        d["top_exec_comp"] = f.get("top_exec_comp")
        d["exec_pay_share"] = ratio(f.get("top_exec_comp"), exp)
        pc = prev.get("top_exec_comp") if prev else None
        d["exec_pay_trend"] = (
            round(f["top_exec_comp"] / pc - 1, 4)
            if f.get("top_exec_comp") is not None and pc else None
        )
        d["deficit_years"] = 0
        for x in fs:
            if x.get("revenue") is not None and x.get("expenses") is not None and x["expenses"] > x["revenue"]:
                d["deficit_years"] += 1
            else:
                break
    else:
        d["latest_fy"] = None
    org["derived"] = d

    # Tier B: (program expense or total expense) / sourced output count, same fiscal year
    imp = org.get("impact") or {}
    if imp.get("tier") == "B":
        out = next(
            (o for o in org.get("outputs", [])
             if o["metric"] == imp.get("output_metric") and o["year"] == imp.get("output_year")),
            None,
        )
        fil = next((x for x in fs if x["fiscal_year"] == imp.get("output_year")), None)
        if out and fil and out.get("value"):
            num = fil.get("exp_program")
            imp["numerator"] = "exp_program" if num is not None else "expenses"
            if num is None:
                num = fil.get("expenses")
            imp["value"] = round(num / out["value"]) if num is not None else None
            imp["year"] = imp.get("output_year")
            imp["source_ids"] = sorted(set(out.get("source_ids", []) + fil.get("source_ids", [])))
        else:
            imp["value"] = None

    d["per_person"] = per_person(org, fs)

    if org["kind"] == "chicago" and org.get("status") == "active" and fs:
        auto_flags(org, fs, today)


def per_person(org, fs):
    """Cost per person served (spec section 5.4).

    Program expense (or total expense when Part IX col B is missing) divided by an output
    marked `people: true`, using a filing from the same fiscal year or one year either side.
    Picks the closest year match, then the most recent count. None when nothing qualifies.
    """
    best = None
    for o in org.get("outputs", []):
        if not o.get("people") or not o.get("value"):
            continue
        for f in fs:
            gap = abs(f["fiscal_year"] - o["year"])
            num = f.get("exp_program")
            numerator = "exp_program"
            if num is None:
                num, numerator = f.get("expenses"), "expenses"
            if gap > 1 or num is None:
                continue
            key = (gap, -o["year"], -f["fiscal_year"])
            if best is None or key < best[0]:
                best = (key, o, f, num, numerator)
    if best is None:
        return None
    _, o, f, num, numerator = best
    value = round(num / o["value"])
    bucket = next(lab for hi, lab in PER_PERSON_BUCKETS if hi is None or value < hi)
    return {
        "value": value, "bucket": bucket, "intensity": o["intensity"], "metric": o["metric"],
        "people": o["value"], "output_year": o["year"], "fiscal_year": f["fiscal_year"],
        "year_gap": f["fiscal_year"] - o["year"], "numerator": numerator, "numerator_value": num,
        "source_ids": sorted(set(o.get("source_ids", []) + f.get("source_ids", []))),
    }


def money(n):
    if n is None:
        return "n/a"
    a = abs(n)
    s = "$%.1fM" % (a / 1e6) if a >= 1e6 else ("$%dk" % round(a / 1e3) if a >= 1e3 else "$%d" % a)
    return ("-" if n < 0 else "") + s


def auto_flags(org, fs, today):
    f = fs[0]
    d = org["derived"]
    fy = f["fiscal_year"]
    want = {}
    if d.get("surplus") is not None and d["surplus"] < 0:
        yrs = d.get("deficit_years", 1)
        want["deficit"] = "Expenses exceeded revenue by %s in FY%d%s." % (
            money(-d["surplus"]), fy,
            " (%d years in a row)" % yrs if yrs >= 2 else "")
    rm = d.get("reserves_months")
    if rm is not None and rm < 3:
        want["low-reserves"] = "Net assets cover about %.1f months of FY%d expenses (under 3)." % (rm, fy)
    if rm is not None and rm > 24:
        want["high-reserves"] = "Net assets cover about %.0f months of FY%d expenses (over 24), so a gift mostly adds to reserves in the short run." % (rm, fy)
    if d.get("exec_pay_share") is not None and d["exec_pay_share"] > 0.25:
        want["exec-comp-share"] = "Top executive pay was %.0f%% of FY%d expenses." % (d["exec_pay_share"] * 100, fy)
    if f.get("schedule_l_filed"):
        want["schedule-l"] = "The FY%d Form 990 includes a Schedule L (transactions with interested persons). This is a disclosure, not a finding of wrongdoing." % fy
    year = int(today[:4])
    if fy < year - 2:
        want["late-filing"] = "Latest available filing is FY%d, more than two fiscal years old." % fy
    if len(fs) > 1:
        p = fs[1]
        need = [f.get("expenses"), f.get("salaries_total"), p.get("expenses"), p.get("salaries_total"),
                f.get("revenue"), p.get("revenue")]
        if None not in need:
            ns, nsp = f["expenses"] - f["salaries_total"], p["expenses"] - p["salaries_total"]
            if nsp > 0 and ns < nsp * 0.6 and f["revenue"] > p["revenue"]:
                want["spending-drop"] = "Non-salary spending fell %.0f%% in FY%d while revenue rose." % ((1 - ns / nsp) * 100, fy)
    gaps = []
    if f.get("exp_program") is None:
        gaps.append("no Part IX functional-expense breakdown on file here")
    if not org.get("outputs"):
        gaps.append("no sourced output count")
    if gaps:
        want["data-gap"] = "Data gap for FY%d: %s." % (fy, "; ".join(gaps))

    flags = org.setdefault("flags", [])
    for t in AUTO_TYPES:
        active = [x for x in flags if x.get("auto") and x["type"] == t and not x.get("cleared")]
        if t in want:
            if active:
                active[0]["summary"] = want[t]
                active[0]["source_ids"] = list(f.get("source_ids", []))
            else:
                base = "flag-%s-%s-%s" % (org["id"], t, today[:7])
                fid, n = base, 2
                while any(x["id"] == fid for x in flags):
                    fid, n = "%s-%d" % (base, n), n + 1
                flags.append({
                    "id": fid, "type": t, "summary": want[t], "first_seen": today,
                    "cleared": None, "auto": True, "source_ids": list(f.get("source_ids", [])),
                })
        else:
            for x in active:
                x["cleared"] = today
    flags.sort(key=lambda x: (x["first_seen"], x["id"]))


def derive(ledger):
    for org in ledger["orgs"]:
        derive_org(org, ledger["meta"])
    return ledger


def cmd_derive(a):
    text = read_html()
    led = derive(ledger_from_html(text))
    tmp = os.path.join(ROOT, ".ledger.derive.tmp.json")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(led, f)
    try:
        cmd_embed(argparse.Namespace(file=tmp))
    finally:
        os.remove(tmp)
    print("derived")


# ---------------------------------------------------------------- check

def check(ledger, against="HEAD", allow_extra=False, today=None):
    errs = []
    E = errs.append
    today = today or dt.date.today().isoformat()
    meta = ledger.get("meta", {})
    for k in ("version", "created", "last_run", "run_count", "marginal_gift"):
        if k not in meta:
            E("meta.%s missing" % k)
    for k in ("created", "last_run"):
        if k in meta and not DATE_RE.match(str(meta[k])):
            E("meta.%s bad date" % k)
    if meta.get("last_run", "") > today:
        # allow one day of slack for time zones
        tomorrow = (dt.date.fromisoformat(today) + dt.timedelta(days=1)).isoformat()
        if meta["last_run"] > tomorrow:
            E("meta.last_run is in the future")

    src_ids = [s["id"] for s in ledger.get("sources", [])]
    if len(src_ids) != len(set(src_ids)):
        E("duplicate source ids")
    src = set(src_ids)
    for s in ledger.get("sources", []):
        for k in ("title", "publisher", "url", "accessed", "locator"):
            if not s.get(k):
                E("source %s: %s missing" % (s.get("id"), k))
        for k in ("published", "accessed"):
            if s.get(k) and not DATE_RE.match(s[k]):
                E("source %s: bad %s date" % (s["id"], k))

    def refs(where, ids, required=True):
        if required and not ids:
            E("%s: no source_ids" % where)
        for i in ids or []:
            if i not in src:
                E("%s: unknown source %s" % (where, i))

    ids = [o.get("id") for o in ledger.get("orgs", [])]
    if len(ids) != len(set(ids)):
        E("duplicate org ids")
    for o in ledger.get("orgs", []):
        w = "org %s" % o.get("id")
        for k in ("id", "name", "kind", "status", "cause_areas", "areas_served", "description",
                  "filings", "outputs", "impact", "evaluators", "evidence", "flags", "derived"):
            if k not in o:
                E("%s: %s missing" % (w, k))
        if o.get("kind") not in KINDS: E("%s: bad kind" % w)
        if o.get("status") not in STATUSES: E("%s: bad status" % w)
        if o.get("status") == "inactive" and not o.get("status_reason"):
            E("%s: inactive without status_reason" % w)
        if not o.get("cause_areas") or not set(o["cause_areas"]) <= CAUSES:
            E("%s: bad cause_areas" % w)
        if o.get("evidence") not in EVIDENCE: E("%s: bad evidence" % w)
        if "irs_subsection" not in o:
            E("%s: irs_subsection missing (use null if no US record)" % w)
        elif o["irs_subsection"] is not None:
            if not IRS_SUBSECTION_RE.match(str(o["irs_subsection"])): E("%s: bad irs_subsection" % w)
            refs("%s irs_subsection" % w, o.get("irs_subsection_source_ids"))
        if o.get("kind") in ("chicago", "national") and not o.get("ein"):
            E("%s: %s org without EIN" % (w, o.get("kind")))
        fys = [f.get("fiscal_year") for f in o.get("filings", [])]
        if len(fys) != len(set(fys)):
            E("%s: duplicate fiscal years" % w)
        for f in o.get("filings", []):
            fw = "%s FY%s" % (w, f.get("fiscal_year"))
            if f.get("form") not in FORMS: E("%s: bad form" % fw)
            nonnull = [k for k in RAW_NUM_FIELDS if f.get(k) is not None]
            for k in RAW_NUM_FIELDS:
                if f.get(k) is not None and not isinstance(f[k], int):
                    E("%s: %s not whole dollars" % (fw, k))
            refs(fw, f.get("source_ids"), required=bool(nonnull))
        for x in o.get("outputs", []):
            ow = "%s output %s" % (w, x.get("metric"))
            if x.get("kind") not in OUTPUT_KINDS: E("%s: bad kind" % ow)
            if x.get("basis") not in BASES: E("%s: bad basis" % ow)
            if x.get("people"):
                if x.get("kind") != "output": E("%s: people count must be kind output" % ow)
                if x.get("intensity") not in INTENSITIES: E("%s: people count needs intensity %s" % (ow, "/".join(INTENSITIES)))
                if not x.get("intensity_note"): E("%s: people count needs intensity_note" % ow)
                if not isinstance(x.get("value"), int) or x["value"] <= 0: E("%s: people count must be a positive whole number" % ow)
            elif "intensity" in x:
                E("%s: intensity set but people is not true" % ow)
            refs(ow, x.get("source_ids"))
        imp = o.get("impact", {})
        if imp.get("tier") not in TIERS:
            E("%s: bad impact tier" % w)
        if imp.get("tier") in ("A", "B"):
            refs("%s impact" % w, imp.get("source_ids"))
        if imp.get("tier") == "B":
            lab = (imp.get("measure", "") + " " + imp.get("unit", "")).lower()
            if "impact" in lab or "outcome" in lab:
                E("%s: Tier B labeled as impact/outcome" % w)
        ev = o.get("evaluators", {})
        if any(ev.get(k) is not None for k in ("charity_navigator_score", "candid_seal", "hli", "givewell", "gwwc")):
            refs("%s evaluators" % w, ev.get("source_ids"))
        fids = [x.get("id") for x in o.get("flags", [])]
        if len(fids) != len(set(fids)):
            E("%s: duplicate flag ids" % w)
        for x in o.get("flags", []):
            fw = "%s flag %s" % (w, x.get("id"))
            if x.get("type") not in FLAG_TYPES: E("%s: bad type" % fw)
            if not DATE_RE.match(str(x.get("first_seen"))): E("%s: bad first_seen" % fw)
            if x.get("cleared") and not DATE_RE.match(x["cleared"]): E("%s: bad cleared" % fw)
            if x.get("type") == "controversy" and x.get("auto"): E("%s: controversy flags are manual" % fw)
            refs(fw, x.get("source_ids"))
        for c in o.get("context", []):
            refs("%s context" % w, c.get("source_ids"))
    for c in ledger.get("changelog", []):
        if not DATE_RE.match(str(c.get("date"))): E("changelog bad date")

    # derived values match a fresh derive
    fresh = derive(copy.deepcopy(ledger))
    if fresh["orgs"] != ledger["orgs"]:
        bad = [a["id"] for a, b in zip(ledger["orgs"], fresh["orgs"]) if a != b]
        E("derived values/flags differ from a fresh derive for: %s (run `derive`)" % ", ".join(bad))

    # history vs the last commit
    prev = None
    try:
        out = subprocess.run(["git", "show", "%s:charities.html" % against], cwd=ROOT,
                             capture_output=True, text=True)
        if out.returncode == 0:
            prev = ledger_from_html(out.stdout)
    except FileNotFoundError:
        pass
    if prev is None:
        if meta.get("run_count", 0) < 1:
            E("run_count must be >= 1")
    else:
        pm = prev["meta"]
        cur_orgs = {o["id"]: o for o in ledger["orgs"]}
        for po in prev["orgs"]:
            co = cur_orgs.get(po["id"])
            if not co:
                E("org %s deleted (mark it inactive instead)" % po["id"]); continue
            cfy = {f["fiscal_year"] for f in co["filings"]}
            for f in po["filings"]:
                if f["fiscal_year"] not in cfy:
                    E("org %s: FY%s filing deleted" % (po["id"], f["fiscal_year"]))
            cfl = {x["id"] for x in co["flags"]}
            for x in po["flags"]:
                if x["id"] not in cfl:
                    E("org %s: flag %s deleted" % (po["id"], x["id"]))
        cch = {(c["date"], c["summary"]) for c in ledger["changelog"]}
        for c in prev["changelog"]:
            if (c["date"], c["summary"]) not in cch:
                E("changelog entry %s deleted" % c["date"])
        if meta.get("run_count", 0) <= pm.get("run_count", 0):
            E("run_count did not go up (was %s)" % pm.get("run_count"))
        if meta.get("last_run", "")[:7] == pm.get("last_run", "")[:7] and not allow_extra:
            E("once-a-month rule: previous run %s is in the same month (next allowed: 1st of next month); "
              "use --allow-extra-run only if the user explicitly asked" % pm["last_run"])
        if meta.get("last_run", "") < pm.get("last_run", ""):
            E("last_run went backwards")
    if not ledger.get("changelog") or ledger["changelog"][0].get("date") != meta.get("last_run"):
        E("newest changelog entry (first) must be dated meta.last_run")
    return errs


def cmd_check(a):
    try:
        led = ledger_from_html(read_html())
    except (OSError, ValueError) as e:
        print("FAIL: cannot parse ledger: %s" % e); sys.exit(1)
    errs = check(led, a.against, a.allow_extra_run)
    if errs:
        for e in errs:
            print("FAIL:", e)
        sys.exit(1)
    print("OK")


# ---------------------------------------------------------------- run start / status

def next_allowed(last_run):
    y, m = int(last_run[:4]), int(last_run[5:7])
    y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return "%04d-%02d-01" % (y, m)


def cmd_status(a):
    if not os.path.exists(HTML):
        print("no charities.html yet: first run allowed (build from the seed ledger in spec section 7)"); return
    meta = ledger_from_html(read_html())["meta"]
    today = a.date or dt.date.today().isoformat()
    ok = meta["last_run"][:7] != today[:7]
    print("last_run %s, run_count %s; today %s: %s" % (
        meta["last_run"], meta["run_count"], today,
        "run allowed" if ok else "NOT allowed (next allowed %s)" % next_allowed(meta["last_run"])))
    sys.exit(0 if ok else 3)


def cmd_start_run(a):
    """Enforce the once-a-month rule, bump meta, write a scratch ledger to edit."""
    led = ledger_from_html(read_html())
    today = a.date or dt.date.today().isoformat()
    m = led["meta"]
    if m["last_run"][:7] == today[:7] and not a.allow_extra_run:
        print("STOP: already ran this month (%s). Next allowed run: %s" % (m["last_run"], next_allowed(m["last_run"])))
        sys.exit(3)
    m["last_run"] = today
    m["run_count"] = m.get("run_count", 0) + 1
    with open(a.o, "w", encoding="utf-8") as f:
        json.dump(led, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print("run #%d started for %s; edit %s, then: import / derive / embed / check" % (m["run_count"], today, a.o))


# ---------------------------------------------------------------- import research

def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return re.sub(r"^the-", "", s)


def _src(led, sid, **kw):
    for s in led["sources"]:
        if s["id"] == sid:
            return sid
    s = {"id": sid, "title": kw["title"], "publisher": kw["publisher"], "url": kw["url"],
         "published": kw.get("published"), "accessed": kw["accessed"], "locator": kw["locator"]}
    if kw.get("pdf"):
        s["pdf"] = kw["pdf"]
    led["sources"].append(s)
    return sid


def _filing_locator(fl, how):
    tp = str(fl.get("tax_prd") or "")
    tpe = "%s-%s" % (tp[:4], tp[4:6]) if len(tp) == 6 else "?"
    extra = []
    if fl.get("officer_comp_total") is not None and fl.get("other_salaries") is not None:
        extra.append("Part IX lines 5+7 (salaries)")
    if fl.get("government_grants") is not None:
        extra.append("Part VIII line 1e (government grants)")
    if fl.get("exp_program") is not None:
        extra.append("Part IX line 25 cols A-D (functional expenses)")
    return ("Form %s FY%d (tax period ending %s), %s: Part I lines 12/18/22 (revenue, expenses, net assets), "
            "Part X lines 16/26 (assets, liabilities), Part VIII lines 1h/2g (contributions, program service revenue)%s"
            % (fl["form"], fl["fiscal_year"], tpe, how, "".join("; " + e for e in extra)))


def import_research(led, items, accessed):
    """Merge research objects (tools/research-brief.md schema) into the ledger.

    Adds new orgs, new fiscal years and new dated outputs. Never overwrites an existing
    filing or output; reports conflicts instead. Controversy items are added as context
    lines; promoting one to a `controversy` flag is a manual, sourced decision.
    """
    report = []
    by_ein = {o.get("ein"): o for o in led["orgs"] if o.get("ein")}
    for g in items:
        if not g.get("include", True):
            report.append("skipped %s: %s" % (g.get("name"), g.get("include_reason")))
            continue
        org = by_ein.get(g.get("ein"))
        new = org is None
        if new:
            oid = slug(g["name"])
            if any(o["id"] == oid for o in led["orgs"]):
                oid += "-" + (g.get("ein") or "x").replace("-", "")[-4:]
            org = {
                "id": oid, "name": g["name"], "legal_name": g.get("legal_name"), "ein": g.get("ein"),
                "kind": "chicago", "status": "active", "status_reason": None,
                "irs_subsection": None, "irs_subsection_source_ids": [],
                "cause_areas": g["cause_areas"], "areas_served": g.get("areas_served") or [],
                "website": g.get("website"), "donate_url": g.get("donate_url"),
                "accepts_stock": g.get("accepts_stock"), "description": g["description"],
                "filings": [], "outputs": [],
                "impact": {"tier": "C", "measure": "insufficient data", "value": None, "unit": None,
                           "year": None, "evaluator": None,
                           "note": "No dated, org-wide output count yet.", "source_ids": []},
                "evaluators": {"charity_navigator_score": None, "candid_seal": None, "hli": None,
                               "givewell": None, "gwwc": None, "source_ids": []},
                "evidence": "none", "flags": [], "context": [], "derived": {},
            }
            sub = g.get("irs_subsection")
            if sub:
                ein_d = (g.get("ein") or "").replace("-", "")
                org["irs_subsection"] = sub
                org["irs_subsection_source_ids"] = [_src(
                    led, "src-%s-exempt" % oid, title="%s: IRS exempt-organization record" % (g.get("legal_name") or g["name"]),
                    publisher="ProPublica Nonprofit Explorer (IRS Business Master File)",
                    url="https://projects.propublica.org/nonprofits/api/v2/organizations/%s.json" % ein_d,
                    locator="organization.subsection_code", accessed=accessed)]
            led["orgs"].append(org)
            by_ein[org["ein"]] = org
            report.append("added org %s (%s)" % (org["id"], org["ein"]))
        oid = org["id"]
        ein_d = (org.get("ein") or "").replace("-", "")
        page = "https://projects.propublica.org/nonprofits/organizations/%s" % ein_d
        have = {f["fiscal_year"]: f for f in org["filings"]}
        for fl in g.get("filings") or []:
            fy = fl["fiscal_year"]
            if fy in have:
                old = have[fy]
                diffs = [k for k in ("revenue", "expenses", "net_assets") if fl.get(k) is not None and old.get(k) is not None and fl[k] != old[k]]
                if diffs:
                    report.append("CONFLICT %s FY%d: %s differ from ledger (kept ledger; check for an amended return)" % (oid, fy, ", ".join(diffs)))
                continue
            is_api = "/api/" in (fl.get("source_url") or "")
            sids = [_src(led, "src-%s-fy%d" % (oid, fy),
                         title="%s: Form %s FY%d" % (g.get("legal_name") or g["name"], fl["form"], fy),
                         publisher="ProPublica Nonprofit Explorer (IRS e-file data)",
                         url=fl.get("detail_source_url") or fl.get("source_url") or page,
                         locator=_filing_locator(fl, "IRS e-file extract via ProPublica API" if is_api else "e-filed return on ProPublica"),
                         accessed=accessed, pdf=fl.get("pdf_url"))]
            if fl.get("top_exec_comp") is not None or fl.get("schedule_l_filed") is not None:
                sids.append(_src(led, "src-%s-fy%d-people" % (oid, fy),
                                 title="%s: Form 990 FY%d officers, key employees and schedules" % (g.get("legal_name") or g["name"], fy),
                                 publisher="ProPublica Nonprofit Explorer (IRS e-file data)", url=page,
                                 locator="Form 990 FY%d Part VII Section A (reportable + related + other compensation, highest-paid person shown); schedule list of the e-filed return" % fy,
                                 accessed=accessed))
            sal = (fl["officer_comp_total"] + fl["other_salaries"]
                   if fl.get("officer_comp_total") is not None and fl.get("other_salaries") is not None else None)
            org["filings"].append({
                "fiscal_year": fy, "tax_period": fl.get("tax_prd"), "form": fl["form"],
                "revenue": fl.get("revenue"), "expenses": fl.get("expenses"), "net_assets": fl.get("net_assets"),
                "total_assets": fl.get("total_assets"), "total_liabilities": fl.get("total_liabilities"),
                "contributions": fl.get("contributions"), "government_grants": fl.get("government_grants"),
                "program_service_revenue": fl.get("program_service_revenue"),
                "exp_program": fl.get("exp_program"), "exp_management": fl.get("exp_management"),
                "exp_fundraising": fl.get("exp_fundraising"),
                "top_exec_name": fl.get("top_exec_name"), "top_exec_title": fl.get("top_exec_title"),
                "top_exec_comp": fl.get("top_exec_comp"), "salaries_total": sal,
                "schedule_l_filed": fl.get("schedule_l_filed"), "source_ids": sids,
            })
            report.append("%s: added FY%d filing" % (oid, fy))
        org["filings"].sort(key=lambda f: -f["fiscal_year"])
        have_out = {(x["year"], x["metric"]) for x in org["outputs"]}
        for x in g.get("outputs") or []:
            if x.get("year") is None or (x["year"], x["metric"]) in have_out:
                continue
            n = len(org["outputs"])
            sid = _src(led, "src-%s-out-%d-%d" % (oid, x["year"], n), title=x.get("source_title") or "Report",
                       publisher=g["name"] + " (self-published)", url=x["source_url"],
                       locator=x.get("locator") or "report", accessed=accessed)
            rec = {"year": x["year"], "metric": x["metric"], "value": x["value"],
                   "kind": x.get("kind") if x.get("kind") in OUTPUT_KINDS else "output",
                   "basis": x.get("basis") if x.get("basis") in BASES else "self-reported",
                   "source_ids": [sid]}
            if x.get("people") and x.get("intensity") in INTENSITIES and x.get("intensity_note"):
                rec.update(people=True, intensity=x["intensity"], intensity_note=x["intensity_note"])
            elif x.get("people"):
                report.append("%s: output %s %s marked people but missing intensity/intensity_note; "
                              "stored as a plain output" % (oid, x["year"], x["metric"]))
            org["outputs"].append(rec)
            if org["evidence"] == "none":
                org["evidence"] = "self-reported"
            report.append("%s: added output %s %s = %s (review impact tier)" % (oid, x["year"], x["metric"], x["value"]))
        org.setdefault("context", [])
        known = {s["url"] for c in org["context"] for s in led["sources"] if s["id"] in c["source_ids"]}
        for i, c in enumerate(g.get("controversy") or []):
            if c["url"] in known:
                continue
            sid = _src(led, "src-%s-news-%s-%d" % (oid, re.sub(r"\D", "", c.get("date") or "")[:8], i),
                       title=c["title"], publisher=c["publisher"], url=c["url"], locator="news report",
                       published=c.get("date"), accessed=accessed)
            org["context"].append({"summary": c["summary"], "date": c.get("date"), "source_ids": [sid]})
            report.append("%s: added news context from %s (decide whether it warrants a controversy flag)" % (oid, c["publisher"]))
        ev = g.get("evaluators") or {}
        cn = ev.get("charity_navigator_score")
        if isinstance(cn, int):
            cn = "%d/4 stars" % cn
        if cn and ev.get("source_url") and cn != org["evaluators"].get("charity_navigator_score"):
            sid = _src(led, "src-%s-cn-%s" % (oid, accessed[:7]), title="Charity Navigator profile: %s" % org["name"],
                       publisher="Charity Navigator", url=ev["source_url"],
                       locator="Star rating shown on profile", accessed=accessed)
            org["evaluators"]["charity_navigator_score"] = cn
            org["evaluators"]["source_ids"] = sorted(set(org["evaluators"].get("source_ids", []) + [sid]))
            report.append("%s: Charity Navigator now %s" % (oid, cn))
    return report


def cmd_import(a):
    with open(a.ledger, encoding="utf-8") as f:
        led = json.load(f)
    accessed = a.accessed or led["meta"]["last_run"]
    for path in a.files:
        with open(path, encoding="utf-8") as f:
            items = json.load(f)
        for line in import_research(led, items, accessed):
            print(line)
    with open(a.ledger, "w", encoding="utf-8") as f:
        json.dump(led, f, indent=1, ensure_ascii=False)
        f.write("\n")


# ---------------------------------------------------------------- stats

def cmd_stats(a):
    led = ledger_from_html(read_html())
    from collections import Counter
    c, t, fl, k, pi = Counter(), Counter(), Counter(), Counter(), Counter()
    for o in led["orgs"]:
        k[o["kind"] + "/" + o["status"]] += 1
        for x in o["cause_areas"]:
            c[x] += 1
        t[o["impact"]["tier"]] += 1
        pp = (o.get("derived") or {}).get("per_person")
        pi[pp["intensity"] if pp else "none"] += 1
        for x in o["flags"]:
            if not x.get("cleared"):
                fl[x["type"]] += 1
    for name, cnt in (("kind/status", k), ("cause area", c), ("impact tier", t),
                      ("cost per person (by intensity)", pi), ("active flags", fl)):
        print(name + ":")
        for key, v in sorted(cnt.items()):
            print("  %-22s %d" % (key, v))
    print("sources: %d  changelog: %d  last_run: %s  run_count: %s" % (
        len(led["sources"]), len(led["changelog"]), led["meta"]["last_run"], led["meta"]["run_count"]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    e = sp.add_parser("extract"); e.add_argument("-o"); e.set_defaults(fn=cmd_extract)
    m = sp.add_parser("embed"); m.add_argument("file"); m.set_defaults(fn=cmd_embed)
    sp.add_parser("derive").set_defaults(fn=cmd_derive)
    c = sp.add_parser("check"); c.add_argument("--against", default="HEAD")
    c.add_argument("--allow-extra-run", action="store_true"); c.set_defaults(fn=cmd_check)
    sp.add_parser("stats").set_defaults(fn=cmd_stats)
    s = sp.add_parser("status"); s.add_argument("--date"); s.set_defaults(fn=cmd_status)
    r = sp.add_parser("start-run"); r.add_argument("-o", default="ledger.json"); r.add_argument("--date")
    r.add_argument("--allow-extra-run", action="store_true"); r.set_defaults(fn=cmd_start_run)
    i = sp.add_parser("import"); i.add_argument("files", nargs="+"); i.add_argument("--ledger", default="ledger.json")
    i.add_argument("--accessed"); i.set_defaults(fn=cmd_import)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
