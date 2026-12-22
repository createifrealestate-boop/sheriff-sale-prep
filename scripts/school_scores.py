"""School district scores for the CRM from Pennsylvania's own test results (Dept. of Education, "Assessment Reporting" page):
PSSA grades 3-8 English + math, and Keystone grade 11 Algebra I + Literature, district level, all students.
Per district and year: percent proficient or above minus the state average for the same grade and subject, averaged over
students tested. Newest three years at 50/30/20, then ranked among all PA school districts: score = percent of districts it beats.
File names change every year, so the links are read from the page. Runs in GitHub Actions (monthly check; a new year appears
about once a year). Nothing is written unless a new year is out for BOTH tests. Out: state/schools/scores.json, history.csv.
Usage: school_scores.py [--force]"""
import bisect, collections, csv, datetime as dt, html, io, json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state/schools"
PAGE = "https://www.pa.gov/agencies/education/data-and-reporting/assessment-reporting"
WEIGHTS = [0.5, 0.3, 0.2]  # newest year first
COUNTIES = {"ALLEGHENY", "WESTMORELAND", "BEAVER", "WASHINGTON", "ARMSTRONG"}  # the CRM's districts; names repeat elsewhere
EXTRA = ["Duquesne City"]  # in Allegheny County but not in the CRM's list: used by the area model only


def get(url):
    for i in range(3):
        time.sleep(2 + 10 * i)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "create-if school-scores (createifrealestate)"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()
        except Exception as e:
            err = e
    sys.exit(f"Could not read {url}: {err}")


def links():
    """{(test, year): url} of the district-level Excel files on the page."""
    out = {}
    for h in re.findall(r'href="([^"]+\.xlsx[^"]*)"', get(PAGE).decode("utf-8", "replace"), re.I):
        u = urllib.parse.urljoin(PAGE, html.unescape(h).strip())
        name = urllib.parse.unquote(u.rsplit("/", 1)[1]).lower()
        y = re.match(r"(20\d\d)\b", name)
        test = "pssa" if "pssa" in name else "keystone" if "keystone" in name else None
        if y and test and "district" in name:
            out.setdefault((test, int(y.group(1))), urllib.parse.quote(u, safe=":/%?=&"))
    return out


def read(data, test, year):
    """[(district id, county, name, subject, grade, students, percent proficient or above)]"""
    rows, head = [], None
    for r in openpyxl.load_workbook(io.BytesIO(data), read_only=True).worksheets[0].iter_rows(values_only=True):
        if head is None:
            if r and str(r[0]).strip() == "Year":
                head = [str(c or "").strip() for c in r]
            continue
        x = dict(zip(head, r))
        if x.get("Group") != "All Students" or int(x["Year"]) != year:
            continue
        subj, grade = str(x["Subject"]), str(x["Grade"])
        if not re.search(r"English|Math", subj) if test == "pssa" else not re.search(r"Algebra|Literature", subj):
            continue
        if grade not in ({"3", "4", "5", "6", "7", "8"} if test == "pssa" else {"11"}):
            continue
        p = next((x[k] for k in head if re.search(r"proficient and above|advanced/proficient", k, re.I)), None)
        if isinstance(p, (int, float)) and isinstance(x["Number Scored"], (int, float)):  # blank = under 11 students
            rows.append((x["AUN"], str(x["County"]).upper(), x["District Name"], subj, grade, x["Number Scored"], float(p)))
    n = len({r[0] for r in rows})
    if n < 450 or len(rows) < (4500 if test == "pssa" else 800):
        sys.exit(f"{test} {year}: only {n} districts and {len(rows)} rows could be read; scores not updated")
    return rows


def pct(d):
    o = sorted(d.values())
    return {k: 50 * (bisect.bisect_left(o, v) + bisect.bisect_right(o, v)) / len(o) for k, v in d.items()}


