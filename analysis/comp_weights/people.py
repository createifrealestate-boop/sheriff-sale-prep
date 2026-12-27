"""Step 2: how often does each score put the comps real appraisers used in its top 5? The new points never saw an appraisal; the appraisal points and
the mix are refitted without the appraisal being judged. Same 18 appraisals and same sales to choose from as comp_picking/step2.py.
Usage: python3 people.py <points.json> <out.json>"""
import json, math, random, sys
from pathlib import Path
import numpy as np
H = Path(__file__).resolve().parent; sys.path[:0] = [str(H), str(H.parent / "comp_picking")]
import step2; from load import county, pgh; from area_lookup import muni_name
T = json.load(open(sys.argv[1]))
def lerp(t, x): return float(np.interp(x, [a for a, _ in t], [b for _, b in t]))
def step(t, n): return float(np.interp(min(abs(n), len(t) - 1), range(len(t)), t))
RATE = ["UNSOUND", "VERY POOR", "POOR", "FAIR", "AVERAGE", "GOOD", "VERY GOOD", "EXCELLENT"]
street = lambda p: " ".join((p.get("addr") or "").split()[1:])
def phys(s, c, x, K="new"):
    P = T[K]["city" if muni_name(s["muni"]) == "Pittsburgh" else "suburb"]; m, sc = muni_name(s["muni"]) != muni_name(c["muni"]), s["school"] != c["school"]
    return {"beds": step(P["bed"], (c["beds"] or 3) - (s["beds"] or 3)), "full": step(P["fb"], (c["fb"] or 1) - (s["fb"] or 1)), "half": step(P["hb"], (c["hb"] or 0) - (s["hb"] or 0)),
            "size": lerp(P["size"], math.exp(abs(math.log(c["sqft"] / s["sqft"]))) - 1), "distance": lerp(P["mi"], x["mi"]), "age": lerp(P["age"], abs((c["yr"] or 1950) - (s["yr"] or 1950))),
            "style": P["style"] * (c["style"] != s["style"]), "area": P["school"] * sc + P["muni"] * m if not P["outside"] else P["outside"] * (sc or m), "street": P["street"] * (street(c) == street(s)), "recency": lerp(P["mo"], x["mo"])}
def rate_gap(s, c, area="suburb"):
    a, b = (s["cond"] or "").upper(), (c["cond"] or "").upper(); return step(T["new"][area]["county_cond"], RATE.index(a) - RATE.index(b)) if a in RATE and b in RATE else 0
def hits(S, score, k=5):
    out = []
    for i, a in enumerate(S):
        r = [n < k for n, c in enumerate(sorted(a["cand"], key=score(i, a))) if c["pick"]]
        if r: out.append(sum(r) / len(r))
    return np.array(out)
