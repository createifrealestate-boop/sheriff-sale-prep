"""Send state/schools/scores.json to the CRM (Base44 function ingestSchoolScores -> SchoolDistrictRanking).
Run by .github/workflows/school-scores.yml. Env: CRM_API_KEY."""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestSchoolScores"
key = os.environ.get("CRM_API_KEY", "").strip()
if not key:
    sys.exit("CRM_API_KEY secret not set")
d = json.load(open(ROOT / "state/schools/scores.json"))
rows = [{"name": r["name"], "score": r["score"], "notes": " ".join(filter(None, [d["source"] + ".", r["notes"]]))} for r in d["rows"] if r["in_crm"]]
req = urllib.request.Request(URL, data=json.dumps({"rows": rows}).encode(), method="POST",
                             headers={"content-type": "application/json", "x-api-key": key})
try:
    with urllib.request.urlopen(req, timeout=300) as r:
        res = json.loads(r.read() or b"{}")
except urllib.error.HTTPError as e:
    sys.exit(f"CRM update failed: HTTP {e.code} {e.read()[:500]!r}")
if not res.get("ok") or res.get("unknown"):
    sys.exit(f"CRM update problem: {res}")
print("CRM school scores:", json.dumps({"sent": len(rows), **res}))
