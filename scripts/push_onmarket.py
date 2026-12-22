"""Send state/onmarket/crm.json to the CRM's On-Market page (Base44 function ingestMarketListings).
Only listings that changed since the last successful push are sent (state/onmarket/pushed.json keeps a hash per
listing), in chunks of 120 a minute apart (Base44 allows 140 record updates a minute), plus the full list of listing ids so the CRM can retire ones that dropped off.
Run by .github/workflows/onmarket.yml. Env: CRM_API_KEY. Usage: python3 scripts/push_onmarket.py [--all] [--scope wholesale]
--scope wholesale: send state/wholesale/crm.json (MarketListing rows with source "wholesale"); keep_zpids then only
retires wholesale rows, and an On-Market push only retires On-Market rows (ingestMarketListings scope)."""
import hashlib, json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402

SCOPE = sys.argv[sys.argv.index("--scope") + 1] if "--scope" in sys.argv else market.M["scope"]
ST = ROOT / "state" / "wholesale" if SCOPE == "wholesale" else market.STATE_DIR
GUARD = {"wholesale": "wholesale scope", "milwaukee": "market scope", "southbend": "southbend scope"}.get(SCOPE)  # the CRM function must know this scope
URL = os.environ.get("CRM_ONMARKET_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestMarketListings"
if SCOPE != "wholesale" and not market.M.get("crm_live", True):
    print(f"::notice::{market.M['label']} is not switched on in the CRM yet (reference/markets.json crm_live); nothing sent")
    sys.exit(0)
key = os.environ.get("CRM_API_KEY", "").strip()
if not key:
    print("::notice::CRM_API_KEY secret not set; skipping the CRM update.")
    sys.exit(0)

payload = json.load(open(ST / "crm.json"))
pushed = {} if "--all" in sys.argv else (json.load(open(ST / "pushed.json")) if (ST / "pushed.json").exists() else {})
h = lambda p: hashlib.sha1(json.dumps(p, sort_keys=True, default=str).encode()).hexdigest()[:16]
changed = [p for p in payload["listings"] if pushed.get(p["zpid"]) != h(p)]
keep = [p["zpid"] for p in payload["listings"]]


def post(body):
    req = urllib.request.Request(URL, data=json.dumps(body, default=str).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        msg = e.read()[:500]
        if e.code == 400 and b"Unknown scope" in msg:  # the city's CRM side is saved but not published yet
            print(f"::warning::the CRM is not ready for {SCOPE} yet (publish it in the Base44 editor); nothing sent")
            sys.exit(0)
        sys.exit(f"CRM update failed: HTTP {e.code} {msg!r}")


if SCOPE not in ("onmarket", "wholesale"):
    # Ask first, sending nothing: a CRM function that doesn't know markets would file these rows under Pittsburgh.
    res = post({"scope": SCOPE, "listings": []})
    if GUARD not in str(res.get("v", "")):
        print(f"::warning::the CRM is not ready for {SCOPE} yet (v={res.get('v')!r}); nothing sent")
        sys.exit(0)

tot = {"created": 0, "updated": 0, "retired": 0}
chunks = [changed[i:i + 120] for i in range(0, len(changed), 120)] or [[]]
for i, ch in enumerate(chunks):
    last = i == len(chunks) - 1
    if i:
        time.sleep(62)
    # wholesale: keep_zpids goes only to a CRM function that knows the scope (an older one would retire every
    # On-Market listing not in the wholesale list), so it is sent in its own call after the version check below
    send_keep = last and not GUARD
    res = post({"scope": SCOPE, "run": payload.get("run"), "listings": ch, **({"keep_zpids": keep} if send_keep else {})})
    if not res.get("ok"):
        sys.exit(f"CRM update failed: {res}")
    for k in tot:
        tot[k] += res.get(k) or 0
    for p in ch:
        pushed[p["zpid"]] = h(p)
    json.dump({z: pushed[z] for z in keep if z in pushed}, open(ST / "pushed.json", "w"), indent=0)
if GUARD:
    if GUARD not in str(res.get("v", "")):
        sys.exit(f"CRM function is older than the {GUARD} (v={res.get('v')!r}); not sending keep_zpids")
    res = post({"scope": SCOPE, "listings": [], "keep_zpids": keep})
    if not res.get("ok"):
        sys.exit(f"CRM update failed: {res}")
    tot["retired"] += res.get("retired") or 0
print(f"CRM {SCOPE} update:", json.dumps({"sent": len(changed), **tot}))
