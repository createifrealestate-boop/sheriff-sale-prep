"""Suburb crime counts from the Pennsylvania State Police UCR site (public "Offense and Arrest Summary Report"):
crimes against person / property / society and population, per police agency and year -> state/crime/ucr.json.
Also the Agency Monthly Tracker (which months each agency really reported), so quiet months are not read as safe months.
Departments with under min_months reported in the newest 12 months are skipped (they keep their Niche estimate).
One request every ~2 s; stops on 403/429. Runs in GitHub Actions (the Claude workspace can't reach the site).
Usage: python3 scripts/crime_ucr.py END_DATE   (yyyy-mm-dd, last day of a quarter)"""
import datetime as dt, html, http.cookiejar, io, json, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://www.ucr.pa.gov"
B = HOST + "/paucrspublic/"
CFG = json.load(open(ROOT / "reference/crime_config.json"))
OUT = ROOT / "state/crime"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders = [("User-Agent", "create-if crime-scores (createifrealestate)")]


def go(url, data=None):
    for i in range(3):
        time.sleep(2 + 5 * i)
        try:
            r = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data else None)
            with op.open(r, timeout=180) as f:
                return f.read(), f.headers.get("Content-Type") or ""
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                sys.exit(f"The state site refused the request ({e.code}); stopping.")
            err = e
        except Exception as e:
            err = e
    raise RuntimeError(f"{url[:120]}: {err}")


def export(page, data):
    """Submit a report form and return the report as a workbook (None if the form gave no report)."""
    h = go(B + "Report/" + page)[0].decode("utf-8", "replace")
    tok = re.search(r'__RequestVerificationToken" type="hidden" value="([^"]+)', h).group(1)
    h = go(B + "Report/" + page, {"__RequestVerificationToken": tok, **data})[0].decode("utf-8", "replace")
    m = re.search(r'id="frmReport" src="?([^\s">]+)', h)
    if not m:
        return None
    src = html.unescape(m.group(1)).split("PAUCRSPublic//", 1)[1]
    f = go(HOST + "/PAUCRSPublic/" + src)[0].decode("utf-8", "replace")
    m = re.search(r'"ExportUrlBase":"([^"]+)"', f)
    if not m:
        return None
    b, ct = go(HOST + json.loads('"' + m.group(1) + '"') + "EXCELOPENXML")
    return openpyxl.load_workbook(io.BytesIO(b)) if "spreadsheet" in ct else None


num = lambda s: int(str(s).replace(",", ""))


def parse(wb):
    rows = [[x for x in r if x is not None] for r in wb.active.iter_rows(values_only=True)]
    out, cat = {}, None
    for r in rows:
        for x in map(str, r):
            if x.startswith("Agency:"):
                out["agency"] = x[7:].strip()
            m = re.match(r"Crime Against (Person|Property|Society)", x)
            if m:
                cat = m.group(1)
            m = re.match(r"Population\s*:\s*([\d,]+)", x)
            if m:
                out["population"] = num(m.group(1))
        if cat and len(r) >= 2 and "This year" in str(r[1]):
            out[cat] = num(r[0])
        if str(r[0] if r else "").startswith('Total Group "A"') and len(r) > 2:
            out["total"] = num(r[1])
    if all(k in out for k in ("Person", "Property", "Society", "total")):
        out["adds_up"] = out["Person"] + out["Property"] + out["Society"] == out["total"]
    return out


def months(a, b):
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month):
        yield y, m
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def windows(end, n=3):
    """n 12-month windows ending at `end` (a month end), newest first, cut at CFG data_from."""
    first, out = dt.date.fromisoformat(CFG["data_from"]), []
    for i in range(n):
        b = (dt.date(end.year - i, end.month, 28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        a = max(dt.date(b.year - (b.month < 12), b.month % 12 + 1, 1), first)
        if a <= b:
            out.append((a, b))
    return out


def by_year(a, b):
    """The report form only takes ranges inside one calendar year."""
    return [(a, b)] if a.year == b.year else [(a, dt.date(a.year, 12, 31)), (dt.date(b.year, 1, 1), b)]


def tracker(year):
    wb = export("AgencyMonthlyTracker", {"BeginMonthYear": f"Jan - {year}", "AdminEndMonthYear": f"Dec - {year}", "AMTReportBy": "Agency",
                "AMTAgencyByReportBy": "-1", "AMTSubmissionType": "1", "AdminReportYear": str(year), "AdminAMTSubmissionType": "1",
                "AdminAgency": "-1", "reportID": "84"})
    out = {}
    for r in wb.active.iter_rows(values_only=True):
        r = [x for x in r if x is not None]
        if len(r) == 15 and re.fullmatch(r"PA\w{7}", str(r[1])):
            out[r[1]] = [None if str(x).strip() == "" else num(re.sub(r"[^\d]", "", str(x)) or 0) for x in r[2:14]]
    return out


def main():
    end = dt.date.fromisoformat(sys.argv[1])
    wins = windows(end, len(CFG["newest_first"]))
    ids = {a["Description"].split(" - ")[0]: a["Value"] for a in json.loads(go(B + "Report/GetReportByValues?ReportType=Agency")[0])}
    track = {str(y): tracker(y) for y in sorted({y for a, b in wins for y in (a.year, b.year)})}
    if any(len(t) < 100 for t in track.values()):
        sys.exit(f"The monthly tracker looks incomplete: { {y: len(t) for y, t in track.items()} }")
    res = {"pulled": dt.date.today().isoformat(), "end": end.isoformat(), "windows": [[a.isoformat(), b.isoformat()] for a, b in wins],
           "months": {}, "counts": {}, "errors": []}
    a0, b0 = wins[0]
    for ori in sorted({*CFG["agencies"].values(), *CFG["not_in_crm_yet"].values()}):
        res["months"][ori] = {f"{y}-{m:02d}": (track[str(y)].get(ori) or [None] * 12)[m - 1] for a, b in wins for y, m in months(a, b)}
        reported = sum(res["months"][ori][f"{y}-{m:02d}"] is not None for y, m in months(a0, b0))
        if reported < CFG["min_months"]:
            print(ori, "reports", reported, "of the last 12 months: skipped", flush=True)
            continue
        for w, (a, b) in enumerate(wins):
            for s, e in by_year(a, b):
                try:
                    wb = export("AgencySummaryReport", {"IncidentStartDate": s.strftime("%m/%d/%Y"), "IncidentEndDate": e.strftime("%m/%d/%Y"),
                                "NIBRSReportBy": "Agency", "AgencyByReportBy": ids[ori], "DrillDownReportIDs": "-1", "reportID": "20"})
                    p = parse(wb) if wb else {}
                    if not p.get("adds_up"):
                        raise ValueError(f"unreadable report {p}")
                    res["counts"].setdefault(ori, []).append({"window": w, "from": s.isoformat(), "to": e.isoformat(), **p})
                except Exception as x:
                    res["errors"].append(f"{ori} {s}..{e}: {x}")
        print(ori, res["counts"].get(ori, [{}])[0], flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(OUT / "ucr.json", "w"), indent=1)
    print("errors:", res["errors"])


if __name__ == "__main__":
    main()