def main():
    C = county(); pg = pgh(C); out = {}
    for lab, new in (("existing homes", False), ("new builds", True)):
        S = [a for a in step2.sets(C, pg, new) if any(c["pick"] for c in a["cand"])]
        for a in S:
            for c in a["cand"]:
                p = C.P[c["pid"]]; c["ph"] = sum(phys(a["s"], p, c).values()); c["cg"] = rate_gap(a["s"], p); f = c["f"]
                c["page"] = f[0] * .5 + f[1] * .05 + (math.exp(f[2]) - 1) * 3 + f[3] * 3.5 + f[4] * 4.5 + .25 * (f[7] + f[8])
        # the condition part exactly as the page would add it (flip labels, price against assessed), today's size, measured size, gentler size
        K = T["new"]["cond"]; fl = {(f["pid"], f["sale_d"]) for f in C.flips}; bu = {(f["pid"], f["buy_d"]): f["sale_d"] for f in C.flips}
        for a in S:
            x = sorted(c["price"] / C.P[c["pid"]]["fmv"] for c in a["cand"] if C.P[c["pid"]]["fmv"]); hi, lo = x[int(.75 * (len(x) - 1))], x[int(.25 * (len(x) - 1))]
            for c in a["cand"]:
                p = C.P[c["pid"]]; k = next(((c["pid"], d) for d, pr, _ in C.SP[c["pid"]] if pr == c["price"]), None); q = c["price"] / p["fmv"] if p["fmv"] else None; cc = (p["cond"] or "").upper()
                if k in fl: t, n = 0, 0
                elif k in bu: t, n = 3.2, K["asis"]
                else:
                    t = 1.5 if q is None or lo < q < hi else .75 if q >= hi else 2.1; n = K["unknown"] + (K["fair_add"] if cc == "FAIR" else K["poor_add"] if "POOR" in cc or cc == "UNSOUND" else 0) + (0 if q is None or lo < q < hi else K["guess_hi"] if q >= hi else K["guess_lo"])
                c["ct"], c["cn"], c["cgen"] = t, max(0, min(n, K["asis"])), t * K["unknown"] / 1.5
        cols = list(range(9)); B = [step2.fit([z for z in S if z is not a], cols) for a in S] if not new else [np.array([7.5, 1, 40, 5, 5, 4, 7, 20, 12.])] * len(S)
        lam = lambda i: np.median([np.std([c["ph"] for c in a["cand"]]) / np.std([B[i] @ np.array(c["f"]) for c in a["cand"]]) for a in S])
        LAM = [lam(i) for i in range(len(S))]
        V = {"today's points": lambda i, a: lambda c: c["page"], "18-appraisal points (left-out)": lambda i, a: lambda c: float(B[i] @ np.array(c["f"])), "new points": lambda i, a: lambda c: c["ph"],
             "mix, half and half (left-out)": lambda i, a: lambda c: c["ph"] + LAM[i] * float(B[i] @ np.array(c["f"])), "new + county condition gap": lambda i, a: lambda c: c["ph"] + c["cg"],
             "mix + county condition gap": lambda i, a: lambda c: c["ph"] + LAM[i] * float(B[i] @ np.array(c["f"])) + 2 * c["cg"], "nearest only": lambda i, a: lambda c: c["mi"],
             "today, condition on": lambda i, a: lambda c: c["page"] + c["ct"], "new, condition on": lambda i, a: lambda c: c["ph"] + c["cn"], "new, gentler condition on": lambda i, a: lambda c: c["ph"] + c["cgen"]}
        base = hits(S, V["today's points"]); rng = np.random.default_rng(4); ix = rng.integers(0, len(base), (4000, len(base))); r = {"appraisals": len(S), "picks": sum(c["pick"] for a in S for c in a["cand"]), "choices": float(np.median([len(a["cand"]) for a in S]))}
        print(f"\n{lab}: {r}")
        for n, f in V.items():
            h = hits(S, f); d = (h - base)[ix].mean(1); h10, h20 = hits(S, f, 10), hits(S, f, 20)
            r[n] = {"top5": h.mean(), "range": list(np.quantile(h[ix].mean(1), [.025, .975])), "vs today": list(np.quantile(d, [.025, .975])), "top10": h10.mean(), "top20": h20.mean(), "better": int((h > base).sum()), "worse": int((h < base).sum())}
            print(f"  {n:34s} top5 {h.mean():.0%} [{r[n]['range'][0]:.0%} {r[n]['range'][1]:.0%}]  vs today {d.mean():+.0%} [{r[n]['vs today'][0]:+.0%} {r[n]['vs today'][1]:+.0%}] better {r[n]['better']} worse {r[n]['worse']} | top10 {h10.mean():.0%} top20 {h20.mean():.0%}")
        out[lab] = r
        if not new:   # which part of the new score hides the picks: leave one part out at a time
            for part in ("beds", "full", "half", "size", "distance", "age", "style", "area", "street", "recency"):
                h = hits(S, lambda i, a: lambda c, s=a["s"]: c["ph"] - phys(s, C.P[c["pid"]], c)[part]); r[f"without {part}"] = h.mean(); print(f"     new without {part:9s} {h.mean():.0%}")
            r["lambda"] = float(np.median(LAM)); print("lambda", r["lambda"])
            q = [(c["cg"] == 0) for a in S for c in a["cand"] if c["pick"]]; print("picks with the subject's own county condition rating:", sum(q), "of", len(q))
    json.dump(out, open(sys.argv[2], "w"), indent=1, default=float)
if __name__ == "__main__": main()
