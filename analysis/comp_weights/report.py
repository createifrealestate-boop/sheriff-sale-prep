"""Step 1 table: each difference, points with 95% range, pairs and houses behind it, city against suburbs, and the same thing measured other ways.
Usage: python3 report.py <pairs dir> <bt dir> <out.json>"""
import json, sys
import numpy as np, pandas as pd
from fit import *
from points import SEP, build, cond_parts, load_pairs, parts
D = load_pairs(sys.argv[1], sys.argv[2]); T, (O, c, cb, X), (R, k, kb, K) = build(D, B=400)
def tot(c, s):
    g = lambda n: c[n + s] if n + s in c else c[n]
    h = lambda n, x: sum(g(f"{n}{i}") * max(0, min(x, b) - a) for i, (a, b) in enumerate(zip(KN[n][:-1], KN[n][1:])))
    o = {"1 bed": g("bed1"), "2 beds": g("bed1") + g("bed2"), "1 full bath": g("fb1"), "2 full baths": g("fb1") + g("fb2"), "1 half bath": g("hb1"), "2 half baths": g("hb1") + g("hb2"),
         **{f"size {int(x*100)}%": h("size", x) for x in (.1, .2, .3, .5)}, **{f"{x} mi": h("mi", x) for x in (.25, .5, .75, 1, 1.5, 2)}, **{f"{x} months": h("mo", x) for x in (3, 6, 12, 24)}, **{f"{x} years older/newer": h("age", x) for x in (10, 20, 30, 40, 60, 80)},
         "other style": c["style"], "same street": -c["street"], "county condition 1 apart": g("cs1"), "county condition 2 apart": g("cs1") + g("cs2")}
    o |= {"outside the city": c["out_c"]} if s == "_c" else {"other town": c["muni_s"], "other school district (on top of town)": c["school_s"]}
    return pd.Series(o)
a = {"bed": O.bed.abs(), "fb": O.fb.abs(), "hb": O.hb.abs(), "sz": np.exp(O.lsz.abs()) - 1, "age": O.age.abs()}
CNT = {"1 bed": a["bed"] == 1, "2 beds": a["bed"] == 2, "1 full bath": a["fb"] == 1, "2 full baths": a["fb"] == 2, "1 half bath": a["hb"] == 1, "2 half baths": a["hb"] == 2,
       **{f"size {int(x*100)}%": (a["sz"] > x - .05) & (a["sz"] <= x + .05) for x in (.1, .2, .3, .5)}, **{f"{x} mi": (O.mi > x - .125) & (O.mi <= x + .125) for x in (.25, .5, .75, 1, 1.5, 2)}, **{f"{x} months": (O.mo > x - 1.5) & (O.mo <= x + 1.5) for x in (3, 6, 12, 24)},
       **{f"{x} years older/newer": (a["age"] > x - 5) & (a["age"] <= x + 5) for x in (10, 20, 30, 40, 60, 80)}, "other style": O["style"] == 1, "same street": O.street == 1, "county condition 1 apart": O.cstep.abs() == 1, "county condition 2 apart": O.cstep.abs() >= 2,
       "outside the city": (O.muni == 1) | (O.school == 1), "other town": (O.muni == 1) & (O.school == 0), "other school district (on top of town)": O.school == 1}
out = {"pairs": len(O), "houses": int(O.s.nunique()), "city pairs": int((O.city == 1).sum()), "city houses": int(O.s[O.city == 1].nunique()), "average gap": float(np.minimum(O.gap.abs(), 1).mean() * 100), "table": {}, "cond": {}}
# the same thing measured other ways (both areas in one set): only close matches; gaps over 50% cut off; sales of $100k+; renovated houses with the typical shortfall taken out
def alt(Q, y=None): return fit(Q, {**physical(Q, "split"), **condition(Q, "same")}, B=0, y=y)[0]
sim = O[(O.bed.abs() <= 1) & (O.fb.abs() <= 1) & (O.lsz.abs() <= .27) & (O.mi <= 2)]
R0 = R[R.cflip <= 1].copy(); med = R0.gap.groupby(R0.cflip).transform("median"); ALT = {"close matches only": alt(sim), "gaps cut at 50%": alt(O, 100 * np.minimum(O.gap.abs(), .5)), "$100k+": alt(O[O.sprice >= 1e5]), "renovated houses": alt(R0, 100 * np.minimum((R0.gap - med).abs(), 1)), "one set": alt(O)}
def t1(c): c = c.copy(); c["out_c"] = c["muni"]; c["muni_s"] = c["muni"]; c["school_s"] = c["school"]; return tot(c, "_s")
AL = {n: t1(v) for n, v in ALT.items()}
print(f"{'':40s} {'suburbs':>22s} {'pairs':>9s} {'houses':>7s} {'city':>22s} {'pairs':>8s} {'houses':>7s}   " + "  ".join(ALT))
E = {}
for s, w in (("_s", O.city == 0), ("_c", O.city == 1)):
    e = tot(c, s); b = pd.DataFrame([tot(r, s) for _, r in cb.iterrows()]); E[s] = {n: (float(e[n]), float(np.quantile(b[n], .025)), float(np.quantile(b[n], .975)), int((CNT[n] & w).sum()), int(O.s[CNT[n] & w].nunique())) for n in e.index}
