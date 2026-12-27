"""Step 1: how much further apart two sales still are, after the page's own adjustments, for each difference between them.
y = 100 x |ln(adjusted comp price / subject's real price)|, so 1 point = about 1% more expected error. Every comp is compared with the
other comps of the SAME house, which holds the house steady; all differences are fitted together, which holds each other steady.
Usage: python3 fit.py <pairs dir> <out json> [--until 2025-06-30 for the design check]"""
import json, sys
import numpy as np, pandas as pd
from scipy.optimize import lsq_linear
from lib import load, demean

# curves: (feature, knots, unit). A coefficient is the cost per unit inside that stretch.
KN = {"size": [0, .1, .2, .3, .65], "mi": [0, .25, .5, 1, 2, 3], "mo": [0, 6, 12, 24], "age": [0, 10, 20, 40, 80, 250]}
def hinge(v, k): return [np.clip(v - a, 0, b - a) for a, b in zip(k[:-1], k[1:])]
def physical(D, city_line):
    """city_line: 'split' = town and school district apart; 'one' = just 'outside the city' (inside the city they are the same line)"""
    X = {}
    a = D.bed.abs(); X["bed1"] = a >= 1; X["bed2"] = np.clip(a - 1, 0, 2)
    a = D.fb.abs(); X["fb1"] = a >= 1; X["fb2"] = np.clip(a - 1, 0, 2)
    a = D.hb.abs(); X["hb1"] = a >= 1; X["hb2"] = np.clip(a - 1, 0, 2)
    for n, v in (("size", np.exp(D.lsz.abs()) - 1), ("mi", D.mi), ("mo", D.mo), ("age", D.age.abs())):
        for i, c in enumerate(hinge(v.values, KN[n])): X[f"{n}{i}"] = c
    X["style"] = D["style"].fillna(.5)
    s, m = D.school.fillna(.5), D.muni.fillna(.5)
    if city_line == "one": X["muni"] = np.maximum(s, m)
    else: X["school"], X["muni"] = s, m
    X["street"] = -D.street   # a saving: same street
    return X
def condition(D, target):
    X = {}
    if target == "same":     # ordinary houses: how far apart the county's two condition ratings are, plus known flips and as-is buys
        a = D.cstep.abs().fillna(0); X["cs1"] = a >= 1; X["cs2"] = np.clip(a - 1, 0, 2); X["reno"] = -(D.cflip == 1).astype(float); X["dist"] = D.cflip >= 2
    else:                    # renovated houses: the comp's own condition
        X["reno"] = -(D.cflip == 1).astype(float); X["dist"] = D.cflip >= 2; X["fair"] = (D.ccond == 3) & (D.cflip < 2); X["poor"] = (D.ccond <= 2) & (D.ccond >= 0) & (D.cflip < 2); X["good"] = D.ccond >= 5
    return X
def signed(D): return {"s_bed": D.bed, "s_fb": D.fb, "s_hb": D.hb, "s_size": D.lsz * 10, "s_age": D.age.clip(-80, 80) / 10}
FREE = lambda n: n.startswith("s_") or n in ("good",)
def stats(X, y, s, cell):
    M, o = demean(np.column_stack([X, y]), s); g = pd.factorize(cell[o])[0]; G = g.max() + 1; k = X.shape[1]
    oo = np.argsort(g, kind="stable"); M = M[oo]; b = np.r_[0, np.flatnonzero(np.diff(g[oo])) + 1, len(g)]
    Z = [M[b[i]:b[i + 1]] for i in range(G)]
    return np.array([z[:, :k].T @ z[:, :k] for z in Z]), np.array([z[:, :k].T @ z[:, k] for z in Z])
def solve(A, b, names, bounded=True):
    k = len(b); A = A + np.eye(k) * 1e-6
    if not bounded: return np.linalg.solve(A, b)
    L = np.linalg.cholesky(A); lo = np.array([-np.inf if FREE(n) else 0 for n in names]); return lsq_linear(L.T, np.linalg.solve(L, b), bounds=(lo, np.inf)).x
def fit(D, parts, B=300, y=None, seed=1):
    X = pd.DataFrame(parts).astype(float); y = 100 * np.minimum(D.gap.abs(), 1) if y is None else y
    XX, Xy = stats(X.values, np.asarray(y), D.s.values, D.cell.values); n = list(X.columns); rng = np.random.default_rng(seed); G = len(XX)
    bt = []
    for _ in range(B):
        w = np.bincount(rng.integers(0, G, G), minlength=G).astype(float); bt.append(solve(np.tensordot(w, XX, 1), w @ Xy, n, False))
    return pd.Series(solve(XX.sum(0), Xy.sum(0), n), n), pd.DataFrame(bt, columns=n), X
