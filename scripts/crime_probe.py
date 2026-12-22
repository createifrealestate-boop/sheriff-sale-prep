"""One-off: can one report hold several agencies, and how does the monthly tracker answer?"""
import sys, json, time, re, urllib.parse
sys.path.insert(0,"scripts")
import crime_ucr as U
from pathlib import Path
o=Path("state/crime/probe"); o.mkdir(parents=True,exist_ok=True); log=open(o/"log.txt","w")
def dump(n,wb):
    print(n,wb and wb.sheetnames,file=log,flush=True)
    if wb: json.dump([[[c for c in r if c is not None] for r in ws.iter_rows(values_only=True)] for ws in wb],open(o/(n+".json"),"w"),default=str)
base={"IncidentStartDate":"01/01/2024","IncidentEndDate":"12/31/2024","NIBRSReportBy":"Agency","DrillDownReportIDs":"-1","reportID":"20"}
t=time.time()
for n,v in (("comma","130,127"),("repeat",["130","127"])):
    try:
        orig=urllib.parse.urlencode; urllib.parse.urlencode=lambda d,**k: orig(d,doseq=True)
        dump(n,U.export("AgencySummaryReport",{**base,"AgencyByReportBy":v})); print(round(time.time()-t),file=log); t=time.time()
    except Exception as e: print(n,"ERR",e,file=log)
    finally: urllib.parse.urlencode=orig
for n,d in (("trackA",{"AdminReportYear":"2025","AdminAMTSubmissionType":"1","AdminAgency":"130","BeginMonthYear":"Jan - 2025","AdminEndMonthYear":"Dec - 2025","AMTReportBy":"Agency","AMTAgencyByReportBy":"130","AMTSubmissionType":"1","reportID":"84"}),):
    try:
        h=U.go(U.B+"Report/AgencyMonthlyTracker")[0].decode("utf-8","replace"); tok=re.search(r'__RequestVerificationToken" type="hidden" value="([^"]+)',h).group(1)
        b=U.go(U.B+"Report/AgencyMonthlyTracker",{"__RequestVerificationToken":tok,**d})[0]; s=b.decode("utf-8","replace")
        print(n,len(b),re.findall(r'<iframe[^>]*>',s),re.findall(r'(?:validation|error)[^<]{0,150}',s,re.I)[:8],file=log)
        i=s.find('id="reportID"'); print(re.sub(r'\s+',' ',re.sub(r'<script.*?</script>|<[^>]+>',' ',s[i:],flags=re.S))[:3000],file=log)
        dump(n,U.export("AgencyMonthlyTracker",d))
    except Exception as e: print(n,"ERR",e,file=log)
