"""One-off: list the public PCCD crime extracts and look at the report form's data calls."""
import http.cookiejar, json, re, time, urllib.parse, urllib.request
from pathlib import Path
o=Path("analysis/crime/probe"); o.mkdir(parents=True,exist_ok=True); B="https://www.ucr.pa.gov/paucrspublic/"
op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
op.addheaders=[("User-Agent","create-if crime-scores (createifrealestate)"),("X-Requested-With","XMLHttpRequest")]
log=open(o/"log2.txt","w")
def go(u,data=None,rng=None,n=None):
    time.sleep(2)
    r=urllib.request.Request(B+u,data=urllib.parse.urlencode(data).encode() if data is not None else None)
    if rng: r.add_header("Range",rng)
    try:
        with op.open(r,timeout=120) as f: b=f.read(n) if n else f.read(); print(u[:150],f.status,dict(f.headers).get("Content-Type"),dict(f.headers).get("Content-Length"),dict(f.headers).get("Content-Disposition"),len(b),file=log,flush=True); return b
    except Exception as e: print(u[:150],"ERR",e,file=log,flush=True); return b""
tok=lambda h:re.search(r'__RequestVerificationToken" type="hidden" value="([^"]+)',h.decode("utf-8","replace")).group(1)
h=go("ExtractFile/ListPCCDExtractFiles"); t=tok(h)
opts=re.findall(r'<option[^>]*value="([^"]*)"[^>]*>([^<]*)',h.decode("utf-8","replace")); print(opts,file=log)
q="ExtractFile/ListCustomExtractFilesPaging?jtStartIndex=0&jtPageSize=100&jtSorting=ExtractFileID%20DESC&MonthOfSubmission=-1&YearOfSubmission=-1&FileType=-1&User=undefined&ExtractFromDate=&ExtractToDate="
b=go(q,{"__RequestVerificationToken":t}); (o/"extract_list.json").write_bytes(b)
try:
    rec=json.loads(b).get("Records") or []
    for x in rec[:4]: go("ExtractFile/ExtractFile?ExtractFileID=%s"%x["ExtractFileID"],n=2000)
except Exception as e: print("parse",e,file=log)
h=go("Report/AgencySummaryReport"); t=tok(h)
for s in ("AppScripts/Reports/ReportValidationHelper.js",): (o/"helper.js").write_bytes(go(s))
print(sorted(set(re.findall(r'src="?([^" >]*(?:Report|Load)[^" >]*\.js[^" >]*)',h.decode("utf-8","replace")))),file=log)