def norm(s):
    s = re.sub(r"\b(SD|AREA|BOROUGH|TOWNSHIP|CITY|PUBLIC SCHOOLS)\b", "", s.upper())
    s = re.sub(r"\bSAINT\b", "ST", re.sub(r"\bMOUNT\b", "MT", re.sub(r"\bHILLS\b", "HILL", s)))
    return re.sub(r"[^A-Z]", "", s)


def main():
    L = links()
    years = sorted({y for t, y in L if ("pssa", y) in L and ("keystone", y) in L}, reverse=True)[:3]
    if len(years) < 3:
        sys.exit(f"Found files for {sorted(L)}: need three years of both tests")
    f = OUT / "scores.json"
    old = json.load(open(f)) if f.exists() else {}
    print("Newest results on the page:", years[0], "| scores use:", old.get("years"))
    if old.get("years") == years and "--force" not in sys.argv:
        return print("Nothing new")
    if old and years[0] < old["years"][0]:
        sys.exit("The page lists older years than the scores already use; nothing changed")
    dev, name = {}, {}
    for y in years:
        rows = [r for t in ("pssa", "keystone") for r in read(get(L[t, y]), t, y)]
        st = collections.defaultdict(lambda: [0, 0])
        for _, _, _, s, g, k, p in rows:
            st[s, g][0] += k * p
            st[s, g][1] += k
        d = collections.defaultdict(lambda: [0, 0])
        for a, c, n, s, g, k, p in rows:
            d[a][0] += k * (p - st[s, g][0] / st[s, g][1])
            d[a][1] += k
            name.setdefault(a, (n, c))
        dev[y] = {a: v[0] / v[1] for a, v in d.items()}
    W = dict(zip(years, WEIGHTS))
    blend = {a: sum(W[y] * dev[y][a] for y in years if a in dev[y]) / sum(W[y] for y in years if a in dev[y])
             for a in name if a in dev[years[0]]}
    score, by_year = pct(blend), {y: pct(dev[y]) for y in years}
    idx = collections.defaultdict(list)
    for a in blend:
        if name[a][1] in COUNTIES:
            idx[norm(name[a][0])].append(a)
    before = {r["school_district_name"]: r for r in json.load(open(OUT / "before_2026-12.json"))["rows"]}
    out, bad = [], []
    for n in [*before, *EXTRA]:
        m = idx.get(norm(n), [])
        if len(m) != 1:
            bad.append((n, [name[a] for a in m]))
            continue
        a = m[0]
        out.append({"name": n, "in_crm": n in before, "score": round(score[a], 1), "above_state_avg": round(blend[a], 1),
                    "by_year": {str(y): round(by_year[y][a], 1) if a in by_year[y] else None for y in years},
                    "niche_grade": before.get(n, {}).get("niche_grade"),
                    "notes": "Covers the district's own grades only; its grades 7-12 attend Pittsburgh schools." if n.startswith("Wilkinsburg") else None})
    if bad:
        sys.exit(f"Districts not matched to one state record: {bad}")
    src = f"PA Dept. of Education test results (PSSA, Keystone) {years[2]}-{years[0]}, newest year counts half; percent of {len(blend)} PA districts it beats"
    prev = {r["name"]: r["score"] for r in old.get("rows", [])}
    print("Moved 10+ points:", [(r["name"], prev[r["name"]], r["score"]) for r in out if r["name"] in prev and abs(r["score"] - prev[r["name"]]) >= 10])
    json.dump({"years": years, "weights": WEIGHTS, "built": dt.date.today().isoformat(), "districts_ranked": len(blend), "source": src,
               "rows": out}, open(f, "w"), indent=1)
    h = OUT / "history.csv"
    keep = [r for r in list(csv.reader(open(h)))[1:] if r[0] != str(years[0])] if h.exists() else []
    with open(h, "w", newline="") as fh:
        csv.writer(fh).writerows([["newest_year", "district", "score"], *keep, *[[years[0], r["name"], r["score"]] for r in out]])
    print(f"{len(out)} districts scored, {years}")


if __name__ == "__main__":
    main()
