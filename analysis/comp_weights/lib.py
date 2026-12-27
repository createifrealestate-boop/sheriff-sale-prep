"""Shared pieces for the comp weights test: load the pairs, build the features, fit 'leftover gap' with each subject held fixed."""
import json, sys
import numpy as np, pandas as pd

def load(d):
    c = json.load(open(f"{d}/cols.json")); return pd.DataFrame(np.fromfile(f"{d}/pairs.f64").reshape(-1, len(c)), columns=c)

def dummies(v, edges, names=None):
    """bins (edges[i], edges[i+1]]; the first bin is the reference and is left out"""
    k = np.digitize(v, edges[1:-1], right=True)
    return {(names[i] if names else i): (k == i).astype(float) for i in range(1, len(edges) - 1)}

def demean(M, s):
    """remove each subject's own average (the comps of one house are compared with each other)"""
    o = np.argsort(s, kind="stable"); s = s[o]; M = M[o]; b = np.r_[0, np.flatnonzero(np.diff(s)) + 1]; n = np.diff(np.r_[b, len(s)])
    return M - np.repeat(np.add.reduceat(M, b, axis=0) / n[:, None], n, axis=0), o

def fe_fit(X, y, s, cell, B=400, seed=1, w=None):
    """least squares with the subject fixed; 95% ranges from resampling 2-mile squares of the county (keeps neighbors together)"""
    M, o = demean(np.column_stack([X, y]), s); g = pd.factorize(cell[o])[0]; G = g.max() + 1; k = X.shape[1]
    XX = np.zeros((G, k, k)); Xy = np.zeros((G, k)); oo = np.argsort(g, kind="stable"); M = M[oo]; b = np.r_[0, np.flatnonzero(np.diff(g[oo])) + 1, len(g)]
    for i in range(G):
        Z = M[b[i]:b[i + 1]]; XX[i] = Z[:, :k].T @ Z[:, :k]; Xy[i] = Z[:, :k].T @ Z[:, k]
    R = np.eye(k) * 1e-6; est = np.linalg.solve(XX.sum(0) + R, Xy.sum(0)); rng = np.random.default_rng(seed); out = np.zeros((B, k))
    for t in range(B):
        w_ = np.bincount(rng.integers(0, G, G), minlength=G).astype(float); out[t] = np.linalg.solve(np.tensordot(w_, XX, 1) + R, w_ @ Xy)
    return est, np.quantile(out, .025, 0), np.quantile(out, .975, 0), out
