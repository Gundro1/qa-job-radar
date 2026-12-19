"""
QA Job Radar - collects QA / testing / automation jobs from free, public job feeds,
keeps the relevant ones, scores them against your skills and writes a daily report.

Sources (no login used anywhere):
  Remote job boards : Remotive, RemoteOK, Himalayas, Jobicy, Arbeitnow, We Work Remotely
  Company boards    : Greenhouse, Lever, Ashby (companies listed in config.json)
  Community         : Reddit (public JSON), Hacker News "Who is hiring" (Algolia API)
  LinkedIn          : public guest job search (no account), a few gentle requests
  Google Jobs / X   : only if SERPAPI_KEY is set (free tier: 100 searches a month)

Usage:
  python radar.py                 # run all sources
  python radar.py --only reddit   # run one source (name as in SOURCES below)
  python radar.py --out <folder>  # where the report goes (default ./reports or $RADAR_OUT)
"""
import argparse, datetime as dt, hashlib, html, json, os, re, time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
SEEN_FILE = HERE / "data" / "seen.json"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
S = requests.Session()
S.headers.update({"User-Agent": UA, "Accept-Language": "en"})
NOW = dt.datetime.now(dt.timezone.utc)


# ── helpers ────────────────────────────────────────────────────────────────
def get(url, **kw):
    kw.setdefault("timeout", 40)
    r = S.get(url, **kw)
    r.raise_for_status()
    return r


def strip_html(s):
    if not s:
        return ""
    return re.sub(r"\s+", " ", BeautifulSoup(s, "html.parser").get_text(" ")).strip()


def to_date(v):
    """Accept ISO strings, RFC-822 strings, unix seconds/ms. Return aware datetime or None."""
    if v in (None, ""):
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            v = float(v)
            if v > 1e12:
                v /= 1000
            return dt.datetime.fromtimestamp(v, dt.timezone.utc)
        from email.utils import parsedate_to_datetime
        try:
            d = parsedate_to_datetime(v)
        except Exception:
            d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)
    except Exception:
        return None


def job(source, title, company, url, location="", posted=None, salary="", text="", remote=None):
    return {
        "source": source, "title": (title or "").strip(), "company": (company or "").strip(),
        "url": url, "location": (location or "").strip(), "posted": to_date(posted),
        "salary": (salary or "").strip() if isinstance(salary, str) else str(salary),
        "text": strip_html(text)[:4000], "remote": remote,
    }


# ── sources ────────────────────────────────────────────────────────────────
def src_remotive():
    out = []
    for q in ("qa", "tester", "test automation", "quality"):
        for j in get("https://remotive.com/api/remote-jobs", params={"search": q, "limit": 100}).json().get("jobs", []):
            out.append(job("Remotive", j["title"], j["company_name"], j["url"], j.get("candidate_required_location"),
                           j.get("publication_date"), j.get("salary"), j.get("description"), True))
    return out


def src_remoteok():
    data = get("https://remoteok.com/api").json()
    out = []
    for j in data[1:]:
        sal = f"${j['salary_min']:,}–${j['salary_max']:,}" if j.get("salary_min") else ""
        out.append(job("RemoteOK", j.get("position"), j.get("company"), j.get("url"), j.get("location") or "Remote",
                       j.get("date"), sal, (j.get("description") or "") + " " + " ".join(j.get("tags") or []), True))
    return out


def src_himalayas():
    out = []
    for q in ("qa", "quality assurance", "test automation", "tester", "sdet"):
        r = get("https://himalayas.app/jobs/api/search", params={"q": q, "limit": 100})
        for j in r.json().get("jobs", []):
            loc = ", ".join(j.get("locationRestrictions") or []) or "Worldwide"
            sal = f"{j.get('currency') or ''} {j['minSalary']:,}–{j['maxSalary']:,}" if j.get("minSalary") and j.get("maxSalary") else ""
            out.append(job("Himalayas", j.get("title"), j.get("companyName"), j.get("applicationLink") or j.get("guid"),
                           loc, j.get("pubDate"), sal, j.get("description") or j.get("excerpt"), True))
    return out


