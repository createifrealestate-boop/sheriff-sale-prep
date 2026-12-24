"""Send Sheriff sale results + the research summary to the CRM (Base44 function ingestSheriffResults -> SheriffResult, SheriffResearch).
Reads state/sheriff_results/rows.json (not committed) and research.json; only rows that changed since the last send go out
(state/sheriff_results/pushed.json holds a hash per row). Env: CRM_API_KEY. Options: --all, --dry-run"""
import hashlib, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

ST = Path(__file__).resolve().parent.parent / "state" / "sheriff_results"
URL = "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestSheriffResults"
VERSION = "2026-12-24"
CHUNK = 300


def post(body, key):
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    for i in range(4):
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            msg = e.read()[:400]
            if e.code in (429, 500, 502, 503, 504) and i < 3:
                time.sleep(30 * (i + 1)); continue
            sys.exit(f"CRM update failed: HTTP {e.code} {msg!r}")


def main():
    d = json.load(open(ST / "rows.json"))
    res = json.load(open(ST / "research.json"))
    sent_p = ST / "pushed.json"
    sent = {} if "--all" in sys.argv or not sent_p.exists() else json.load(open(sent_p))
    h = {r["key"]: hashlib.sha1(json.dumps(r, sort_keys=True).encode()).hexdigest()[:10] for r in d["rows"]}
    rows = [r for r in d["rows"] if sent.get(r["key"]) != h[r["key"]]]
    print(f"{len(rows)} of {len(d['rows'])} rows new or changed")
    if "--dry-run" in sys.argv:
        return
    key = os.environ.get("CRM_API_KEY", "").strip()
    if not key:
        sys.exit("CRM_API_KEY secret not set")
    if post({"ping": True}, key).get("v") != VERSION:
        sys.exit("the CRM function ingestSheriffResults is missing or an older version; nothing sent")
    tot = {"created": 0, "updated": 0, "frozen": 0}
    try:
        for i in range(0, len(rows), CHUNK):
            part = rows[i:i + CHUNK]
            r = post({"rows": part}, key)
            if not r.get("ok"):
                sys.exit(f"CRM update problem: {r}")
            for k in tot:
                tot[k] += r.get(k, 0)
            sent.update({x["key"]: h[x["key"]] for x in part})
            time.sleep(1)
        r = post({"research": {"key": res["latest_sale"], "run_date": res["county_data"], "data": res}}, key)
        if not r.get("ok"):
            sys.exit(f"CRM research update problem: {r}")
    finally:
        sent_p.write_text(json.dumps(dict(sorted(sent.items())), indent=0))
    print("CRM sheriff results:", json.dumps(tot))


if __name__ == "__main__":
    main()
