"""Turns the fits into one points file the page could read. City and suburbs get their own numbers only for the items whose
difference is clear (99% range of the difference leaves out zero): beds, baths, distance, age, town line, county condition.
Usage: python3 points.py <pairs dir> <bt dir with rows.json> <out.json> [--until YYYY-MM-DD] [--mix 0.25]"""
import argparse, json
import numpy as np, pandas as pd
from fit import KN, condition, fit, physical, signed
from lib import load
SEP = ["bed1", "bed2", "fb1", "fb2", "hb1", "hb2", "mi0", "mi1", "mi2", "mi3", "mi4", "age0", "age1", "age2", "age3", "age4", "school", "muni", "cs1", "cs2"]

def load_pairs(d, bt, until=None, END="2025-12-31"):
    D = load(d); ds = np.array([r["date"] for r in json.load(open(f"{bt}/rows.json")) if not (r["date"] > END or r["source"] == "mls")])
    D["when"] = ds[D.s.astype(int)]; return D[D.when <= until].copy() if until else D
def parts(O, poor=False):
    P = {**physical(O, "split"), **condition(O, "same")}; c = (O.city == 1).values.astype(float); X = {}
    for k, v in P.items():
        v = np.asarray(v, float)
        if k == "school": X["school_s"] = v * (1 - c); continue
        if k == "muni": X["muni_s"] = v * (1 - c); X["out_c"] = np.maximum(np.asarray(P["school"], float), v) * c; continue
        if k in SEP: X[k + "_c"], X[k + "_s"] = v * c, v * (1 - c)
        else: X[k] = v
    if poor: X["poorm"] = O.poor.values
    return X
def cond_parts(R, poor=False, guess=True):
    X = {**condition(R, "reno"), **{k: v for k, v in physical(R, "split").items()}, **signed(R)}
    if guess:
        u = (R.cflip == 0).values; g = R.guess.fillna(0).values; X["g_hi"] = -((g == 1) & u).astype(float); X["g_lo"] = ((g == -1) & u).astype(float)
    if poor: X["poorm"] = R.poor.values
    return X
def curve(c, n, suf=""):
    k = KN[n]; p, t = [[0, 0]], 0
    for i, (a, b) in enumerate(zip(k[:-1], k[1:])): t += c[f"{n}{i}{suf}"] * (b - a); p.append([b, round(float(t), 3)])
    return p
def table(c, k):
    r = lambda v: round(float(v), 3); o = {}
    for area, s in (("city", "_c"), ("suburb", "_s")):
        o[area] = {**{n: [0, r(c[n + "1" + s]), r(c[n + "1" + s] + c[n + "2" + s]), r(c[n + "1" + s] + c[n + "2" + s])] for n in ("bed", "fb", "hb")},
                   "mi": curve(c, "mi", s), "age": curve(c, "age", s), "size": curve(c, "size"), "mo": curve(c, "mo"), "style": r(c["style"]), "street": r(-c["street"]),
                   "school": 0 if area == "city" else r(c["school_s"]), "muni": 0 if area == "city" else r(c["muni_s"]), "outside": r(c["out_c"]) if area == "city" else 0,
                   "county_cond": [0, r(c["cs1" + s]), r(c["cs1" + s] + c["cs2" + s])], "poor": r(c.get("poorm", 0))}
    u = k["reno"]; o["cond"] = {"renovated": 0, "unknown": r(u), "asis": r(u + k["dist"]), "fair_add": r(k["fair"]), "poor_add": r(k["poor"]), "good_add": r(k["good"]), "guess_hi": r(-k.get("g_hi", 0)), "guess_lo": r(k.get("g_lo", 0)), "poor": r(k.get("poorm", 0))}
    return o
def build(D, B=0, poor=False, guess=True):
    O, R = D[D.sflip == 0], D[D.sflip > 0]; c, cb, X = fit(O, parts(O, poor), B=B); k, kb, K = fit(R, cond_parts(R, poor, guess), B=B, seed=2)
    return table(c, k), (O, c, cb, X), (R, k, kb, K)
if __name__ == "__main__":
    a = argparse.ArgumentParser(); a.add_argument("d"); a.add_argument("bt"); a.add_argument("out"); a.add_argument("--until"); a.add_argument("--mix", type=float, default=.25, help="appraisal points x this = same spread as the new ones, set on late-2025 flips"); a = a.parse_args()
    D = load_pairs(a.d, a.bt, a.until); out = {"mix": a.mix}
    for n, kw in (("new", {}), ("new_noguess", {"guess": False}), ("new_poor", {"poor": True})): out[n] = build(D, **kw)[0]
    json.dump(out, open(a.out, "w"), indent=1); print(json.dumps(out["new"], indent=None)); print(out["new_poor"]["suburb"], out["new_poor"]["cond"])
