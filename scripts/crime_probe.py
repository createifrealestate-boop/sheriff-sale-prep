"""One-off: agency list, one agency's summary report, and the monthly tracker."""
import http.cookiejar, json, re, time, urllib.parse, urllib.request
from pathlib import Path
o=Path("analysis/crime/probe"); B="https://www.ucr.pa.gov/paucrspublic/"
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders=[("User-Agent","create-if crime-scores (createifrealestate)")]
log=open(o/"log4.txt","w")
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

s=b.decode("utf-8","replace"); src=re.search(r'id="frmReport" src=(\S+)',s).group(1).replace("&amp;","&").split("PAUCRSPublic//",1)[1]
B="https://www.ucr.pa.gov/PAUCRSPublic/"
f=go(src); (o/"frame.html").write_bytes(f); F=f.decode("utf-8","replace")
hid=dict(re.findall(r'<input type="hidden" name="([^"]+)"[^>]*? value="([^"]*)"',F))
import html
hid={k:html.unescape(v) for k,v in hid.items()}
print({k:v[:80] for k,v in hid.items()},file=log)
print(re.findall(r'"ExportUrlBase":"([^"]+)"',F),re.findall(r'__doPostBack\([^)]*\)',F)[:10],file=log)
ex=re.findall(r'"ExportUrlBase":"([^"]+)"',F)
if ex:
    u=json.loads('"'+ex[0]+'"'); print(u,file=log)
    B="https://www.ucr.pa.gov"
    for fmt in ("CSV","XML","EXCELOPENXML"):
        x=go(u+fmt); (o/("rep."+fmt)).write_bytes(x)
B="https://www.ucr.pa.gov/paucrspublic/"
h=go("Report/AgencyMonthlyTracker"); t=tok(h)
b=go("Report/AgencyMonthlyTracker",{"__RequestVerificationToken":t,"AdminReportYear":"2024","AdminAMTSubmissionType":"NIBRS","AdminAgency":"130"}); (o/"tr2024.html").write_bytes(b)
