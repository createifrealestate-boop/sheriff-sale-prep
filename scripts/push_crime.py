"""Send state/crime/scores.json to the CRM (Base44 function ingestCrimeScores -> NeighborhoodCrimeRanking).
Suburbs with no score that the CRM doesn't have yet are left out. Run by .github/workflows/crime-scores.yml. Env: CRM_API_KEY."""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestCrimeScores"
key = os.environ.get("CRM_API_KEY", "").strip()
if not key:
    sys.exit("CRM_API_KEY secret not set")
rows = json.load(open(ROOT / "state/crime/scores.json"))["rows"]
rows = [{k: r.get(k) for k in ("name", "location_type", "score", "rank", "estimated", "source", "notes")}
        for r in rows if r["score"] is not None or r.get("in_crm", True)]
req = urllib.request.Request(URL, data=json.dumps({"rows": rows}).encode(), method="POST",
                             headers={"content-type": "application/json", "x-api-key": key})
try:
    with urllib.request.urlopen(req, timeout=300) as r:
        res = json.loads(r.read() or b"{}")
except urllib.error.HTTPError as e:
    sys.exit(f"CRM update failed: HTTP {e.code} {e.read()[:500]!r}")
if not res.get("ok"):
    sys.exit(f"CRM update failed: {res}")
print("CRM safety scores:", json.dumps({"sent": len(rows), **res}))
