#!/usr/bin/env python3
"""Collect engineering job postings for the daily job board.

Sources:
  * Company job boards on Greenhouse, Ashby and Lever (free public APIs)
  * Company Workday career sites
  * SimplifyJobs' public internship and new-grad lists on GitHub

Writes docs/jobs.json (read by the website) and keeps data/seen.json so the
site can show when each posting first appeared. Only the Python standard
library is used, so nothing needs to be installed.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPANIES = ROOT / "data" / "companies.json"
SEEN = ROOT / "data" / "seen.json"
ATS_CACHE = ROOT / "data" / "ats_cache.json"
OUT = ROOT / "docs" / "jobs.json"

NOW = datetime.now(timezone.utc)
TODAY = NOW.date().isoformat()
UA = "Mozilla/5.0 (compatible; personal-job-board/1.0)"
MAX_AGE_DAYS = 30  # only keep postings from the last month

# ---------------------------------------------------------------- filtering
# Core aerospace / mechanical words: a title with one of these always counts.
STRONG = [
    r"aero", r"aeronaut", r"astronaut", r"mechanical", r"structur", r"stress engineer",
    r"\bloads\b", r"propulsion", r"rocket", r"turbine", r"combustion", r"thermal", r"fluid",
    r"\bcfd\b", r"flight (test|sciences|physics|dynamics|mechanics|controls?|operations)",
    r"\bgn&?c\b", r"guidance", r"spacecraft", r"satellite",
    r"launch (vehicle|engineer|site|operations|systems)", r"payload", r"airframe",
    r"aircraft", r"hypersonic", r"wind tunnel", r"composite", r"mechanism", r"avionics",
    r"manufacturing engineer", r"mechanical design", r"engine design",
    r"vehicle (design|dynamics|engineer)", r"orbital", r"space systems", r"wind energy",
    r"hvac", r"heat transfer", r"hydrodynamic", r"naval architect", r"turbomachinery",
    r"motorsport", r"aerodynamicist", r"conceptual design", r"experimental", r"instrumentation engineer",
    r"wind turbine", r"compressor", r"flow (physics|diagnostics)", r"materials (engineer|science)", r"additive", r"tooling engineer",
]
# Generic engineering words: count only at an aerospace/defense company or a lab.
WEAK = [
    r"systems engineer", r"test engineer", r"integration", r"quality engineer", r"reliability",
    r"hardware engineer", r"engineering intern", r"engineer(ing)? co-?op", r"engineer\b",
    r"engineering", r"design engineer", r"research", r"r&d", r"laborator", r"\blab\b", r"robotic", r"mission",
    r"dynamics", r"controls?", r"nuclear", r"energy", r"product design",
]
# Research postings outside engineering.
OFF_FIELD = [
    r"econom", r"statistic", r"speech", r"language", r"\bnlp\b", r"\bllm", r"generative",
    r"vision", r"quantitative", r"operations research", r"user research", r"ux research",
    r"market", r"policy", r"social", r"psycholog", r"biolog", r"genom", r"health", r"neuro",
    r"memory", r"semiconductor", r"dram", r"physical design", r"asic", r"fpga", r"\bpcb\b",
    r"firmware", r"embedded", r"silicon", r"chip", r"photonic", r"electrical", r"electronic",
    r"\brf\b", r"antenna", r"radar", r"signal", r"network", r"telecom", r"intelligence",
    r"ontology", r"dashboard", r"planning", r"autonomy", r"perception", r"simulation engineer",
    r"\bdata\b", r"analytics", r"quant", r"trading", r"\bsre\b", r"site reliability",
    r"analog", r"digital", r"\bic\b", r"mmic", r"\brtl\b", r"\bcpu\b", r"\bgpu\b", r"wireless",
    r"camera", r"learning", r"\bvr\b", r"\bar\b", r"infrastructure", r"\bvla\b", r"research analyst",
    r"\bai\b", r"launchpad", r"rev ops", r"algorithm", r"optical", r"optics", r"cpu architecture",
]
AERO_COMPANY = [
    r"aero", r"space", r"defen[cs]e", r"aviation", r"rocket", r"flight", r"lockheed", r"boeing",
    r"northrop", r"raytheon", r"\brtx\b", r"l3harris", r"general dynamics", r"general atomics",
    r"bae systems", r"textron", r"leidos", r"anduril", r"shield ai", r"orbital", r"satellite",
    r"\bnasa\b", r"jpl", r"laborator", r"\blab\b", r"research institute", r"national",
    r"university", r"astra", r"jet", r"air\b", r"airbus", r"collins", r"pratt", r"honeywell",
    r"sikorsky", r"bell\b", r"gulfstream", r"embraer", r"safran", r"rolls-royce", r"moog",
    r"\bge\b", r"navy", r"naval", r"army", r"air force", r"mitre", r"draper", r"applied physics",
    r"amentum", r"kbr\b", r"saic", r"booz", r"kratos", r"aerovironment", r"sierra (space|nevada)",
    r"firefly",
    r"relativity", r"astranis", r"varda", r"vast\b", r"axiom", r"intuitive machines", r"redwire",
    r"york", r"joby", r"archer", r"wisk", r"beta tech", r"zipline", r"skydio", r"hermeus",
    r"boom", r"spacex", r"blue origin", r"ula\b", r"united launch", r"stoke", r"ursa major",
    r"impulse", r"true anomaly", r"k2", r"apex", r"muon", r"planet", r"hadrian", r"castelion",
    r"saronic", r"epirus", r"mach industries", r"voyager", r"helion", r"fusion",
]
# Titles matching any of these are dropped.
EXCLUDE = [
    r"software", r"\bsales", r"account (executive|manager)", r"marketing", r"recruit",
    r"talent", r"\bhr\b", r"human resources", r"legal", r"counsel", r"attorney", r"paralegal",
    r"finance", r"financial", r"accountant", r"accounting", r"payroll", r"tax\b", r"buyer",
    r"procurement", r"supply chain", r"subcontract", r"contracts", r"\bit\b", r"help ?desk",
    r"cyber", r"security officer", r"data scien", r"machine learning", r"\bml\b", r"\bai\b",
    r"web", r"front ?end", r"back ?end", r"full ?stack", r"devops", r"cloud", r"database",
    r"technician", r"machinist", r"assembler", r"welder", r"electrician", r"mechanic\b",
    r"inspector", r"driver", r"warehouse", r"custodian", r"janitor", r"cook", r"chef",
    r"nurse", r"physician", r"medical", r"pharma", r"clinical", r"teacher", r"professor",
    r"faculty", r"postdoc", r"post-doc", r"executive assistant", r"administrative",
    r"receptionist", r"coordinator", r"product manager", r"program manager", r"project manager",
    r"business", r"(data|financial|business|cost|intelligence|policy) analyst", r"writer", r"editor", r"graphic design", r"\bux\b", r"\bui\b",
    r"photograph", r"video", r"product management", r"portfolio", r"neural", r"security guard", r"firefighter", r"pilot\b", r"flight attendant",
]
# Postings at these levels are too senior for a new graduate.
SENIOR = [
    r"\bsenior\b", r"\bsr\.?\b", r"\bstaff\b", r"\bprincipal\b", r"\blead\b", r"\bmanager\b",
    r"\bdirector\b", r"\bhead of\b", r"\bchief\b", r"\bvp\b", r"vice president", r"\bfellow\b",
    r"\bii\b", r"\biii\b", r"\biv\b", r"\b[2-5]\b", r"level [2-5]", r"\bexpert\b",
    r"\bsupervisor\b", r"\bmanager\b", r"\bspecialist\b",
]
NON_US = [
    r"\buk\b", r"united kingdom", r"england", r"london", r"bristol", r"canada", r"\bbc\b",
    r"\bon\b,", r"ontario", r"quebec", r"\bqc\b", r"toronto", r"montreal", r"vancouver",
    r"germany", r"france", r"paris", r"toulouse", r"munich", r"india", r"bangalore",
    r"bengaluru", r"hyderabad", r"pune", r"chennai", r"china", r"japan", r"tokyo", r"korea",
    r"singapore", r"australia", r"new zealand", r"auckland", r"mexico", r"brazil", r"poland",
    r"spain", r"italy", r"netherlands", r"ireland", r"israel", r"philippines", r"romania",
    r"czech", r"sweden", r"norway", r"denmark", r"switzerland", r"belgium", r"austria",
    r"emirates", r"dubai", r"saudi", r"taiwan", r"vietnam", r"malaysia", r"luxembourg",
]
NEAR_HOME = [
    r"\bva\b", r"virginia", r"\bdc\b", r"washington,? d\.?c", r"\bmd\b", r"maryland",
    r"arlington", r"reston", r"chantilly", r"herndon", r"fairfax", r"dulles", r"mclean",
    r"springfield", r"alexandria", r"blacksburg", r"hampton", r"norfolk", r"dahlgren",
    r"columbia, md", r"laurel", r"greenbelt", r"bethesda", r"rockville", r"gaithersburg",
    r"remote",
]


def _rx(words):
    return re.compile("|".join(words), re.I)


STR, WK, OFF, EXC, SEN, FOREIGN, NEAR, AERO = map(
    _rx, (STRONG, WEAK, OFF_FIELD, EXCLUDE, SENIOR, NON_US, NEAR_HOME, AERO_COMPANY))
INTERN = re.compile(r"intern|co-?op\b|summer 20|student|apprentice", re.I)
RESEARCH = re.compile(r"research|scientist|laborator|\blab\b|r&d|fellowship", re.I)
ENTRY = re.compile(r"new grad|entry|early career|associate|graduate|\bi\b|\b1\b|junior|\bjr\b", re.I)

DISCIPLINES = [
    ("Aerospace", r"aero|astronaut|aircraft|airframe|flight|spacecraft|satellite|launch|rocket|propulsion|hypersonic|space|avionics|gn&?c|guidance"),
    ("Mechanical", r"mechanical|mechanism|structur|stress|thermal|fluid|cfd|design engineer|manufactur|composite|materials?|turbine|engine\b|tooling|hardware"),
    ("Research", r"research|scientist|laborator|\blab\b|r&d"),
    ("Systems & test", r"systems engineer|integration|test|reliability|quality"),
    ("Energy & robotics", r"energy|nuclear|wind|hydro|robotic|vehicle"),
]
DISC_RX = [(name, re.compile(rx, re.I)) for name, rx in DISCIPLINES]

# Job types that fit Charles best, with how much each adds to the "best match" score.
FOCUS_AREAS = [
    ("Wind tunnel & experimental aero", 6, r"wind tunnel|experimental|aerodynamic|aerodynamicist|aero test|flow (physics|diagnostics)|\bpiv\b|instrumentation|aero\b|aerosciences?|aerothermo"),
    ("Propulsion", 5, r"propulsion|\\bengines?\\b|combustion|turbine|rocket|thruster|turbomachinery|compressor|motor\b"),
    ("Test engineering", 4, r"test|validation|qualification|verification"),
    ("Research & lab", 4, r"research|scientist|laborator|\blab\b|r&d"),
    ("Hydrodynamics & naval", 3, r"hydrodynamic|hydro\b|naval architect|marine|\\bships?\\b|shipbuild|undersea|submarine|maritime"),
    ("Conceptual design & systems", 3, r"conceptual|configuration|aircraft design|vehicle design|air vehicle|systems engineer|mission"),
    ("Wind energy & turbomachinery", 3, r"wind (turbine|energy|farm)|turbomachinery|blade|gas turbine"),
    ("Manufacturing & composites", 2, r"manufactur|composite|production|process engineer|tooling|additive|fabricat"),
    ("Motorsport & automotive aero", 3, r"motorsport|racing|race\b|vehicle dynamics|automotive|chassis"),
    ("CFD & analysis", 2, r"\bcfd\b|computational|fluid|thermal|aerothermal|loads|stress|structur"),
]
FOCUS_RX = [(n, w, re.compile(rx, re.I)) for n, w, rx in FOCUS_AREAS]


def fit(title, tags):
    """Return (matching job types, score). A higher score is a better match."""
    hits = [(n, w) for n, w, rx in FOCUS_RX if rx.search(title)]
    score = sum(w for _, w in hits)
    score += 4 if tags["type"] == "Internship" else 2 if tags["type"] == "Research" else 0
    score += 1 if tags["entry"] else 0
    score += 1 if tags["near"] else 0
    score += 2 if tags["aero_company"] else 0
    if re.search(r"aero|aeronaut|aircraft|flight|space", title, re.I):
        score += 2
    return [n for n, _ in hits], score


def classify(title, location, company="", known_company=False):
    """Return a dict of tags for a posting, or None if it is not relevant.

    known_company is True for companies on our own list (all relevant employers)."""
    t = title or ""
    if EXC.search(t) or OFF.search(t):
        return None
    aero_co = known_company or bool(AERO.search(company or ""))
    if not (STR.search(t) or (aero_co and WK.search(t))):
        return None
    is_intern = bool(INTERN.search(t))
    if not is_intern and SEN.search(t):
        return None
    loc = location or ""
    if loc and FOREIGN.search(loc) and not re.search(r"\b(us|usa|united states)\b", loc, re.I):
        return None
    kind = "Internship" if is_intern else ("Research" if RESEARCH.search(t) else "Full-time")
    discs = [name for name, rx in DISC_RX if rx.search(t)] or ["Other engineering"]
    return {
        "type": kind,
        "entry": bool(ENTRY.search(t)) and not is_intern,
        "disciplines": discs,
        "near": bool(NEAR.search(loc)),
        "aero_company": aero_co,
    }


# ---------------------------------------------------------------- http
def get_json(url, data=None, timeout=25):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=body, headers=headers)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 3:
                raise
            wait = int(e.headers.get("Retry-After") or 0) or 5 * (attempt + 1)
            time.sleep(min(wait, 30))


def iso(value):
    """Normalise dates from the various APIs to YYYY-MM-DD (or None)."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)):
            if value > 1e11:  # milliseconds
                value /= 1000
            return datetime.fromtimestamp(value, timezone.utc).date().isoformat()
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except (ValueError, OSError):
        return None


