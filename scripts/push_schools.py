"""Send school district scores to the CRM (Base44 function ingestSchoolScores -> SchoolDistrictRanking). Env: CRM_API_KEY.
  push_schools.py                      Pittsburgh: state/schools/scores.json (.github/workflows/school-scores.yml)
  push_schools.py --market milwaukee   state/schools_milwaukee/scores.json (or southbend; citydata.yml). Only that city's rows
                                       change; each carries its state's scale, since scores don't compare across states.
A city is sent only when "areas" is on in reference/markets.json and the live CRM function knows the city.
--dry-run prints what would be sent."""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestSchoolScores"


def post(body, key):
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg = e.read()[:500]
        if e.code == 400 and body.get("market") and not body["rows"]:
            return {}  # the question below, answered by a CRM function that doesn't know cities
        sys.exit(f"CRM update failed: HTTP {e.code} {msg!r}")


def main():
    mk = sys.argv[sys.argv.index("--market") + 1] if "--market" in sys.argv else "pittsburgh"
    M = json.load(open(ROOT / "reference/markets.json")).get(mk)
    if mk.startswith("_") or not M:
        sys.exit(f"unknown market {mk!r}")
    home = mk == "pittsburgh"
    d = json.load(open(ROOT / "state" / ("schools" if home else f"schools_{mk}") / "scores.json"))
    if home:
        body = {"rows": [{"name": r["name"], "score": r["score"], "notes": " ".join(filter(None, [d["source"] + ".", r["notes"]]))} for r in d["rows"] if r["in_crm"]]}
    else:
        body = {"market": mk, "rows": [{"name": r["name"], "score": r["score"], "scale": d["scale"], "notes": f"{d['source']}; {d['scale']}."} for r in d["rows"]]}
    if "--dry-run" in sys.argv:
        return print(json.dumps(body, indent=1)[:3000])
    if not M["areas"]:
        return print(f"::notice::areas and schools are not switched on for {M['label']} (reference/markets.json); nothing sent")
    key = os.environ.get("CRM_API_KEY", "").strip()
    if not key:
        sys.exit("CRM_API_KEY secret not set")
    if not home and mk not in (post({"market": mk, "rows": []}, key).get("markets") or []):
        return print(f"::warning::the CRM is not ready for {M['label']} schools yet; nothing sent")
    res = post(body, key)
    if not res.get("ok") or res.get("unknown"):
        sys.exit(f"CRM update problem: {res}")
    print("CRM school scores:", json.dumps({"market": mk, "sent": len(body["rows"]), **res}))


if __name__ == "__main__":
    main()
