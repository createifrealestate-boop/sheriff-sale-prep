"""Suburb crime counts from the Pennsylvania State Police UCR site (public "Offense and Arrest Summary Report"):
crimes against person / property / society and population, per police agency and year -> state/crime/ucr.json.
Also the Agency Monthly Tracker (which months each agency reported) -> kept raw for crime_scores.py.
One request every ~2 s; stops on 403/429. Runs in GitHub Actions (the Claude workspace can't reach the site).
Usage: python3 scripts/crime_ucr.py [END_DATE yyyy-mm-dd]   END_DATE = last day of the newest city month."""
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


def main():
    end = dt.date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else dt.date.today().replace(day=1) - dt.timedelta(days=1)
    years = [end.year - i for i in range(len(CFG["newest_first"]))]
    ids = {a["Description"].split(" - ")[0]: a["Value"] for a in json.loads(go(B + "Report/GetReportByValues?ReportType=Agency")[0])}
    res = {"pulled": dt.date.today().isoformat(), "end": end.isoformat(), "agencies": {}, "errors": []}
    for ori in sorted({*CFG["agencies"].values(), *CFG["not_in_crm_yet"].values()}):
        for y in years:
            last = end if y == end.year else dt.date(y, 12, 31)
            try:
                wb = export("AgencySummaryReport", {"IncidentStartDate": f"01/01/{y}", "IncidentEndDate": last.strftime("%m/%d/%Y"),
                            "NIBRSReportBy": "Agency", "AgencyByReportBy": ids[ori], "DrillDownReportIDs": "-1", "reportID": "20"})
                res["agencies"].setdefault(ori, {})[str(y)] = parse(wb) if wb else {}
            except Exception as e:
                res["errors"].append(f"{ori} {y}: {e}")
        print(ori, res["agencies"].get(ori), flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(OUT / "ucr.json", "w"), indent=1)
    for y in years:
        try:
            wb = export("AgencyMonthlyTracker", {"BeginMonthYear": f"Jan - {y}", "AdminEndMonthYear": f"Dec - {y}", "AMTReportBy": "Agency",
                        "AMTAgencyByReportBy": "-1", "AMTSubmissionType": "1", "AdminReportYear": str(y), "AdminAMTSubmissionType": "1",
                        "AdminAgency": "-1", "reportID": "84"})
            rows = [[c for c in r] for r in wb.active.iter_rows(values_only=True)] if wb else None
            json.dump(rows, open(OUT / f"tracker_{y}.json", "w"), default=str)
            print("tracker", y, len(rows) if rows else None)
        except Exception as e:
            print("tracker", y, "failed", e)


if __name__ == "__main__":
    main()