# ---------------------------------------------------------------- sources
def greenhouse(slug):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    for j in d.get("jobs", []):
        yield {
            "title": j.get("title", ""),
            "url": j.get("absolute_url"),
            "location": (j.get("location") or {}).get("name", ""),
            "posted": iso(j.get("first_published") or j.get("updated_at")),
        }


def ashby(slug):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        loc = j.get("location") or ""
        if j.get("isRemote") and "remote" not in loc.lower():
            loc = (loc + " (Remote)").strip()
        yield {
            "title": j.get("title", ""),
            "url": j.get("jobUrl") or j.get("applyUrl"),
            "location": loc,
            "posted": iso(j.get("publishedAt")),
        }


def lever(slug):
    d = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    if not isinstance(d, list):
        raise ValueError("not a Lever board")
    for j in d:
        cats = j.get("categories") or {}
        yield {
            "title": j.get("text", ""),
            "url": j.get("hostedUrl"),
            "location": cats.get("location") or ", ".join(cats.get("allLocations") or []),
            "posted": iso(j.get("createdAt")),
        }


BOARDS = {"greenhouse": greenhouse, "ashby": ashby, "lever": lever}

WORKDAY_SEARCHES = ["intern", "co-op", "aerospace engineer", "mechanical engineer",
                    "test engineer", "propulsion", "aerodynamics", "entry level engineer"]