for n in dict.fromkeys([*E["_s"], *E["_c"]]):
    f = lambda z: f"{z[0]:5.1f} [{z[1]:5.1f} {z[2]:5.1f}]" if z else ""; q, r = E["_s"].get(n), E["_c"].get(n)
    out["table"][n] = {"suburbs": q, "city": r, "other ways": {m: round(float(v[n]), 1) for m, v in AL.items() if n in v}}
    print(f"{n:40s} {f(q):>22s} {q[3] if q else '':>9} {q[4] if q else '':>7} {f(r):>22s} {r[3] if r else '':>8} {r[4] if r else '':>7}   " + "  ".join(f"{v[n]:.1f}" if n in v else "-" for v in AL.values()))
print("\nrenovated houses", R.s.nunique(), "pairs", len(R)); u = (R.cflip == 0)
C2 = {"no label (against a flip resale)": ("reno", u), "as-is buy, on top": ("dist", R.cflip >= 2), "county Fair, on top": ("fair", (R.ccond == 3) & (R.cflip < 2)), "county Poor or worse, on top": ("poor", (R.ccond <= 2) & (R.ccond >= 0) & (R.cflip < 2)), "county Good or better, on top": ("good", R.ccond >= 5), "price vs assessed, top quarter (saves)": ("g_hi", (R.guess == 1) & u), "price vs assessed, bottom quarter": ("g_lo", (R.guess == -1) & u)}
for n, (q, m) in C2.items():
    out["cond"][n] = (float(k[q]), float(kb[q].quantile(.025)), float(kb[q].quantile(.975)), int(m.sum()), int(R.s[m].nunique())); print(f"  {n:42s} {k[q]:5.1f} [{kb[q].quantile(.025):5.1f} {kb[q].quantile(.975):5.1f}]  pairs {int(m.sum())} houses {R.s[m].nunique()}")
print("  flip resale comps:", int((R.cflip == 1).sum()), "pairs,", R.s[R.cflip == 1].nunique(), "houses")
P = build(D, B=100, poor=True); print("big adjustments (over 15%), with the rest refitted:", P[1][1]["poorm"], list(P[1][2]["poorm"].quantile([.025, .975])), "renovated", P[2][1]["poorm"], "bath then", P[1][1]["fb1_s"], "pairs", int(O.poor.sum())); out["poor"] = [float(P[1][1]["poorm"]), *map(float, P[1][2]["poorm"].quantile([.025, .975])), int(O.poor.sum())]
# which way the leftover points: a comp with MORE of something, after the page's adjustments, still reads this much higher (+) or lower
SG = {"one more bed": O.bed, "one more full bath": O.fb, "one more half bath": O.hb, "10% bigger": O.lsz / np.log(1.1), "10 years newer": O.age.clip(-80, 80) / 10, "county condition one step better": O.cstep.fillna(0), "flip resale": O.cflip == 1, "as-is buy": O.cflip >= 2, "a month older": O.mo}
e, eb, _ = fit(O, {"s_" + a: b for a, b in SG.items()}, B=200, y=100 * O.gap.clip(-1, 1)); out["lean"] = {a: [float(e["s_" + a]), *map(float, eb["s_" + a].quantile([.025, .975]))] for a in SG}; print({a: [round(x, 1) for x in v] for a, v in out["lean"].items()})
json.dump(out, open(sys.argv[3], "w"), indent=1)
