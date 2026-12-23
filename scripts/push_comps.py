"""Send the comp tool data (state/comps/, from scripts/comps.py) to the CRM: Base44 function ingestComps.

Only rows that changed since the last successful push are sent (state/comps/pushed.json keeps a hash per row key),
plus the keys of rows that left the data, and the adjustment model. Chunks of 400 rows; on a 429 (rate limit) the
script waits and retries, so the first full load (~50k rows) simply takes longer. pushed.json is saved after every
chunk, so a run that runs out of time carries on where it stopped next time.

Then the learning log: finalized comp sets (CompSet) whose subject has sold since (county deed, a real sale) get
their actual resale price and date.

Run by .github/workflows/comps.yml. Env: CRM_API_KEY. Usage: python3 scripts/push_comps.py [--all] [--minutes 240]
"""
import datetime as dt, hashlib, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402
ROOT = Path(__file__).resolve().parent.parent
ST = ROOT / "state" / ("comps" if market.DEFAULT else f"comps_{market.KEY}")
SCOPE = {} if market.DEFAULT else {"market": market.KEY}  # sent with every call: the CRM keeps each city's rows and model apart
URL = os.environ.get("CRM_COMPS_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestComps"
CHUNK = 400
key = os.environ.get("CRM_API_KEY", "").strip()


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


def post(body, tries=8):
    data = json.dumps({**SCOPE, **body}, default=str).encode()
    for i in range(tries):
        req = urllib.request.Request(URL, data=data, method="POST", headers={"content-type": "application/json", "x-api-key": key})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                res = json.loads(r.read() or b"{}")
            if res.get("ok") is False and "rate" in str(res.get("error", "")).lower():
                raise urllib.error.HTTPError(URL, 429, res.get("error"), {}, None)
            return res
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) or (e.code == 500 and i < 2):
                wait = 65 * (i + 1) if e.code == 429 else 20
                print(f"  HTTP {e.code}, waiting {wait}s")
                time.sleep(wait)
                continue
            sys.exit(f"CRM update failed: HTTP {e.code} {e.read()[:500]!r}")
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"  {e}, retrying")
            time.sleep(20)
    sys.exit("CRM update failed: too many retries")


def h(r):
    return hashlib.sha1(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()[:16]


def resales(open_sets):
    """County deeds after each finalized comp set (real sales, $1,000+)."""
    import county
    C = county.County()
    out = []
    for s in open_sets:
        pid = (s.get("parid") or "").replace("-", "").upper()
        try:
            since = dt.date.fromisoformat(s["final_date"][:10])
        except Exception:
            continue
        hit = C.sale_between(pid, since, dt.date.today())
        if hit:
            out.append({"id": s["id"], "resale_price": hit["price"], "resale_date": hit["date"], "resale_type": hit["type"].title()})
    return out


def main():
    if not key:
        print("::notice::CRM_API_KEY secret not set; skipping the CRM update.")
        return
    budget = time.time() + 60 * arg("--minutes", 240)
    if not market.DEFAULT and market.KEY not in (post({}).get("markets") or []):
        # an older live function would write this city's model over Pittsburgh's: send nothing until it answers with the city
        print(f"::warning::the CRM's comps are not ready for {market.KEY} yet (publish in the Base44 editor); nothing sent")
        return
    rows = [json.loads(l) for l in open(ST / "comps.jsonl") if l.strip()]
    model = json.load(open(ST / "model.json"))
    pf = ST / "pushed.json"
    pushed = {} if "--all" in sys.argv or not pf.exists() else json.load(open(pf))
    keys = {r["key"] for r in rows}
    changed = []
    for r in rows:
        r["hash"] = h(r)
        if pushed.get(r["key"]) != r["hash"]:
            changed.append(r)
    gone = [k for k in pushed if k not in keys]
    print(f"comps: {len(rows)} rows, {len(changed)} new or changed, {len(gone)} to remove")
    tot = {"written": 0, "deleted": 0}
    res = post({"run_date": model["run_date"], "model": model, "delete_keys": gone[:5000], "reset": "--all" in sys.argv})
    tot["deleted"] += res.get("deleted") or 0
    for k in gone[:5000]:
        pushed.pop(k, None)
    json.dump(pushed, open(pf, "w"), separators=(",", ":"), sort_keys=True)
    t0, done = time.time(), 0
    for i in range(0, len(changed), CHUNK):
        if time.time() > budget:
            print(f"::warning::time budget used: {len(changed) - i} rows left for the next run")
            break
        ch = changed[i:i + CHUNK]
        res = post({"run_date": model["run_date"], "rows": ch})
        tot["written"] += res.get("written") or 0
        for r in ch:
            pushed[r["key"]] = r["hash"]
        done += len(ch)
        json.dump(pushed, open(pf, "w"), separators=(",", ":"), sort_keys=True)
        if (i // CHUNK) % 10 == 0:
            print(f"  {done}/{len(changed)} rows sent ({(time.time() - t0) / 60:.1f} min)")
    res = post({"open_sets": True})
    sets = res.get("open_sets") or []
    rs = resales(sets) if sets else []
    if rs:
        post({"resales": rs})
    print("CRM comps update:", json.dumps({**tot, "open_sets": len(sets), "resales": len(rs)}))


if __name__ == "__main__":
    main()