def src_jobicy():
    out = []
    for tag in ("qa", "testing", "quality-assurance", "automation"):
        r = get("https://jobicy.com/api/v2/remote-jobs", params={"count": 50, "tag": tag})
        for j in r.json().get("jobs", []):
            sal = f"{j.get('salaryCurrency', '')} {j['annualSalaryMin']}–{j.get('annualSalaryMax', '')}" if j.get("annualSalaryMin") else ""
            out.append(job("Jobicy", j.get("jobTitle"), j.get("companyName"), j.get("url"), j.get("jobGeo"),
                           j.get("pubDate"), sal, j.get("jobDescription") or j.get("jobExcerpt"), True))
    return out


def src_arbeitnow():
    out = []
    for page in (1, 2, 3):
        for j in get("https://www.arbeitnow.com/api/job-board-api", params={"page": page}).json().get("data", []):
            out.append(job("Arbeitnow", j["title"], j["company_name"], j["url"], j.get("location"), j.get("created_at"),
                           "", j.get("description"), j.get("remote")))
    return out


def src_weworkremotely():
    out = []
    root = ET.fromstring(get("https://weworkremotely.com/remote-jobs.rss").content)
    for it in root.iter("item"):
        t = it.findtext("title") or ""
        company, _, title = t.partition(":")
        out.append(job("We Work Remotely", title or t, company if title else "", it.findtext("link"),
                       it.findtext("region") or "Remote", it.findtext("pubDate"), "", it.findtext("description"), True))
    return out


def src_greenhouse():
    out, bad = [], []
    for slug in CFG.get("greenhouse", []):
        try:
            for j in get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs", params={"content": "true"}).json().get("jobs", []):
                out.append(job("Greenhouse", j["title"], slug, j["absolute_url"], (j.get("location") or {}).get("name", ""),
                               j.get("updated_at"), "", html.unescape(j.get("content") or "")))
        except Exception:
            bad.append(slug)
        time.sleep(0.5)
    if bad:
        print(f"    (no Greenhouse board for: {', '.join(bad)})")
    return out


def src_lever():
    out, bad = [], []
    for slug in CFG.get("lever", []):
        try:
            for j in get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"}).json():
                c = j.get("categories") or {}
                out.append(job("Lever", j["text"], slug, j["hostedUrl"], c.get("location", ""), j.get("createdAt"),
                               "", j.get("descriptionPlain") or j.get("description"), (j.get("workplaceType") == "remote") or None))
        except Exception:
            bad.append(slug)
        time.sleep(0.5)
    if bad:
        print(f"    (no Lever board for: {', '.join(bad)})")
    return out


def src_ashby():
    out, bad = [], []
    for slug in CFG.get("ashby", []):
        try:
            data = get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}", params={"includeCompensation": "true"}).json()
            for j in data.get("jobs", []):
                comp = (j.get("compensation") or {}).get("compensationTierSummary") or ""
                out.append(job("Ashby", j["title"], slug, j.get("jobUrl"), j.get("location", ""), j.get("publishedAt"),
                               comp, j.get("descriptionPlain") or "", j.get("isRemote")))
        except Exception:
            bad.append(slug)
        time.sleep(0.5)
    if bad:
        print(f"    (no Ashby board for: {', '.join(bad)})")
    return out


def src_hackernews():
    r = get("https://hn.algolia.com/api/v1/search_by_date",
            params={"query": "Who is hiring", "tags": "story,author_whoishiring", "hitsPerPage": 5}).json()
    story = next((h for h in r["hits"] if "who is hiring" in h["title"].lower()), None)
    if not story:
        return []
    item = get(f"https://hn.algolia.com/api/v1/items/{story['objectID']}").json()
    out = []
    for c in item.get("children", []):
        text = strip_html(c.get("text") or "")
        if not text:
            continue
        first = text.split("|")
        company = first[0].strip()[:60]
        title = " | ".join(x.strip() for x in first[1:3])[:120] or text[:120]
        loc = next((x.strip() for x in first if re.search(r"remote|onsite|hybrid", x, re.I)), "")
        out.append(job("Hacker News", title, company, f"https://news.ycombinator.com/item?id={c['id']}", loc,
                       c.get("created_at"), "", text))
    return out


