"""Step 4 input: every sale row the Comps page would hold (scripts/comps.py's own row builder, 48 months), the flip-resale
houses to value, and the On Market ARV for each as of the day before its resale. Writes to <out dir>; not committed.
Usage: python3 analysis/comp_picking/export.py <label cache dir> <out dir>"""
import datetime as dt, json, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
import comps
from county import County
from scipy.spatial import cKDTree
L, O = Path(sys.argv[1]), Path(sys.argv[2]); O.mkdir(parents=True, exist_ok=True)
C, W = County(), County(L / "B.pkl.gz")
FACT = {"high": 1.0, "medium": .92, "low": .85}
comps.MONTHS = 48
today = dt.date.today(); rows = comps.county_rows(C, today); print("deeds", len(rows)); print(comps.broker_rows(C, today, rows))
newb = lambda f: (C.P[f["pid"]]["yr"] or 0) >= f["buy_d"].year - 1   # a lot bought, a house built: not a flip
wide = {(f["pid"], f["sale_d"].isoformat()): f for f in W.flips if not newb(f)}; now = {(f["pid"], f["sale_d"].isoformat()): f for f in C.flips}
buys = {(f["pid"], f["buy_d"].isoformat()): f["sale_d"].isoformat() for f in C.flips}
out = []
for r in rows.values():
    if r["status"] != "sold": continue
    raw_date = r["date"]; r["wide"] = (r.get("parid"), raw_date) in wide or (r.get("flip") == "flip_resale" and (not r.get("year") or int(raw_date[:4]) - r["year"] > 2))
    if r.get("flip") == "asis_buy": r["resold"] = buys.get((r["parid"], raw_date))   # masked until that resale has happened
    r["cond_hint"] = comps.desc_hint(r.get("description"))
    r = comps.finish(r)
    if r.get("lat") and r.get("lon"): out.append({k: v for k, v in r.items() if k not in ("photos", "description", "history", "zillow_url", "cb_url", "flip_note")})
# MLS sales with no parcel: district and town from the nearest deed row within 0.1 mi, as the page fills them
K = [r for r in out if r.get("school")]; T = cKDTree([(r["lat"] * 69, r["lon"] * 52.6) for r in K])
for r in out:
    if not r.get("school"):
        d, i = T.query((r["lat"] * 69, r["lon"] * 52.6))
        if d < .1: r["school"], r["muni"] = K[i]["school"], r.get("muni") or K[i]["muni"]
json.dump(out, open(O / "rows.json", "w"), default=str)
subs, seen = [], set()
for src, flips in (("now", C.flips), ("wide", W.flips)):
    for f in flips:
        k = (f["pid"], f["sale_d"])
        p = C.P[f["pid"]]
        if f["sale_d"] < dt.date(2025, 1, 1) or not p["sqft"] or not p["fmv"] or k in seen or newb(f): continue
        seen.add(k)
        h = comps.house(C, f["pid"])
        if not h.get("lat"): continue
        a = C.arv(f["pid"], when=f["sale_d"]); w = W.arv(f["pid"], when=f["sale_d"])   # w: On Market method on the wider flip labels
        subs.append({**{x: v for x, v in h.items() if not x.startswith("_")}, "address": h["_addr"], "when": f["sale_d"].isoformat(), "sale": f["sale"], "set": src, "city": h["muni"] == "Pittsburgh",
            "om_raw": a.get("county_arv"), "om": a["county_arv"] * FACT[a["county_arv_conf"]] if a.get("county_arv") else None, "om_wide": w["county_arv"] * FACT[w["county_arv_conf"]] if w.get("county_arv") else None, "om_conf": a.get("county_arv_conf"), "om_path": a.get("county_arv_method")})
json.dump(subs, open(O / "subs.json", "w"), default=str)
print(len(out), "sold rows;", len(subs), "houses;", sum(s["set"] == "now" for s in subs), "with today's labels; wide flips among rows", sum(r["wide"] for r in out))
