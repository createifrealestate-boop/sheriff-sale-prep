"""Step 2 and 3: Pittsburgh picked vs skipped sales, a readable pick score, and whether picks lean cheap.
For each appraisal of an existing home: every real county sale (same number of units) in the 24 months before the value
date within 3 miles; which did the appraiser use? Conditional logit (one appraisal = one choice set), small ridge."""
import datetime as dt, json, math, random, statistics as st, sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, str(Path(__file__).resolve().parent))
from load import R, county, pgh
from area_lookup import muni_name
from comps import sale_type
OFF = False   # off-market deeds are not offered: no appraiser used one (0 of 63)
F = ["mile", "month", "size", "bed", "bath", "age", "style", "muni", "school"]
def feats(s, c, d, m):
    lab = lambda a, b: 0.0 if a and b and a == b else 1.0 if a and b else .5
    return [min(d, 3), m, min(abs(math.log(c["sqft"] / s["sqft"])), .7), min(abs((c["beds"] or 3) - (s["beds"] or 3)), 3), min(abs(c["baths"] - s["baths"]), 3),
            min(abs((c["yr"] or 1950) - (s["yr"] or 1950)), 60) / 10, lab(s["style"], c["style"]), lab(muni_name(s["muni"]), muni_name(c["muni"])), lab(s["school"], c["school"])]
def sets(C, pg, new=False):
    g = defaultdict(list)
    for x in pg: g[x["id"]].append(x)
    out = []
    for i, xs in g.items():
        x0 = xs[0]
        if not x0["spid"] or (x0["scond"] == "C1") != new: continue
        s = dict(C.P[x0["spid"]]); s["sqft"] = x0["ssf"] or s["sqft"]
        if x0["spid"] not in C.XY or not s["sqft"]: continue
        la, lo = C.XY[x0["spid"]]; when = x0["vdate"]
        picked = {(x["cpid"], x["cdate"]) for x in xs if x["cpid"] and x["cdate"] <= when + dt.timedelta(days=45)}
        cand = []
        for pid, d, price, desc in C.S:
            if not (when - dt.timedelta(days=732) <= d <= when + dt.timedelta(days=45)): continue
            pick = (pid, d) in picked
            if d > when and not pick: continue
            if pid == x0["spid"] and not pick: continue
            c = C.P[pid]; xy = C.XY.get(pid)
            if not xy or not c["sqft"] or c["units"] != s["units"]: continue
            mi = math.hypot((xy[0] - la) * 69, (xy[1] - lo) * 52.6)
            if not pick and (mi > 3 or (not OFF and desc.startswith('TIME ON')) or sale_type(desc) not in ("valid", "unverified") or price < 20000 or not .5 <= c["sqft"] / s["sqft"] <= 2): continue
            cand.append({"pid": pid, "price": price, "ppsf": price / c["sqft"], "pick": pick, "mi": mi, "mo": max(0, (when - d).days / 30.44), "desc": desc,
                         "f": feats(s, c, mi, max(0, (when - d).days / 30.44)), "off": desc.startswith("TIME ON"), "cond": c["cond"], "sf": c["sqft"]})
        k = sum(c["pick"] for c in cand)
        out.append({"id": i, "purpose": x0["purpose"], "appraiser": x0["appraiser"], "cand": cand, "k": k, "n": len(xs), "value": x0["value"], "s": s})
    return out
def fit(S, cols, lam=.02, X=None):
    D = []
    for a in S:
        M = np.array([[c["f"][j] for j in cols] if X is None else X(c) for c in a["cand"]], float); y = np.array([c["pick"] for c in a["cand"]])
        if y.sum(): D.append((M, y, 1 / y.sum()))
    sc = np.std(np.vstack([m for m, _, _ in D]), axis=0) + 1e-9
    def nll(b):
        t, g = lam * len(D) * b @ b, 2 * lam * len(D) * b
        for M, y, w in D:
            u = -(M / sc) @ b; m = u.max(); p = np.exp(u - m); Z = p.sum(); p /= Z
            t -= w * (u[y] - m - math.log(Z)).sum(); g = g + ((M[y] / sc).sum(0) * w - (p @ (M / sc)))
        return t, g
    r = minimize(nll, np.zeros(D[0][0].shape[1]), jac=True, method="L-BFGS-B")
    return r.x / sc
def ranks(a, score):
    s = sorted(a["cand"], key=score); n = len(s)
    return [(i + 1, n) for i, c in enumerate(s) if c["pick"]]
