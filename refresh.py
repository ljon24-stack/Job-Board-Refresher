"""Build the public feed from employer job boards and Remotive."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html import unescape
import json
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BOARDS = json.loads((ROOT / "scripts/boards.json").read_text())
NOW = datetime.now(timezone.utc)
LOCAL = r"\b(?:washington\s*,?\s*d\.?\s*c\.?|district of columbia|northern virginia|(?:arlington|alexandria|fairfax|mclean|tysons(?: corner)?|reston|herndon|chantilly|ashburn|sterling|leesburg|vienna|falls church|springfield|lorton|woodbridge|manassas|quantico|dulles|crystal city|rosslyn)\s*,?\s*(?:va\b|virginia\b)|washington\s*(?:dc|d\.c\.)?\s+metro(?:politan)? area)"
US = r"\b(?:u\.?s\.?a?\.?|united states|nationwide)\b"
CATEGORIES = {
    "Sales": r"\b(?:sales|account executive|account representative)\b",
    "Real estate": r"\b(?:real estate|lease administration|title process\w*|property management|transaction coordinator|relocation specialist)\b",
    "China relations": r"\b(?:china|chinese|mandarin|sino.american)\b",
    "Japan relations": r"\b(?:japan|japanese|u\.s.\s*.\s*japan)\b",
    "Foreign relations": r"\b(?:international (?:relations|affairs|development|trade)|foreign (?:affairs|relations|policy)|diploma(?:cy|tic)|geopolitic\w*|global affairs|asia.pacific|indo.pacific)\b",
    "Contracts": r"\b(?:contracts? (?:administrat\w*|specialist|analyst|coordinator|management)|contracting (?:officer|specialist)|subcontracts?)\b",
    "Business administration / development": r"\b(?:business (?:administration|operations|development|analyst)|growth operations|operations (?:associate|coordinator|analyst|specialist)|administrative (?:associate|coordinator|specialist))\b",
    "Research": r"\b(?:research|market intelligence|insights analyst)\b",
    "Procurement": r"\b(?:procurement|purchasing|strategic sourcing|buyer|acquisition specialist)\b",
    "Specialist": r"\bspecialist\b",
}
EXCLUDED = r"\b(?:sr\.?|senior|staff engineer|manager|director|principal|head of|vice president|vp|chief|lead|iii|iv|realtors?|real estate (?:sales )?(?:agents?|brokers?)|leasing agents?|licensed real estate sales\w*|intern(?:ship)?)\b"
JUNIOR = r"\b(?:entry.level|early career|associate|junior|jr\.?|new grad(?:uate)?|graduate program|(?:sales|business) development representative)\b"
YEARS = r"\b(\d{1,2})\s*(?:[–—-]\s*\d{1,2})?\s*(?:\+\s*)?years? (?:of |in )?(?:(?:relevant|professional|related|work|prior|direct|industry|applicable|demonstrated|hands.on)\s+)*experience"
DOLLARS = r"\$\s*(\d{1,3}(?:,\d{3})+|\d{5,6}|\d{2,3}(?:\.\d+)?\s*[kK])"
PAY = re.compile(DOLLARS + r"\s*(?:[–—−-]|to)\s*" + DOLLARS, re.I)

def clean(value):
    return re.sub(r"[ \t]+", " ", re.sub(
        r"<[^>]+>", " ", re.sub(r"<(?:br\b[^>]*|/p|/div|/li)>", "\n",
                               unescape(unescape(value or "")), flags=re.I)))

def has(pattern, value):
    return bool(re.search(pattern, value, re.I))

def money(value):
    value = value.replace(",", "").strip().lower()
    return int(float(value[:-1]) * 1000) if value.endswith("k") else int(value)

def salary(value, dedicated=False):
    ranges = []
    for match in PAY.finditer(value):
        before = value[max(0, match.start()-180):match.start()]
        after = value[match.end():match.end()+65]
        if not dedicated and not has(r"salary|base pay|base compensation|annual pay|pay range|compensation range|annual base|salary band", before + after):
            continue
        if has(r"\b(?:ote|on.target earnings|total compensation|bonus range|commission range|cad|aud|hkd|hourly|per hour|/hr)\b", before[-35:] + after[:25]):
            continue
        low, high = map(money, match.groups())
        if 20000 <= low <= high <= 600000:
            ranges.append((low, high))
    if not ranges and dedicated:
        single = re.fullmatch(DOLLARS + r"\s*(?:usd|(?:per|a|/)\s*year|annually)?", value.strip(), re.I)
        if single:
            amount = money(single[1])
            return amount, amount
    return (min(a for a, _ in ranges), max(b for _, b in ranges)) if ranges else None

def workplace(title, location, body, explicit_remote):
    heading = f"{title} | {location}"
    local = has(LOCAL, location)
    domestic = has(US, location) or has(r"\b(?:worldwide|anywhere in the world)\b", location)
    hybrid = has(r"\bhybrid\b", heading) or has(
        r"\b(?:this (?:role|position|job) (?:is|will be) hybrid|hybrid (?:work (?:model|schedule|arrangement)|role|position)|#li-hybrid)\b", body)
    remote = explicit_remote or has(r"\bremote\b", heading) or has(
        r"\b(?:this (?:role|position|job) (?:is|will be) (?:fully |100% )?remote|#li-remote)\b", body)
    remote_denied = has(r"\b(?:no remote work|not (?:a )?remote|remote work is not (?:available|permitted)|must work on.site)\b", body)
    if hybrid and local:
        return "Hybrid"
    if remote and not hybrid and not remote_denied and (local or domestic):
        if not local and has(r"\b(?:excluding|except)\s+(?:residents of\s+)?(?:virginia|washington,? d\.?c\.?)\b", body):
            return None
        return "Remote"
    return None

def match_job(*, key, title, company, location, body, url, source, posted, deadline=None,
              pay_text=None, employment="", explicit_remote=False, structured_mode=None, structured_pay=None):
    if has(EXCLUDED, title) or urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
        return None
    years = [int(match[1]) for match in re.finditer(YEARS, body, re.I)]
    if (years and min(years) > 3) or (not has(JUNIOR, title) and not any(n <= 3 for n in years)):
        return None
    categories = [category for category, pattern in CATEGORIES.items()
                  if has(pattern, title) or (category in {"China relations", "Japan relations", "Foreign relations"}
                  and has(pattern, body.partition("Equal Opportunity")[0][:4500]))]
    if not categories:
        return None
    if structured_mode == "OnSite":
        return None
    if structured_mode == "Hybrid":
        remote_options = [place.strip() for place in location.split(";")
                          if has(r"\bremote\b", place) and has(US, place)]
        if has(LOCAL, location):
            mode = "Hybrid"
        elif remote_options and not has(r"\b(?:no remote work|not (?:a )?remote)\b", body):
            mode = "Remote"
            location = "; ".join(remote_options)
        else:
            mode = None
    else:
        mode = workplace(title, location, body, explicit_remote or structured_mode == "Remote")
    pay = structured_pay or (salary(pay_text, dedicated=True) if pay_text is not None else salary(body))
    if not mode or not pay or pay[0] < 70000:
        return None
    if has(r"\b(?:part[ _-]?time|intern(?:ship)?)\b", employment + " " + title):
        return None
    types = []
    if has(r"\b(?:full[ _-]?time|this is a permanent position)\b", employment + " " + title + " " + body):
        types.append("Full-time")
    if has(r"\bcontract\b", employment) or has(r"\((?:fixed.term |temporary )?contract(?:or)?\)|\b(?:this is a|this is an)\s+(?:\d+[ -]month\s+)?(?:fixed.term|contract(?:or)?)(?:\s+(?:role|position|assignment))?\b", title + " " + body):
        types.append("Contract")
    if not types or (deadline and datetime.fromisoformat(deadline.replace("Z", "+00:00")) <= NOW):
        return None
    return dict(id=key, title=title.strip(), company=company, location=location, url=url,
                source=source, posted=posted, mode=mode, categories=categories,
                types=types, minimum=pay[0], maximum=pay[1])

def fetch(url):
    request = Request(url, headers={"User-Agent": "CapitalJobBoard/1.0", "Accept": "application/json"})
    with urlopen(request, timeout=35) as response:
        return json.load(response)

def greenhouse(token, company):
    jobs = fetch(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true")["jobs"]
    for job in jobs:
        if job.get("internal_job_id") is None:
            continue
        title = job["title"]
        location = (job.get("location") or {}).get("name") or ""
        metadata = job.get("metadata") or []
        employment = " ".join(str(field.get("value", "")) for field in metadata
                              if has(r"employment|job type|schedule", field.get("name") or ""))
        yield match_job(key=f"{token}:{job['internal_job_id']}", title=title, company=company,
                        location=location, body=clean(job.get("content")), url=job["absolute_url"],
                        source="Employer career site", posted=job.get("first_published"),
                        deadline=job.get("application_deadline"), employment=employment)

def ashby(token, company):
    board = token.split("/", 1)[1]
    address = f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=true"
    response = subprocess.run(["curl", "--fail", "--silent", "--show-error", "--max-time", "35", address],
                              check=True, capture_output=True)
    for job in json.loads(response.stdout)["jobs"]:
        if not job.get("isListed"):
            continue
        locations = [job.get("location"), *(item.get("location") for item in job.get("secondaryLocations", []))]
        compensation = job.get("compensation") or {}
        ranges = [(part["minValue"], part["maxValue"])
                  for part in compensation.get("summaryComponents", [])
                  if part["compensationType"] == "Salary" and part["interval"] == "1 YEAR"
                  and part["currencyCode"] == "USD" and part.get("minValue") and part.get("maxValue")]
        pay = (min(a for a, _ in ranges), max(b for _, b in ranges)) if ranges else None
        yield match_job(key=f"{token}:{job['id']}", title=job["title"], company=company,
                        location="; ".join(filter(None, locations)), body=clean(job.get("descriptionHtml") or job.get("descriptionPlain")),
                        url=job["jobUrl"], source="Employer career site", posted=job.get("publishedAt"),
                        employment=job.get("employmentType") or "", structured_mode=job.get("workplaceType"),
                        structured_pay=pay)


def remotive():
    for job in fetch("https://remotive.com/api/remote-jobs")["jobs"]:
        yield match_job(key=f"remotive:{job['id']}", title=job["title"], company=job["company_name"],
                        location=job.get("candidate_required_location") or "",
                        body=clean(job.get("description")), url=job["url"], source="Remotive",
                        posted=job.get("publication_date"), pay_text=job.get("salary") or "",
                        employment=job.get("job_type") or "", explicit_remote=True)

def collect(source):
    token, label = source
    try:
        if token == "remotive":
            records = remotive()
        elif token.startswith("ashby/"):
            records = ashby(token, label)
        else:
            records = greenhouse(token, label)
        jobs = list(records)
        return token, [job for job in jobs if job is not None]
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print(f"{label}: {error}", flush=True)
        return token, None

def main():
    path = ROOT / "site/jobs.json"
    previous = json.loads(path.read_text())
    old = {job["id"]: job for job in previous["jobs"]}
    sources = [*BOARDS.items(), ("remotive", "Remotive")]
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = dict(pool.map(collect, sources))
    failed = [token for token, jobs in results.items() if jobs is None]
    jobs = {}
    for token, items in results.items():
        if items is None:
            items = [dict(job, unverified=True) for key, job in old.items()
                     if key.startswith(token + ":")]
        for job in items:
            job["firstSeen"] = old.get(job["id"], {}).get("firstSeen", NOW.isoformat())
            existing = jobs.get(job["id"])
            if not existing or (existing["mode"] == "Remote" and job["mode"] == "Hybrid"):
                jobs[job["id"]] = job
    payload = dict(updated=NOW.isoformat() if len(failed) < len(sources) else previous["updated"],
                   failed=len(failed), sources=len(sources), categories=list(CATEGORIES), jobs=list(jobs.values()))
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)
    print(f"{len(jobs)} matches; {len(failed)} of {len(sources)} sources unavailable.")

if __name__ == "__main__":
    main()
