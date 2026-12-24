"""Buy-box accuracy and the effect on today's Pittsburgh listings (reads only, writes nothing live). Usage: live.py <cache dir>"""
import datetime as dt, json, statistics as st, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
from county import County
import onmarket_update as O
D = Path(sys.argv[1]); F0 = {"high": 1.0, "medium": .92, "low": .85}; F1 = {"high": .93, "medium": .90, "low": .90}
N, B = County(D / "now.pkl.gz"), County(D / "B.pkl.gz")
T = {}
for c in (N, B):
    for f in c.flips:
        if f["sale_d"].year >= 2025 and N.P[f["pid"]]["sqft"] and N.P[f["pid"]]["fmv"]: T[f["pid"], f["sale_d"]] = f
def S(x): return f"n {len(x)} miss {st.median(abs(v - 1) for v in x):.1%} lean {st.median(x) - 1:+.1%} over10 {sum(v > 1.1 for v in x) / len(x):.0%} over20 {sum(v > 1.2 for v in x) / len(x):.0%}"
rows = []
for f in T.values():
    a, b = N.arv(f["pid"], when=f["sale_d"]), B.arv(f["pid"], when=f["sale_d"])
    if a.get("county_arv") and b.get("county_arv"): rows.append((f, a, b))
box = [r for r in rows if 40000 <= r[0]["buy"] <= 200000]
print("bought at $40-200k, resold 2025+"); fv = lambda x, F: x["county_arv"] * F[x["county_arv_conf"]]
for nm, q in (("all", box), ("2026 only", [r for r in box if r[0]["sale_d"].year == 2026]), ("our ARV under $150k", [r for r in box if fv(r[1], F0) < 150000]), ("our ARV $150-250k", [r for r in box if 150000 <= fv(r[1], F0) < 250000]), ("our ARV $250k+", [r for r in box if fv(r[1], F0) >= 250000])):
    print(" ", nm); print("    today        ", S([fv(a, F0) / f["sale"] for f, a, b in q])); print("    new labels   ", S([fv(b, F0) / f["sale"] for f, a, b in q])); print("    new + caution", S([fv(b, F1) / f["sale"] for f, a, b in q]))
L = json.load(open(R / "state/onmarket/listings.json"))["listings"]
rp = R / "state/onmarket/rents.json"; rents = json.load(open(rp)) if rp.exists() else {}
rents = rents.get("rents", rents)
act = [r for r in L.values() if r.get("status") == "active"]
def run(C, F):
    O.CFG["arv"]["medium_conf_factor"], O.CFG["arv"]["low_conf_factor"] = F["medium"], F["low"]
    orig = C.arv
    if F["high"] != 1:
        def arv(*a, **k):
            x = orig(*a, **k)
            if x.get("county_arv") and x["county_arv_conf"] == "high": x["county_arv"] = round(x["county_arv"] * F["high"], -2)
            return x
        C.arv = arv
    out = {r["zpid"]: O.score_listing(dict(r), C, rents) for r in act}; C.arv = orig; return out
V = {"today": run(N, F0), "new labels": run(B, F0), "new + caution": run(B, F1)}
price = {r["zpid"]: r["price"] for r in act}
def mx(o): return max(o.get("mao_flip_30k") or -9e9, o.get("mao_brrrr_0k") if o.get("mao_brrrr_0k") is not None else -9e9)
base = V["today"]
for nm, o in V.items():
    s = [k for k in o if o[k].get("arv") and price[k] >= 40000]
    both = [k for k in s if base[k].get("arv")]
    ch = [o[k]["arv"] / base[k]["arv"] - 1 for k in both]
    print(f"{nm:14s} valued {len(s)} | ARV vs today median {st.median(ch):+.1%}, moved 10%+ on {sum(abs(x) > .1 for x in ch) / len(ch):.0%} | max offer 90%+ of asking {sum(mx(o[k]) >= .9 * price[k] for k in s)} | 'flips work here' {sum(bool(o[k].get('flips_work')) for k in s)} | priority 55+ {sum((o[k].get('priority_score') or 0) >= 55 for k in s)} | conf", {c: sum(o[k]["county_arv_conf"] == c for k in s) for c in ("high", "medium", "low")})
for nm in ("new labels", "new + caution"):
    a = {k for k in V[nm] if price[k] >= 4e4 and V[nm][k].get("arv") and mx(V[nm][k]) >= .9 * price[k]}
    b = {k for k in base if price[k] >= 4e4 and base[k].get("arv") and mx(base[k]) >= .9 * price[k]}
    print(nm, "new at 90%+:", [(L[k]["line1"], price[k], base[k].get("arv"), V[nm][k]["arv"], V[nm][k]["county_arv_conf"]) for k in list(a - b)[:15]], "| dropped:", [L[k]["line1"] for k in b - a])
print("area flip rate, median:", {n: round(st.median(v["rate"] for v in C.area.values() if v["n"] >= 30), 3) for n, C in (("today", N), ("new", B))})
print("\nwhen they disagree by 10%+ (new + caution vs today)")
import random
for nm, cond in (("new higher", lambda x: x > .1), ("new lower", lambda x: x < -.1), ("either", lambda x: abs(x) > .1), ("within 10%", lambda x: abs(x) <= .1)):
    for lab, src in (("all", rows), ("bought $40-200k", box)):
        q = [(fv(a, F0) / f["sale"], fv(b, F1) / f["sale"]) for f, a, b in src if cond(fv(b, F1) / fv(a, F0) - 1)]
        w = sum(abs(y - 1) < abs(x - 1) for x, y in q)
        print(f"  {nm:11s} {lab:16s} n {len(q)} new closer {w / len(q):.0%} | today {S([x for x, _ in q])} | new {S([y for _, y in q])}")
W = ["107 Maryland", "128 Dinsmore", "7701 Saltsburg", "2067 Kendon", "318 Dunbar", "612 Fremont", "674 Reed", "630 Watt", "132 E Eugene"]
for k in base:
    if any(w in L[k]["line1"] for w in W):
        a, b = base[k], V["new + caution"][k]
        print(L[k]["line1"], price[k], "| ARV", a.get("arv"), a.get("county_arv_conf"), "->", b.get("arv"), b.get("county_arv_conf"), "| max", round(mx(a)), "->", round(mx(b)), "|", (b.get("county_arv_note") or "")[:150])