def src_reddit():
    """Reddit's official API (free). Needs REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET from
    https://www.reddit.com/prefs/apps (create a 'script' app). Reddit blocks anonymous scripts."""
    cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
    if not (cid and secret):
        print("    (skipped: set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET - see README)")
        return []
    ua = "windows:qa-job-radar:1.0 (personal job search)"
    tok = S.post("https://www.reddit.com/api/v1/access_token", auth=(cid, secret),
                 data={"grant_type": "client_credentials"}, headers={"User-Agent": ua}, timeout=40).json()["access_token"]
    out = []
    for sub in CFG.get("reddit_subs", []):
        try:
            data = get(f"https://oauth.reddit.com/r/{sub}/new", params={"limit": 100},
                       headers={"User-Agent": ua, "Authorization": f"bearer {tok}"}).json()
            for p in data["data"]["children"]:
                d = p["data"]
                t = d.get("title", "")
                # only hiring posts, not people looking for work
                if re.search(r"for hire|\[fh\]|looking for (a )?job|seeking", t, re.I) and not re.search(r"\bhiring\b", t, re.I):
                    continue
                if sub in ("forhire", "jobbit", "WorkOnline", "Nigeria") and not re.search(r"hiring", t, re.I):
                    continue
                out.append(job(f"Reddit r/{sub}", t, f"u/{d.get('author')}", "https://www.reddit.com" + d["permalink"],
                               "", d.get("created_utc"), "", d.get("selftext")))
        except Exception as e:
            print(f"    (r/{sub} failed: {e})")
        time.sleep(2)
    return out


def src_linkedin():
    """Public guest search - no login. Kept small and slow so the IP is not blocked."""
    out = []
    secs = int(CFG.get("linkedin_days", 3)) * 86400
    for s in CFG.get("linkedin_searches", []):
        params = {"keywords": s["keywords"], "location": s["location"], "f_TPR": f"r{secs}", "start": 0}
        if s.get("remote"):
            params["f_WT"] = 2
        try:
            r = get("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search", params=params)
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code == 429:
                # LinkedIn asked us to slow down: respect it and stop LinkedIn for this run
                print(f"    (LinkedIn said 'too many requests' - stopping LinkedIn for today, {len(out)} jobs kept)")
                break
            print(f"    (LinkedIn '{s['keywords']} / {s['location']}' failed: {e})")
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        for li in soup.select("li"):
            a = li.select_one("a.base-card__full-link") or li.select_one("a")
            t = li.select_one(".base-search-card__title")
            if not (a and t):
                continue
            comp = li.select_one(".base-search-card__subtitle")
            loc = li.select_one(".job-search-card__location")
            when = li.select_one("time")
            sal = li.select_one(".job-search-card__salary-info")
            out.append(job("LinkedIn", t.get_text(strip=True), comp.get_text(strip=True) if comp else "",
                           a["href"].split("?")[0], loc.get_text(strip=True) if loc else s["location"],
                           when.get("datetime") if when else None, sal.get_text(strip=True) if sal else "",
                           "", True if s.get("remote") else None))
        time.sleep(12)
    return out


