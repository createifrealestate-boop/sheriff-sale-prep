import json, sys, gzip, pickle
sys.path.insert(0, "/tmp/new/scripts")
from pathlib import Path
O, N = Path("/tmp/old"), Path("/tmp/new"); out = Path("test_out")
j = lambda p: json.load(open(p))
# sheriff
F = ["address", "zip", "parcels", "portal_parcel", "sqft", "county_sqft", "arv", "arv_source", "county_arv", "county_arv_conf", "rehab_est", "rehab_level", "mao_flip_30k", "mao_brrrr_0k", "prelim_score", "condition", "assessed_value", "expected_bid", "opening_bid", "flags", "bucket"]
a, b = ({p["sale_id"]: p for p in j(f"/tmp/crm_{w}.json")["properties"]} for w in ("old", "new"))
ch = {k: [{f: x.get(f) for f in F} for x in (a[k], b[k])] for k in b if any(a[k].get(f) != b[k].get(f) for f in F)}
json.dump({"n": len(b), "changed": ch}, open(out / "sheriff.json", "w"), indent=1)
json.dump({p["sale_id"]: p for p in b.values()}, open(out / "sheriff_full.json", "w"))
# listings
import deal_watch as W
import county
from county import split_line1, _SUFX
county.CACHE = N / "cache/county.pkl.gz"; county.XY_CACHE = N / "cache/county_xy.pkl.gz"
C = county.County(county.CACHE)
for hn, s, lat, lng, z in (("1100", "MAPLE", 40.40765, -79.82029, "15145"), ("414", "GRANT", 40.37, -79.85, "15110"), ("521", "GRANT", 40.37, -79.85, "15110"), ("33", "WOOD", 40.6, -79.72, "15065"), ("806", "GALLION", 40.395153, -80.01773, "15226")):
    for k, v in C.ADDR.items():
        q = k.split("|")
        if len(q) == 2 and q[0] == hn and _SUFX.sub("", q[1]) == s:
            print(k, [(i, C.P[i]["zip"], C.P[i]["muni"], C.P[i]["city"], round(C.miles(i, lat, lng) or -1, 2)) for i in v])
K = ["status", "parid", "municipality", "arv", "county_arv_conf", "county_arv_check", "needs_arv", "rehab_level", "mao_flip_30k", "mao_brrrr_0k", "priority_score", "sold_price", "sold_source", "gone_reason", "last_sale_date", "last_sale_price"]
for m in ("onmarket", "onmarket_milwaukee", "onmarket_southbend"):
    a, b = ({x["zpid"]: x for x in j(R / "state" / m / "crm.json")["listings"]} for R in (O, N))
    d = {}
    for z in b:
        c = [f for f in K if a[z].get(f) != b[z].get(f)]
        if c: d[z] = {"address": b[z].get("address"), "city": b[z].get("city"), "zip": b[z].get("zip"), "price": b[z].get("list_price"), "now": b[z]["status"], "diff": {f: [a[z].get(f), b[z].get(f)] for f in c}, "why": b[z].get("rehab_level_why")}
    json.dump(d, open(out / f"{m}.json", "w"), indent=0)
    print(m, len(b), "changed", len(d))
rows = {w: [x for x in j(R / "state/onmarket/crm.json")["listings"]] + j(R / "state/wholesale/crm.json")["listings"] for w, R in (("old", O), ("new", N))}
hits = [{**W.brief(x), "photos": None, "check": x.get("county_arv_check"), "broker_status": x.get("broker_status"), "why": x.get("rehab_level_why"), "note": x.get("county_arv_note")} for x in rows["new"] if W.outstanding(x)]
from collections import Counter
act = Counter((x.get("source") or "on market", x.get("county_arv_conf")) for x in rows["new"] if x.get("status") == "active")
json.dump({"hits": hits, "active_by_conf": {str(k): v for k, v in act.items()}}, open(out / "alerts.json", "w"), indent=1)
json.dump(j(N / "state/wholesale/crm.json")["listings"], open(out / "wholesale.json", "w"), indent=0)
json.dump(j(O / "state/wholesale/crm.json")["listings"], open(out / "wholesale_old.json", "w"), indent=0)
L = j(O / "state/onmarket/listings.json")["listings"]
far, near = [], []
for r in L.values():
    p = C.P.get(r.get("parid"))
    if not p: continue
    d = C.miles(r["parid"], r.get("lat"), r.get("lng"))
    if d is None: print("no point", r["line1"], r["zip"], p["zip"], p["muni"], r["city"]); continue
    (near if p["zip"] == r["zip"] else far).append((round(d, 3), r["line1"], r["city"], r["zip"], p["zip"], p["muni"], r["status"]))
near.sort(); print("same zip", len(near), near[len(near)//2][0], near[int(len(near)*.99)][0], near[-12:])
far.sort(); print("other zip", len(far)); [print("  ", x) for x in far]
