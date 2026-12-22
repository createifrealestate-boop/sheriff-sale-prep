"""One-off: agency list, one agency's summary report, and the monthly tracker."""
import http.cookiejar, json, re, time, urllib.parse, urllib.request
from pathlib import Path
o=Path("analysis/crime/probe"); B="https://www.ucr.pa.gov/paucrspublic/"
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders=[("User-Agent","create-if crime-scores (createifrealestate)")]
log=open(o/"log3.txt","w")
def go(u,data=None):
    time.sleep(2)
    r=urllib.request.Request(B+u,data=urllib.parse.urlencode(data).encode() if data is not None else None)
    try:
        with op.open(r,timeout=180) as f: b=f.read(); print(u[:150],f.status,f.headers.get("Content-Type"),f.geturl(),len(b),file=log,flush=True); return b
    except Exception as e: print(u[:150],"ERR",e,file=log,flush=True); return b""
tok=lambda h:re.search(r'__RequestVerificationToken" type="hidden" value="([^"]+)',h.decode("utf-8","replace")).group(1)
h=go("Report/AgencySummaryReport"); t=tok(h)
for k in ("Agency",):
    b=go("Report/GetReportByValues?ReportType="+k); (o/"agencies.json").write_bytes(b)
ag=json.loads(b); ph=[a for a in ag if "PENN HILLS" in a["Description"].upper()]; print(len(ag),ph,file=log)
v=ph[0]["Value"]
b=go("Report/AgencySummaryReport",{"__RequestVerificationToken":t,"IncidentStartDate":"01/01/2024","IncidentEndDate":"12/31/2024","NIBRSReportBy":"Agency","AgencyByReportBy":v,"DrillDownReportIDs":"-1","reportID":"20"}); (o/"ph2024.html").write_bytes(b)
h=go("Report/AgencyMonthlyTracker"); (o/"tracker.html").write_bytes(h)
