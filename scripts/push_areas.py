"""Send state/areas/ to the CRM (Base44 function ingestAreaInsights): every area row (AreaInsight, upsert by area_key;
areas no longer in the model are removed) and the run summary (AreaInsightRun). Chunks of 90 rows a minute apart
(Base44 allows 140 record writes a minute). Run by .github/workflows/area-insights.yml. Env: CRM_API_KEY."""
import json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = os.environ.get("CRM_AREAS_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestAreaInsights"
key = os.environ.get("CRM_API_KEY", "").strip()
if not key:
    print("::notice::CRM_API_KEY secret not set; skipping the CRM update.")
    sys.exit(0)
rows = json.load(open(ROOT / "state/areas/areas.json"))
summary = json.load(open(ROOT / "state/areas/summary.json"))


def post(body):
    req = urllib.request.Request(URL, data=json.dumps(body, default=str).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"CRM update failed: HTTP {e.code} {e.read()[:500]!r}")


tot = {"created": 0, "updated": 0, "removed": 0}
chunks = [rows[i:i + 90] for i in range(0, len(rows), 90)]
for i, ch in enumerate(chunks):
    last = i == len(chunks) - 1
    if i:
        time.sleep(62)
    res = post({"run_date": summary["run_date"], "areas": ch,
                **({"summary": summary, "keep_keys": [r["area_key"] for r in rows]} if last else {})})
    if not res.get("ok"):
        sys.exit(f"CRM update failed: {res}")
    for k in tot:
        tot[k] += res.get(k) or 0
print("CRM area update:", json.dumps({"sent": len(rows), **tot}))