def _workday_date(text):
    """Workday says 'Posted Today', 'Posted Yesterday', 'Posted 3 Days Ago', 'Posted 30+ Days Ago'."""
    text = (text or "").lower()
    if "today" in text:
        return TODAY
    if "yesterday" in text:
        return (NOW - timedelta(days=1)).date().isoformat()
    m = re.search(r"(\d+)\+?\s*day", text)
    if m:
        return (NOW - timedelta(days=int(m.group(1)))).date().isoformat()
    return None


def workday(spec):
    host, site = spec.split("/", 1)
    tenant = host.split(".")[0]
    api = f"https://{host}/wday/cxs/{tenant}/{site}/jobs"
    seen = set()
    for q in WORKDAY_SEARCHES:
        for offset in range(0, 120, 20):
            d = get_json(api, {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": q})
            posts = d.get("jobPostings") or []
            for j in posts:
                path = j.get("externalPath")
                if not path or path in seen:
                    continue
                seen.add(path)
                yield {
                    "title": j.get("title", ""),
                    "url": f"https://{host}/en-US/{site}{path}",
                    "location": j.get("locationsText", ""),
                    "posted": _workday_date(j.get("postedOn")),
                }
            if len(posts) < 20:
                break
            time.sleep(1)


SIMPLIFY = [
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
]


def simplify():
    cutoff = (NOW - timedelta(days=MAX_AGE_DAYS)).timestamp()
    seen = set()
    for url in SIMPLIFY:
        for j in get_json(url, timeout=90):
            if not j.get("active") or not j.get("is_visible", True):
                continue
            if (j.get("date_posted") or 0) < cutoff or j.get("url") in seen:
                continue
            seen.add(j.get("url"))
            yield j.get("company_name", ""), {
                "title": j.get("title", ""),
                "url": j.get("url"),
                "location": "; ".join(j.get("locations") or []),
                "posted": iso(j.get("date_posted")),
            }


# ---------------------------------------------------------------- main
def load(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def fetch_company(c, cache):
    """Return (company name, list of raw postings, status string, cache entry)."""
    name = c["name"]
    if c.get("workday"):
        try:
            return name, list(workday(c["workday"])), "ok: workday", None
        except Exception as e:  # noqa: BLE001 - report and keep going
            return name, [], f"failed: workday ({e.__class__.__name__}: {e})", None
    attempts = []
    if name in cache:
        attempts.append(tuple(cache[name]))
    attempts += [(b, s) for s in c.get("try", []) for b in BOARDS if (b, s) not in attempts]
    errors = []
    for board, slug in attempts:
        try:
            jobs = list(BOARDS[board](slug))
            return name, jobs, f"ok: {board}/{slug}", [board, slug]
        except Exception as e:  # noqa: BLE001
            errors.append(f"{board}/{slug}: {getattr(e, 'code', e.__class__.__name__)}")
    return name, [], "failed: " + "; ".join(errors), None


def main():
    cfg = load(COMPANIES, {})
    companies = cfg.get("companies", [])
    seen = load(SEEN, {})
    cache = load(ATS_CACHE, {})
    status = {}
    raw = []  # (company, posting, source)

    def record(name, jobs, st, entry):
        status[name] = st
        if entry:
            cache[name] = entry
        raw.extend((name, j, "company site") for j in jobs)
        print(f"{name:45s} {len(jobs):5d} postings  {st}", file=sys.stderr)

    boards = [c for c in companies if c.get("try") and not c.get("workday")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for result in pool.map(lambda c: fetch_company(c, cache), boards):
            record(*result)
    # Workday sites rate-limit hard, so visit them one at a time
    for c in companies:
        if c.get("workday"):
            record(*fetch_company(c, cache))
            time.sleep(3)

    try:
        n = 0
        for company, j in simplify():
            raw.append((company, j, "Simplify list"))
            n += 1
        status["SimplifyJobs lists"] = f"ok: {n} active postings"
    except Exception as e:  # noqa: BLE001
        status["SimplifyJobs lists"] = f"failed: {e}"
    print(f"{'SimplifyJobs lists':45s} {status['SimplifyJobs lists']}", file=sys.stderr)

    known = {c["name"].lower() for c in companies}
    cutoff = (NOW - timedelta(days=MAX_AGE_DAYS)).date().isoformat()
    jobs, keys = [], set()
    for company, j, source in raw:
        if not j.get("url") or not j.get("title"):
            continue
        tags = classify(j["title"], j.get("location"), company, source == "company site"
                        or company.lower() in known)
        if not tags:
            continue
        key = re.sub(r"[?#].*$", "", j["url"]).rstrip("/").lower()
        dedupe = (company.lower(), j["title"].lower().strip(), (j.get("location") or "").lower())
        if key in keys or dedupe in keys:
            continue
        keys.update((key, dedupe))
        first_seen = seen.get(key) or TODAY
        seen[key] = first_seen
        posted = j.get("posted") or first_seen
        if posted < cutoff:
            continue
        jobs.append({
            "title": j["title"].strip(),
            "company": company,
            "location": (j.get("location") or "").strip(),
            "url": j["url"],
            "posted": posted,
            "first_seen": first_seen,
            "source": source,
            **tags,
        })
        jobs[-1]["focus"], jobs[-1]["fit"] = fit(j["title"], tags)

    # forget postings that have been gone for a while so seen.json stays small
    live = {re.sub(r"[?#].*$", "", j["url"]).rstrip("/").lower() for j in jobs}
    seen = {k: v for k, v in seen.items() if k in live or v >= cutoff}

    jobs.sort(key=lambda j: (j["first_seen"], j["posted"]), reverse=True)
    OUT.write_text(json.dumps({
        "updated": NOW.isoformat(timespec="minutes"),
        "count": len(jobs),
        "sources": status,
        "jobs": jobs,
    }, indent=1))
    SEEN.write_text(json.dumps(seen, indent=0, sort_keys=True))
    ATS_CACHE.write_text(json.dumps(cache, indent=1, sort_keys=True))
    # the website also needs the company list
    (ROOT / "docs" / "companies.json").write_text(json.dumps(cfg, indent=1))
    ok = sum(1 for s in status.values() if s.startswith("ok"))
    print(f"\n{len(jobs)} relevant postings; {ok}/{len(status)} sources worked", file=sys.stderr)


if __name__ == "__main__":
    main()