def src_serpapi():
    key = os.environ.get("SERPAPI_KEY")
    if not key:
        print("    (skipped: set SERPAPI_KEY to add Google Jobs and public X posts)")
        return []
    out = []
    for q in CFG.get("serpapi_queries", []):
        params = dict(q, api_key=key)
        data = get("https://serpapi.com/search.json", params=params).json()
        if q["engine"] == "google_jobs":
            for j in data.get("jobs_results", []):
                link = (j.get("apply_options") or [{}])[0].get("link") or j.get("share_link")
                ext = j.get("detected_extensions") or {}
                out.append(job("Google Jobs", j.get("title"), j.get("company_name"), link, j.get("location"),
                               None, ext.get("salary", ""), j.get("description"), ext.get("work_from_home")))
        else:
            for j in data.get("organic_results", []):
                out.append(job("X (via Google)", j.get("title"), j.get("source") or "x.com", j.get("link"), "",
                               None, "", j.get("snippet")))
    return out


SOURCES = {
    "remotive": src_remotive, "remoteok": src_remoteok, "himalayas": src_himalayas, "jobicy": src_jobicy,
    "arbeitnow": src_arbeitnow, "weworkremotely": src_weworkremotely, "greenhouse": src_greenhouse,
    "lever": src_lever, "ashby": src_ashby, "hackernews": src_hackernews, "reddit": src_reddit,
    "linkedin": src_linkedin, "serpapi": src_serpapi,
}


# ── filtering and scoring ─────────────────────────────────────────────────
def kw_regex(words):
    parts = []
    for w in words:
        w = w.strip().lower()
        if not w:
            continue
        # short words like "qa", "qe", "uat" must be whole words
        parts.append(r"\b" + re.escape(w) + r"\b" if len(w) <= 4 else re.escape(w))
    return re.compile("|".join(parts), re.I)


TITLE_RE = kw_regex(CFG["title_keywords"])
EXCL_RE = kw_regex(CFG["title_exclude"])
LOC_RE = kw_regex(CFG["good_locations"])


def is_qa(j):
    t = j["title"]
    if EXCL_RE.search(t):
        return False
    # people looking for work, not jobs
    if re.search(r"seeking work|for hire|\[for hire\]|looking for work", f"{j['company']} {t} {j['text'][:200]}", re.I):
        return False
    if TITLE_RE.search(t):
        return True
    # posts whose title is generic ("We're hiring", HN comments) - look at the text instead
    if j["source"].startswith(("Reddit", "Hacker News", "X ")):
        return bool(re.search(r"\b(qa|sdet|quality assurance|test automation|software tester|qa engineer)\b", j["text"], re.I))
    return False


def location_fit(j):
    """yes   = open to someone in Nigeria (worldwide, Africa, EMEA, Nigeria …)
       check = says only "Remote" or nothing - open the ad to see who can apply
       no    = tied to other countries (e.g. "India", "United States", "US only")"""
    loc = (j["location"] or "").strip()
    if re.search(r"\b(us only|usa only|us-only|united states only|must be (based|located) in the (us|united states))\b",
                 f"{loc} {j['text']}", re.I):
        return "no"
    # a country named in the title wins over "Anywhere" (e.g. "Remote (US)", "Remote | Philippines")
    if re.search(r"\b(us|usa|u\.s\.|united states|america|canada|uk|india|philippines|pakistan|brazil|mexico|latam|"
                 r"germany|poland|australia|europe|eu)\b", f"{j['title']} {j['company']}", re.I) \
            and not re.search(r"nigeria|africa|emea", j["title"], re.I):
        return "no"
    if LOC_RE.search(loc):
        return "yes"
    if not loc or re.fullmatch(r"(?i)(fully )?remote( job)?|remote[\s,/-]*(remote)?|n/?a|-", loc):
        return "check"
    return "no"


def score(j):
    text = f"{j['title']} {j['text']}".lower()
    s, hits = 0, []
    for skill, w in CFG["cv_skills"].items():
        if re.search(r"\b" + re.escape(skill) + r"\b", text):
            s += w
            hits.append(skill)
    if location_fit(j) == "yes":
        s += 3
    if re.search(r"nigeria|lagos|africa", f"{j['location']} {j['text']}", re.I):
        s += 3
    if re.search(r"\b(senior|staff|principal|head of|director)\b", j["title"], re.I):
        s -= 1
    return s, hits


