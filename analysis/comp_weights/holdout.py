"""Points fitted on sales to June 2025, used to pick 5 comps for ordinary houses sold July to December 2025: how far apart are the picks?
Also decides whether city/suburb and price bands deserve their own points. Usage: python3 holdout.py <pairs dir> <bt dir> <out.json>"""
import json, sys
import numpy as np, pandas as pd
from fit import *
from points import load_pairs, parts
D = load_pairs(sys.argv[1], sys.argv[2]); O = D[D.sflip == 0].copy(); O["y"] = 100 * np.minimum(O.gap.abs(), 1); tr, te = O[O.when <= "2025-06-30"], O[O.when > "2025-06-30"]
P = lambda Q: {**physical(Q, "split"), **condition(Q, "same")}; CO = ["cs1", "cs2", "reno", "dist"]
def by(g, drop=()):
    p = np.zeros(len(te)); a, b = g(tr), g(te)
    for k in np.unique(a): c = fit(tr[a == k], P(tr[a == k]), B=0)[0]; c[list(drop)] = 0; p[b == k] = pd.DataFrame(P(te[b == k])).astype(float)[c.index].values @ c.values
    return p
ct, pr = (lambda Q: Q.city.values.astype(int)), (lambda Q: (Q.med >= 250000).values.astype(int))
c = fit(tr, parts(tr), B=0)[0]; X = pd.DataFrame(parts(te)).astype(float)[c.index]; nc = c.copy(); nc[[n for n in c.index if n[:3] in ("cs1", "cs2") or n in CO]] = 0
S = {"today": te.bed.abs().clip(upper=3) * 3.5 + (te.fb + .5 * te.hb).abs().clip(upper=3) * 4.5 + (np.exp(te.lsz) - 1).abs().clip(upper=.5) * 3 + te.mi.clip(upper=2) * .5 + .25 * te.school.fillna(0) + .25 * te.muni.fillna(0) - .1 * te.street + te.mo * .05,
     "18 appraisals": 7.5 * te.mi + te.mo + 40 * te.lsz.abs().clip(upper=.7) + 5 * te.bed.abs() + 5 * (te.fb + .5 * te.hb).abs() + 4 * te.age.abs().clip(upper=60) / 10 + 7 * te["style"].fillna(.5) + 20 * te.muni.fillna(.5) + 12 * te.school.fillna(.5),
     "new, no condition": X.values @ nc.values, "new (city/suburb where clear)": X.values @ c.values, "one set": by(lambda Q: np.zeros(len(Q), int)), "city/suburb, all items": by(ct), "price bands": by(pr), "both": by(lambda Q: ct(Q) * 2 + pr(Q))}
top = {n: te.assign(p=np.asarray(p)).sort_values(["s", "p"]).groupby("s").head(5).groupby("s").y.mean() for n, p in S.items()}; T = pd.DataFrame(top); info = te.groupby("s").agg(city=("city", "first"), med=("med", "first"), avg=("y", "mean")); rng = np.random.default_rng(3); out = {}
for t, m in (("all", info.city > -1), ("city", info.city == 1), ("suburbs", info.city == 0), ("under 250k", info.med < 250000), ("250k+", info.med >= 250000)):
    Q = T[m.reindex(T.index)]; ix = rng.integers(0, len(Q), (1500, len(Q))); print(f"\n{t}: {len(Q)} houses, average comp {info.avg[m].mean():.1f}"); out[t] = {"n": len(Q), "average": float(info.avg[m].mean())}
    for n in T:
        d = {b: (Q[n] - Q[b]).values[ix].mean(1) for b in ("today", "one set")}; out[t][n] = {"gap": float(Q[n].mean()), **{b: [float(v) for v in np.quantile(x, [.025, .975])] for b, x in d.items()}}
        print(f"  {n:32s} {Q[n].mean():5.2f}  vs today [{out[t][n]['today'][0]:+.2f} {out[t][n]['today'][1]:+.2f}]  vs one set [{out[t][n]['one set'][0]:+.2f} {out[t][n]['one set'][1]:+.2f}]")
json.dump(out, open(sys.argv[3], "w"), indent=1)
