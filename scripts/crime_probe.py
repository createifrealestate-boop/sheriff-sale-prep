"""One-off: monthly tracker, all agencies, three years."""
import sys, json
sys.path.insert(0,"scripts")
import crime_ucr as U
from pathlib import Path
o=Path("state/crime/probe"); log=open(o/"log2.txt","w")
for y in (2024,2025,2026):
  for a in ("-1",):
    try:
        wb=U.export("AgencyMonthlyTracker",{"AdminReportYear":str(y),"AdminAMTSubmissionType":"1","AdminAgency":a,"BeginMonthYear":f"Jan - {y}","AdminEndMonthYear":f"Dec - {y}","AMTReportBy":"Agency","AMTAgencyByReportBy":a,"AMTSubmissionType":"1","reportID":"84"})
        rows=[[c for c in r if c is not None] for ws in wb for r in ws.iter_rows(values_only=True)]
        json.dump(rows,open(o/f"track{y}.json","w"),default=str); print(y,len(rows),file=log,flush=True)
    except Exception as e: print(y,"ERR",repr(e)[:300],file=log,flush=True)
