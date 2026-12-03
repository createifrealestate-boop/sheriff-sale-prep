import sys, json, gzip, pickle, datetime as dt
sys.path.insert(0, "/home/claude/sheriff-sale-prep/scripts")
import pandas as pd
import county as CO, broker_sweep as B
C = CO.County()
L = B.load()
today = "2026-12-03"
rows = []
miss = 0
for pid, r in L.items():
    f = B.facts(r, today)
    par = C.match(r.get("line1") or "", r.get("zip"))
    p = C.P.get(par) if par else None
    if not p: miss += 1
    d = r.get("detail") or {}
    xy = C.XY.get(par) if par else None
    rows.append({**f, "cb_type": r.get("type"), "baths": r.get("baths"), "lat": r.get("lat"), "lng": r.get("lng"),
        "first_seen": r.get("first_seen"), "parid": par,
        **({"muni": p["muni"], "nbname": p["nbname"], "nb": p["nb"], "school": p["school"], "units": p["units"], "use": p["use"],
            "sqft": p["sqft"], "p_beds": p["beds"], "yr": p["yr"], "cond": p["cond"], "grade": p["grade"], "fmv": p["fmv"],
            "homestead": p["homestead"], "p_last_sale": p["last_sale"], "p_last_price": p["last_price"], "lot": p["lot"]} if p else {}),
        "hist_n": len(d.get("history") or []), "prior_sale_date": d.get("last_sale_date"), "prior_sale_price": d.get("last_sale_price")})
df = pd.DataFrame(rows)
df.to_pickle("listings.pkl")
print(len(df), "matched", df.parid.notna().sum(), "missing", miss)
print(df.status.value_counts().head(8))
print(df[df.parid.notna()].use.value_counts())