def key_of(j):
    base = re.sub(r"\W+", " ", f"{j['title']} {j['company']}".lower()).strip()
    return hashlib.sha1(base.encode()).hexdigest()[:16]


# ── report ────────────────────────────────────────────────────────────────
def write_report(jobs, outdir, stats):
    outdir.mkdir(parents=True, exist_ok=True)
    day = NOW.astimezone().strftime("%Y-%m-%d")
    # Excel
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = "Jobs"
    cols = ["New", "Score", "Title", "Company", "Location", "Location fit", "Salary", "Posted", "Source", "Matched skills", "Link"]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(name="Arial", bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E78")
    for j in jobs:
        ws.append(["NEW" if j["new"] else "", j["score"], j["title"], j["company"], j["location"], j["fit"], j["salary"],
                   j["posted"].strftime("%Y-%m-%d") if j["posted"] else "", j["source"], ", ".join(j["hits"]), j["url"]])
        ws.cell(ws.max_row, 11).hyperlink = j["url"]
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.font = Font(name="Arial", size=10, color="0563C1" if c.column == 11 else "000000", underline="single" if c.column == 11 else None)
    for col, w in zip("ABCDEFGHIJK", [6, 7, 45, 22, 24, 10, 18, 11, 18, 35, 50]):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    xlsx = outdir / f"QA_Jobs_{day}.xlsx"
    wb.save(xlsx)

    # HTML
    def row(j):
        posted = j["posted"].strftime("%d %b") if j["posted"] else ""
        badge = '<span class="new">NEW</span> ' if j["new"] else ""
        fit = {"yes": "fit-yes", "no": "fit-no"}.get(j["fit"], "fit-check")
        return (f'<tr data-new="{1 if j["new"] else 0}" data-fit="{j["fit"]}"><td class="sc">{j["score"]}</td>'
                f'<td>{badge}<a href="{html.escape(j["url"] or "#")}" target="_blank" rel="noopener">{html.escape(j["title"])}</a>'
                f'<div class="sk">{html.escape(", ".join(j["hits"][:8]))}</div></td>'
                f'<td>{html.escape(j["company"])}</td><td class="{fit}">{html.escape(j["location"] or "—")}</td>'
                f'<td>{html.escape(j["salary"])}</td><td>{posted}</td><td class="src">{html.escape(j["source"])}</td></tr>')

    src_rows = "".join(f"<tr><td>{html.escape(k)}</td><td>{v['raw']}</td><td>{v['qa']}</td><td>{html.escape(v.get('error', ''))}</td></tr>"
                       for k, v in stats.items())
    n_new = sum(j["new"] for j in jobs)
    page = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>QA Job Radar {day}</title><style>
body{{font-family:Segoe UI,Arial,sans-serif;max-width:1200px;margin:20px auto;padding:0 16px;color:#1d2330;line-height:1.45}}
h1{{font-size:24px;margin:0}}.meta{{color:#5b6473;font-size:14px;margin:4px 0 14px}}
.bar{{display:flex;gap:10px;flex-wrap:wrap;margin:10px 0}}.bar label{{font-size:14px;background:#f4f6f9;padding:4px 10px;border-radius:6px}}
input[type=search]{{padding:6px 10px;border:1px solid #cfd6e0;border-radius:6px;min-width:240px}}
table{{border-collapse:collapse;width:100%;font-size:13.5px}}th,td{{border-bottom:1px solid #e3e7ee;padding:6px 8px;text-align:left;vertical-align:top}}
th{{background:#f4f6f9;position:sticky;top:0}}a{{color:#0b57d0;text-decoration:none}}a:hover{{text-decoration:underline}}
.sc{{font-weight:700;text-align:center}}.sk{{color:#6b7380;font-size:12px}}.src{{color:#6b7380;font-size:12px}}
.new{{background:#e8f5e9;color:#2e7d32;font-size:11px;font-weight:700;padding:1px 5px;border-radius:3px}}
.fit-yes{{color:#2e7d32}}.fit-no{{color:#c62828;text-decoration:line-through}}.fit-check{{color:#a45c00}}
details{{margin-top:24px;font-size:13px}}</style></head><body>
<h1>QA Job Radar</h1><div class="meta">{day} · {len(jobs)} QA jobs · {n_new} new since last run · sorted by match score</div>
<div class="bar"><input type="search" id="q" placeholder="Filter (e.g. playwright, fintech, Lagos)">
<label><input type="checkbox" id="onlyNew"> New only</label><label><input type="checkbox" id="onlyFit" checked> Hide locations that don't fit</label></div>
<table id="t"><thead><tr><th>Score</th><th>Job</th><th>Company</th><th>Location</th><th>Salary</th><th>Posted</th><th>Source</th></tr></thead>
<tbody>{''.join(row(j) for j in jobs)}</tbody></table>
<details><summary>Sources this run</summary><table><tr><th>Source</th><th>Jobs read</th><th>QA jobs</th><th>Problem</th></tr>{src_rows}</table></details>
<script>
const q=document.getElementById('q'),n=document.getElementById('onlyNew'),f=document.getElementById('onlyFit');
function apply(){{const s=q.value.toLowerCase();document.querySelectorAll('#t tbody tr').forEach(r=>{{
 const ok=(!s||r.innerText.toLowerCase().includes(s))&&(!n.checked||r.dataset.new==='1')&&(!f.checked||r.dataset.fit!=='no');
 r.style.display=ok?'':'none';}});}}
[q,n,f].forEach(e=>e.addEventListener('input',apply));apply();
</script></body></html>"""
    page_path = outdir / f"QA_Jobs_{day}.html"
    page_path.write_text(page, encoding="utf-8")
    return page_path, xlsx


# ── main ──────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma-separated source names")
    ap.add_argument("--out", default=os.environ.get("RADAR_OUT") or str(HERE / "reports"),
                    help="report folder (default: ./reports, or the RADAR_OUT environment variable)")
    a = ap.parse_args()
    names = a.only.split(",") if a.only else list(SOURCES)

    all_jobs, stats = [], {}
    for name in names:
        print(f"- {name} …", flush=True)
        try:
            got = SOURCES[name]()
            qa = [j for j in got if j["title"] and j["url"] and is_qa(j)]
            stats[name] = {"raw": len(got), "qa": len(qa)}
            all_jobs += qa
            print(f"    {len(got)} read, {len(qa)} QA")
        except Exception as e:
            stats[name] = {"raw": 0, "qa": 0, "error": f"{type(e).__name__}: {str(e)[:120]}"}
            print(f"    FAILED {stats[name]['error']}")

    # age filter, de-duplicate, score
    max_age = dt.timedelta(days=CFG.get("max_age_days", 21))
    seen = json.loads(SEEN_FILE.read_text()) if SEEN_FILE.exists() else {}
    uniq = {}
    for j in all_jobs:
        if j["posted"] and NOW - j["posted"] > max_age:
            continue
        k = key_of(j)
        if k in uniq:
            continue
        j["fit"] = location_fit(j)
        j["score"], j["hits"] = score(j)
        j["new"] = k not in seen
        uniq[k] = j
    jobs = sorted(uniq.values(), key=lambda j: (-j["score"], -(j["posted"].timestamp() if j["posted"] else 0)))

    today = NOW.strftime("%Y-%m-%d")
    for k in uniq:
        seen.setdefault(k, today)
    SEEN_FILE.parent.mkdir(exist_ok=True)
    SEEN_FILE.write_text(json.dumps(seen))

    page, xlsx = write_report(jobs, Path(a.out), stats)
    print(f"\n{len(jobs)} QA jobs ({sum(j['new'] for j in jobs)} new)")
    print(f"Report: {page}\nExcel : {xlsx}")


if __name__ == "__main__":
    main()
