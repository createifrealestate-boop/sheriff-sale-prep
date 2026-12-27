"""Step 4 verdict. Settings are fixed from 2025 resales (tune.py), judged on 2026 resales.
miss = median |ARV / resale - 1|, lean = median (ARV / resale - 1), high = share 10%+ too high.
"cautious" = the version times one factor, chosen on 2025 so that it is 10%+ too high no more often than On Market there.
Usage: python3 analysis/comp_picking/judge.py <bt dir>"""
import json, random, statistics as st, sys
from pathlib import Path
B = Path(sys.argv[1]); S = json.load(open(B / "subs.json")); V = json.load(open(B / "values.json"))
C_, D_, DW = "all|fit|8|near", "flip|fit|8|std", "wide|fit|8|std"
NAMES = {"a": "a) On Market today", "b": "b) Comps page top 5 today", "c": "c) new picking, all sales", "d": "d) new picking, flips (today's labels)", "dw": "d2) new picking, flips (wider labels)", "aw": "a2) On Market, wider labels"}
KEY = {"b": "b", "c": C_, "d": D_, "dw": DW}
H = []
for s, v in zip(S, V):
    assert s["parid"] == v["parid"] and s["when"] == v["when"]
    h = {"yr": s["when"][:4], "sale": s["sale"], "city": s["city"], "set": s["set"], "a": s["om"], "aw": s["om_wide"], "conf": s["om_conf"], "path": s["om_path"], "n": {k: (v[q] or [0, 0])[1] for k, q in KEY.items()}}
    for k, q in KEY.items(): h[k] = v[q][0] if v[q] else None
    for k in ("fit", "clev", "page"):
        for p in ("all", "flip", "wide"): h[f"{p}/{k}"] = (v[f"{p}|{k}|8|{'near' if p == 'all' else 'std'}"] or [None])[0]
    H.append(h)
e = lambda h, k, f=1: h[k] * f / h["sale"] - 1
def stat(X): return {"n": len(X), "miss": st.median(map(abs, X)), "lean": st.median(X), "high": sum(x > .1 for x in X) / len(X)} if X else None
fm = lambda s: f"miss {s['miss']:.1%} lean {s['lean']:+.1%} high {s['high']:.0%} (n {s['n']})"
T, J = [h for h in H if h["yr"] == "2025"], [h for h in H if h["yr"] == "2026"]
fac = {"a": 1}
for k in ("b", "c", "d", "dw", "aw"):
    both = [h for h in T if h["a"] and h[k]]; cap = sum(e(h, "a") > .1 for h in both) / len(both)
    fac[k] = next(f / 100 for f in range(100, 69, -1) if sum(e(h, k, f / 100) > .1 for h in both) / len(both) <= cap)
print("caution factors from 2025", fac)
def boot(X, k, f, base="a", fb=1, N=3000):
    random.seed(5); P = [(e(h, base, fb), e(h, k, f)) for h in X]; dm, dh = [], []
    for _ in range(N):
        s = random.choices(P, k=len(P)); dm.append(st.median(abs(y) for _, y in s) - st.median(abs(x) for x, _ in s)); dh.append(sum((y > .1) - (x > .1) for x, y in s) / len(s))
    dm.sort(); dh.sort(); i, j = int(.025 * N), int(.975 * N); return [dm[i], dm[j]], [dh[i], dh[j]]
out = {"factors": fac}
def show(X, title, keys=("a", "b", "c", "d", "dw")):
    com = [h for h in X if all(h[k] for k in keys)]; r = {"houses": len(X), "common": len(com)}
    print(f"\n== {title}: {len(X)} houses, {len(com)} valued by every version")
    for k in keys:
        s = stat([e(h, k) for h in com]); o = stat([e(h, k) for h in X if h[k]]); none = sum(not h[k] for h in X) / len(X)
        q = stat([e(h, k, fac[k]) for h in com]); r[k] = {"common": s, "own": o, "none": none, "cautious": q}
        ln = f"{NAMES[k]:40s} {fm(s)} | no ARV {none:.0%} | own houses {fm(o)}"
        if k != "a":
            m, hi = boot(com, k, 1); mc, hc = boot(com, k, fac[k]); r[k] |= {"dmiss": m, "dhigh": hi, "dmiss_c": mc, "dhigh_c": hc}
            ln += f"\n{'':8s}vs a: miss {m[0]:+.1%}..{m[1]:+.1%} high {hi[0]:+.0%}..{hi[1]:+.0%} | cautious x{fac[k]:.2f}: {fm(q)} miss {mc[0]:+.1%}..{mc[1]:+.1%} high {hc[0]:+.0%}..{hc[1]:+.0%}"
        print(ln)
    out[title] = r
show(J, "2026 (judge)"); show(T, "2025 (build)")
for t, f in (("under $250k", lambda h: h["sale"] < 250000), ("$250k+", lambda h: h["sale"] >= 250000), ("city", lambda h: h["city"]), ("suburbs", lambda h: not h["city"]), ("today's flip labels", lambda h: h["set"] == "now"), ("$100k+", lambda h: h["sale"] >= 1e5)): show([h for h in J if f(h)], "2026 " + t)
show(J, "2026 with a2", ("a", "aw", "d", "dw"))
print("\n== same pool, different picking (2026): appraiser weights vs Cleveland limits vs the page's own weights")
for p in ("all", "flip", "wide"):
    X = [h for h in J if all(h[f"{p}/{k}"] for k in ("fit", "clev", "page"))]
    for k in ("fit", "clev", "page"): print(f"{p:5s}{k:5s}", fm(stat([e(h, f'{p}/{k}') for h in X])), "" if k == "page" else "vs page's weights: miss {:+.1%}..{:+.1%} high {:+.0%}..{:+.0%}".format(*sum(boot(X, f"{p}/{k}", 1, f"{p}/page"), [])))
    out[f"pool {p}"] = {k: stat([e(h, f"{p}/{k}") for h in X]) for k in ("fit", "clev", "page")}
print("\n== confidence: comps found by d2 (2026)")
for lo, hi in ((1, 2), (3, 4), (5, 7), (8, 8)):
    X = [h for h in J if h["dw"] and lo <= h["n"]["dw"] <= hi]; print(lo, hi, fm(stat([e(h, "dw") for h in X])))
print("\n== where a and d2 disagree (2026)")
for t, f in (("d2 10%+ lower", lambda r: r < .9), ("within 10%", lambda r: .9 <= r <= 1.1), ("d2 10%+ higher", lambda r: r > 1.1)):
    X = [h for h in J if h["a"] and h["dw"] and f(h["dw"] / h["a"])]; print(t, "a:", fm(stat([e(h, "a") for h in X])), "| d2:", fm(stat([e(h, "dw") for h in X])))
json.dump(out, open(Path(__file__).with_name("step4.json"), "w"), indent=1)
