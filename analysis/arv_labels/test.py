"""Backtest: the live county ARV (now) against better sale labels (A, B, C; see build.py), every version on the SAME houses.
Each flip resold since 2025 is valued as of the day before its resale, from earlier sales only, own sales never used, with the
On-Market confidence factors (1 / 0.92 / 0.85). Usage: python3 analysis/arv_labels/test.py <cache dir>"""
import datetime as dt, json, random, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
from county import County
D = Path(sys.argv[1]); FACT = {"high": 1.0, "medium": .92, "low": .85}
CS = {v: County(D / f"{v}.pkl.gz") for v in ("now", "A", "B", "C")}
CS["now"].size_exp and print({v: (len(c.flips), c.size_exp) for v, c in CS.items()})
# MLS sold prices (last ~6 months) by parcel, to confirm that a new flip was a real market sale
mls = defaultdict(list)
for l in open(R / "state/broker_sweep/listings.jsonl"):
    r = json.loads(l)
    if r.get("sold_price"):
        pid = CS["now"].match(r["line1"], str(r["zip"])[:5])
        if pid: mls[pid].append(r["sold_price"])
key = lambda f: (f["pid"], f["sale_d"])
ok = lambda f: CS["now"].P[f["pid"]]["sqft"] and CS["now"].P[f["pid"]]["fmv"] and f["sale_d"] >= dt.date(2025, 1, 1)
old = {key(f): f for f in CS["now"].flips if ok(f)}
new = {key(f): f for f in CS["B"].flips if ok(f) and key(f) not in old}
conf = lambda f: any(abs(p - f["sale"]) <= .02 * f["sale"] for p in mls.get(f["pid"], []))
rec = [f for f in new.values() if dt.date(2026, 7, 1) <= f["sale_d"] <= dt.date(2026, 11, 15)]
rec_old = [f for f in old.values() if dt.date(2026, 7, 1) <= f["sale_d"] <= dt.date(2026, 11, 15)]
print(f"MLS-confirmed, resold Jul-mid Nov 2026: today's flips {sum(map(conf, rec_old))}/{len(rec_old)}, new flips {sum(map(conf, rec))}/{len(rec)}")
SETS = {"flips we already use": list(old.values()), "flips we miss": list(new.values()), "all, MLS-confirmed": [f for f in [*old.values(), *new.values()] if conf(f)]}
val = {}
for v, C in CS.items():
    for f in {**old, **new}.values():
        a = C.arv(f["pid"], when=f["sale_d"])
        if a.get("county_arv"):
            val[v, key(f)] = (a["county_arv"], a["county_arv_conf"], a["county_arv_method"], a.get("county_arv_radius_mi"), a.get("county_arv_comps"))
def stat(e):
    a = [abs(x) for x in e]
    return {"n": len(e), "miss": st.median(a), "bias": st.median(e), "within10": sum(x <= .1 for x in a) / len(a), "over10": sum(x > .1 for x in e) / len(e), "over20": sum(x > .2 for x in e) / len(e), "under10": sum(x < -.1 for x in e) / len(e)}
fmt = lambda s: f"n {s['n']:4d}  miss {s['miss']:.1%}  lean {s['bias']:+.1%}  within10 {s['within10']:.0%}  over10 {s['over10']:.0%}  over20 {s['over20']:.0%}  under10 {s['under10']:.0%}"
out = {}
def err(v, f, fact=FACT):
    x = val.get((v, key(f)))
    return None if not x else x[0] * fact[x[1]] / f["sale"] - 1
for name, fs in SETS.items():
    both = [f for f in fs if all((v, key(f)) in val for v in CS)]
    print(f"\n== {name}: {len(fs)} houses, valued by every version {len(both)}")
    for v in CS:
        cov = sum((v, key(f)) in val for f in fs) / len(fs)
        s = stat([err(v, f) for f in both]); w = stat([err(v, f, {"high": 1, "medium": 1, "low": 1}) for f in both])
        cc = Counter(val[v, key(f)][1] for f in both)
        out[f"{name}|{v}"] = {**s, "coverage": cov, "raw": w, "conf": dict(cc)}
        print(f"{v:4s} cover {cov:.0%} {fmt(s)} | raw miss {w['miss']:.1%} lean {w['bias']:+.1%} | {dict(cc)}")
    random.seed(1)
    pairs = [(abs(err("now", f)), abs(err("B", f))) for f in both]
    dif = []
    for _ in range(2000):
        s = random.choices(pairs, k=len(pairs)); dif.append(st.median(b for _, b in s) - st.median(a for a, _ in s))
    dif.sort(); print(f"B minus now, median miss: 95% range {dif[50]:+.1%} to {dif[1949]:+.1%}")
allf = [f for f in {**old, **new}.values() if all((v, key(f)) in val for v in CS)]
for title, g in (("resale price", lambda f: "<100k" if f["sale"] < 1e5 else "100-200k" if f["sale"] < 2e5 else "200-300k" if f["sale"] < 3e5 else "300k+"),
                 ("confidence in B", lambda f: val["B", key(f)][1]), ("resale year-half", lambda f: f"{f['sale_d'].year}H{(f['sale_d'].month > 6) + 1}")):
    print(f"\n-- by {title}")
    G = defaultdict(list)
    for f in allf: G[g(f)].append(f)
    for k in sorted(G):
        for v in ("now", "B"): print(f"{k:9s} {v:4s} {fmt(stat([err(v, f) for f in G[k]]))}"); out[f"{title}:{k}|{v}"] = stat([err(v, f) for f in G[k]])
# the sheriff-sale houses judged by their real resale
rows = [r for r in json.load(open(R / "state/sheriff_results/rows.json"))["rows"] if r.get("redone")]
print("\n-- sheriff houses resold at 1.4x+")
for v, C in CS.items():
    e = []
    for r in rows:
        a = C.arv(r["parid"], when=dt.date.fromisoformat(r["sale_date"]))
        if a.get("county_arv"): e.append(a["county_arv"] * FACT[a["county_arv_conf"]] / r["resale_price"] - 1)
    print(v, fmt(stat(e))); out[f"sheriff|{v}"] = stat(e)
json.dump(out, open(R / "analysis/arv_labels/results.json", "w"), indent=1)
