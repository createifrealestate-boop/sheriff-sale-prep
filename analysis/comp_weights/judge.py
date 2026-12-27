"""Step 3 verdict on 2026 flip resales (never used for fitting). miss = median |ARV / resale - 1|, lean = median, high = share 10%+ too high.
Two lists: 'page' = the page as it opens (0.5 mi, 6 months), 'wide' = opened to 1 mi, 12 months. Ranges: paired resampling of houses.
Usage: python3 judge.py <v2026.json> <out.json>"""
import json, sys
import numpy as np
V = json.load(open(sys.argv[1])); N = {"today": "today's points", "appr": "18-appraisal points", "new": "new points", "mix": "new + appraisal mix", "new, today's condition x scale": "new, gentler condition"}
out = {}; rng = np.random.default_rng(9)
def show(X, p, t):
    e = {n: np.round([v[p][n] / v["sale"] - 1 for v in X], 9) for n in N}; k = len(X); ix = rng.integers(0, k, (3000, k)); r = {"houses": k}; print(f"\n{p} | {t}: {k} houses")
    for n in N:
        m = np.median(abs(e[n])); h = np.mean(e[n] >= .1); r[n] = {"miss": m, "lean": np.median(e[n]), "high": h}; s = f"  {N[n]:26s} miss {m:.1%} lean {np.median(e[n]):+.1%} high {h:.1%}"
        if n != "today":
            dm = np.median(abs(e[n][ix]), 1) - np.median(abs(e["today"][ix]), 1); dh = (e[n][ix] >= .1).mean(1) - (e["today"][ix] >= .1).mean(1); a, b = np.quantile(dm, [.025, .975]), np.quantile(dh, [.025, .975])
            cl = abs(e[n]) - abs(e["today"]); mv = abs(cl) > 1e-9; r[n] |= {"dmiss": list(a), "dhigh": list(b), "changed": float(mv.mean()), "closer": float((cl[mv] < 0).mean()) if mv.any() else None}
            s += f"  | vs today miss {a[0]*100:+.1f}..{a[1]*100:+.1f} high {b[0]*100:+.1f}..{b[1]*100:+.1f} | ARV changed on {mv.mean():.0%}, closer on {r[n]['closer'] or 0:.0%} of them"
        print(s)
    out[f"{p} | {t}"] = r
for p in ("page", "wide"):
    X = [v for v in V if v[p].get("today")]
    show(X, p, "all"); show([v for v in X if v[p]["n"] > 5], p, "6+ comps to choose from")
    for t, f in (("city", lambda v: v["city"]), ("suburbs", lambda v: not v["city"]), ("under $250k", lambda v: v["sale"] < 250000), ("$250k+", lambda v: v["sale"] >= 250000), ("$100k+", lambda v: v["sale"] >= 100000)): show([v for v in X if f(v)], p, t)
json.dump(out, open(sys.argv[2], "w"), indent=1, default=float)