def main():
    global OFF
    C = county(); pg = pgh(C); OFF = True; S = sets(C, pg)
    print(len(S), "existing-home appraisals;", sum(a["k"] for a in S), "of", sum(a["n"] for a in S), "comps found among county sales; sales to choose from, median", st.median(len(a["cand"]) for a in S))
    picks = [c for a in S for c in a["cand"] if c["pick"]]
    from collections import Counter
    print("deed labels of the picks", Counter(c["desc"] for c in picks)); 
    allc = [c for a in S for c in a["cand"] if not c["pick"] and c["mi"] <= 1 and c["mo"] <= 12]
    print("off-market label among picks", sum(c["off"] for c in picks), "/", len(picks), "| among skipped (1 mi, 12 mo)", f"{sum(c['off'] for c in allc)/len(allc):.1%}", len(allc))
    OFF = False; S = sets(C, pg)
    # picked vs skipped, the skipped pool being the near ones (1 mi, 12 mo, size within 30%)
    out = {"n": len(S), "picked": {}, "skipped": {}}
    def avg(sel, fn):
        v = []
        for a in S:
            z = [fn(c) for c in a["cand"] if sel(c)]
            if z: v.append(sum(z) / len(z))
        return round(sum(v) / len(v), 3)
    near = lambda c: not c["pick"] and c["mi"] <= 1 and c["mo"] <= 12
    for j, k in enumerate(F):
        out["picked"][k], out["skipped"][k] = avg(lambda c: c["pick"], lambda c: c["f"][j]), avg(near, lambda c: c["f"][j])
    print("picked ", out["picked"]); print("skipped", out["skipped"], "(within 1 mi, 12 mo)")
    cols = list(range(len(F)))
    b = fit(S, cols); print("weights", dict(zip(F, b.round(3))))
    random.seed(3); B = np.array([fit(random.choices(S, k=len(S)), cols) for _ in range(200)])
    out["weights"] = {f: {"w": round(b[i], 3), "95%": [round(np.quantile(B[:, i], .025), 3), round(np.quantile(B[:, i], .975), 3)]} for i, f in enumerate(F)}
    for f in F: print("  ", f, out["weights"][f])
    nofl = [a for a in S if a["appraiser"] != "C. M. Fleck"]; print("without Fleck", len(nofl), dict(zip(F, fit(nofl, cols).round(3))))
    # leave one appraisal out: how high does the score rank the real picks?
    def loo(mk, lab):
        t5 = t10 = t20 = n = 0; pct = []
        for a in S:
            sc = mk([z for z in S if z is not a])
            r = ranks(a, sc)
            if not r: continue
            w = 1 / len(r); n += 1
            t5 += w * sum(i <= 5 for i, _ in r); t10 += w * sum(i <= 10 for i, _ in r); t20 += w * sum(i <= 20 for i, _ in r); pct.append(st.median(i / m for i, m in r))
        out.setdefault("find", {})[lab] = {"top5": round(t5 / n, 3), "top10": round(t10 / n, 3), "top20": round(t20 / n, 3), "median pct": round(st.median(pct), 4)}
        print(f"{lab:36s} real picks in our top 5: {t5/n:.0%}  top 10: {t10/n:.0%}  top 20: {t20/n:.0%}  typical rank: best {st.median(pct):.1%}")
    def lin(w): return lambda c: float(np.dot(w, c["f"]))
    loo(lambda T: lin(fit(T, cols)), "pick score (left-out appraisal)")
    page = lambda c: c["f"][0] * .5 + c["f"][1] * .05 + (math.exp(c["f"][2]) - 1) * 3 + c["f"][3] * 3.5 + c["f"][4] * 4.5 + .25 * (c["f"][7] + c["f"][8])
    loo(lambda T: page, "Comps page score, no condition")
    loo(lambda T: (lambda c: c["mi"]), "nearest only")
    loo(lambda T: lin(np.array([1 / 1.09, 1 / 10, 1 / .227, .5, .5, 0, 0, 0, 3])), "Cleveland 80% limits")
    pts = b / b[1]; print("in points (1 = one month older)", dict(zip(F, pts.round(1)))); out["points"] = dict(zip(F, pts.round(2)))
    R_ = np.array([7.5, 1, 40, 5, 5, 4, 7, 20, 12.]); out["rounded points"] = dict(zip(F, R_))
    loo(lambda T: lin(R_), "rounded points (weights saw all)")
    # ---------- step 3: do picks lean cheap? add price per sf to the score, and compare with the most similar skipped sales
    lp = {id(c): math.log(c["ppsf"]) - st.median(math.log(z["ppsf"]) for z in a["cand"] if z["mi"] <= 1.5 or z["pick"]) for a in S for c in a["cand"]}
    X = lambda c: c["f"] + [lp[id(c)]]
    bp = fit(S, None, X=X)[-1]; BP = sorted(fit(random.choices(S, k=len(S)), None, X=X)[-1] for _ in range(200))
    out["price_term"] = {"w": round(bp, 3), "95%": [round(BP[5], 3), round(BP[194], 3)]}; print("price term (positive = cheaper gets picked)", out["price_term"])
    def gap(T, lab):
        v = []
        sc = lin(b)
        for a in T:
            sk = sorted((c for c in a["cand"] if not c["pick"]), key=sc)[:20]
            for tag in ("all",):
                p = [c for c in a["cand"] if c["pick"]]
                if p and len(sk) >= 5: v.append((a["id"], st.median(math.log(c["ppsf"]) + .66 * math.log(c["sf"] / a["s"]["sqft"]) for c in p) - st.median(math.log(c["ppsf"]) + .66 * math.log(c["sf"] / a["s"]["sqft"]) for c in sk)))
        d = [math.exp(z) - 1 for _, z in v]; bs = sorted(st.median(random.choices(d, k=len(d))) for _ in range(2000))
        out.setdefault("lean", {})[lab] = {"n": len(d), "median": round(st.median(d), 3), "95%": [round(bs[50], 3), round(bs[1949], 3)], "below": sum(z < 0 for z in d)}
        print(f"{lab:28s} picks vs 20 most similar skipped, price per sf at the subject's size: {st.median(d):+.1%} (95% {bs[50]:+.0%} to {bs[1949]:+.0%}); cheaper in {sum(z<0 for z in d)} of {len(d)}", [f"{i[:14]} {math.exp(z)-1:+.0%}" for i, z in v] if lab != "all" else "")
    own = lambda a: a["purpose"] == "Tax appeal"
    gap(S, "all"); gap([a for a in S if own(a)], "tax appeal (owner side)"); gap([a for a in S if not own(a)], "lender and other")
    json.dump(out, open(Path(__file__).with_name("step2.json"), "w"), indent=1, default=float)
if __name__ == "__main__": main()
