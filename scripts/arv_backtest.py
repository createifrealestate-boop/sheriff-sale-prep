"""Backtest the county ARV (scripts/county.py) on real flip resales, old method (v1) vs new (v2).

Each flip resold from 2025-01-01 on is valued as of the day before its resale, from sales before that day only
(the subject's own sales are never comps). The resale price is the truth.
  normal     : the method as it runs
  no flips   : every sale treated as a non-flip, to test the fallback path (what 3 of 4 On Market listings get)
Also: a small tuning sweep for v2 (size exponent, blend weight, fallback percentile) and a side-by-side on the current
On Market listings (state/onmarket/listings.json).

Runs in GitHub Actions (.github/workflows/arv-backtest.yml); writes analysis/arv_backtest/results.{json,md}.
"""
import datetime as dt, json, statistics as st, sys, time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import county  # noqa: E402
from county import County  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "analysis" / "arv_backtest"
START = dt.date(2025, 1, 1)


def size_band(s):
    return "<1,200" if s < 1200 else "1,200-1,599" if s < 1600 else "1,600-1,999" if s < 2000 else "2,000+"


def price_band(x):
    return "<$100k" if x < 100000 else "$100-199k" if x < 200000 else "$200-299k" if x < 300000 else "$300k+"


def stats(errs):
    if not errs:
        return {"n": 0}
    a = [abs(e) for e in errs]
    return {"n": len(errs), "median_miss": round(st.median(a), 3), "within_10": round(sum(x <= 0.10 for x in a) / len(a), 3),
            "within_20": round(sum(x <= 0.20 for x in a) / len(a), 3), "median_bias": round(st.median(errs), 3),
            "mean_bias": round(st.fmean(errs), 3)}


def run(C, subjects, method, hide):
    rows = []
    for f in subjects:
        p = C.P[f["pid"]]
        r = C.arv(f["pid"], when=f["sale_d"], method=method, hide_flips=hide)
        row = {"pid": f["pid"], "sale": f["sale"], "sale_d": f["sale_d"].isoformat(), "sqft": p["sqft"], "beds": p["beds"],
               "arv": r.get("county_arv"), "conf": r.get("county_arv_conf"), "path": r.get("county_arv_method"),
               "flips": r.get("county_arv_flips"), "comps": r.get("county_arv_comps"), "radius": r.get("county_arv_radius_mi"),
               "parts": r.get("county_arv_parts")}
        if row["arv"]:
            row["err"] = row["arv"] / f["sale"] - 1
        rows.append(row)
    return rows


def summarize(rows):
    ok = [r for r in rows if "err" in r]
    out = {"coverage": round(len(ok) / max(1, len(rows)), 3), "all": stats([r["err"] for r in ok])}
    for name, key in (("by_path", lambda r: r["path"] or "none"), ("by_conf", lambda r: r["conf"]),
                      ("by_size", lambda r: size_band(r["sqft"])), ("by_price", lambda r: price_band(r["sale"])),
                      ("by_radius", lambda r: "n/a" if r.get("radius") is None else f"{r['radius']:g} mi")):
        g = defaultdict(list)
        for r in ok:
            g[key(r)].append(r["err"])
        out[name] = {k: stats(v) for k, v in sorted(g.items())}
    parts = [r for r in ok if r.get("parts") and all(r["parts"])]
    out["part_size_adjusted_or_ppsf"] = stats([r["parts"][0] / r["sale"] - 1 for r in parts])
    out["part_price_to_assessed"] = stats([r["parts"][1] / r["sale"] - 1 for r in parts])
    return out


def live(C):
    path = ROOT / "state" / "onmarket" / "listings.json"
    if not path.exists():
        return {}
    d = json.load(open(path))
    items = d.get("listings", d) if isinstance(d, dict) else d
    items = list(items.values()) if isinstance(items, dict) else items
    items = [x for x in items if isinstance(x, dict) and x.get("parid") in C.P and x.get("price")]
    rows = []
    for x in items:
        sq = x.get("sqft") or C.P[x["parid"]]["sqft"]
        o = C.arv(x["parid"], sqft=sq, list_price=x["price"], method="v1")
        n = C.arv(x["parid"], sqft=sq, list_price=x["price"], method="v2")
        rows.append({"addr": x.get("line1"), "zip": x.get("zip"), "price": x["price"], "sqft": sq,
                     "v1": o.get("county_arv"), "v1_conf": o.get("county_arv_conf"), "v1_path": o.get("county_arv_method"),
                     "v2": n.get("county_arv"), "v2_conf": n.get("county_arv_conf"), "v2_path": n.get("county_arv_method"),
                     "v2_check": n.get("county_arv_check"), "v2_note": n.get("county_arv_note")})
    out = {"n": len(rows)}
    for v in ("v1", "v2"):
        g = defaultdict(list)
        for r in rows:
            if r[v] and r["price"] >= 40000 and r["sqft"]:
                g[size_band(r["sqft"])].append(r[v] / r["price"])
        out[f"{v}_arv_over_list_by_size"] = {k: {"n": len(x), "median": round(st.median(x), 2)} for k, x in sorted(g.items())}
        out[f"{v}_paths"] = dict(Counter(r[f"{v}_path"] or "none" for r in rows))
        out[f"{v}_conf"] = {k: sum(1 for r in rows if r[f"{v}_conf"] == k) for k in ("high", "medium", "low", None)}
    out["v2_check_flags"] = sum(1 for r in rows if r["v2_check"])
    out["spot"] = [r for r in rows if any(s in (r["addr"] or "") for s in ("938 Greenfield", "2040 Laketon"))]
    out["biggest_drops"] = sorted([r for r in rows if r["v1"] and r["v2"]], key=lambda r: r["v2"] / r["v1"])[:10]
    return out


def main():
    t0 = time.time()
    C = County()
    subjects = [f for f in C.flips if f["sale_d"] >= START and C.P[f["pid"]]["sqft"] and C.P[f["pid"]]["fmv"]]
    print(f"county data {C.built}; {len(subjects)} flip resales since {START}; size exponent b={C.size_exp}; "
          f"{len(C.XY)} parcel centroids ({sum(1 for f in subjects if f['pid'] in C.XY) / max(1, len(subjects)):.0%} of subjects)")
    res = {"county_data": C.built, "subjects": len(subjects), "size_exp_fit": C.size_exp,
           "xy_coverage_subjects": round(sum(1 for f in subjects if f["pid"] in C.XY) / max(1, len(subjects)), 3), "runs": {}}
    rows_out = {}
    for method in ("v1", "v2"):
        for hide in (False, True):
            name = f"{method}{' no flips' if hide else ''}"
            rows = run(C, subjects, method, hide)
            rows_out[name] = rows
            res["runs"][name] = summarize(rows)
            print(f"{name}: {res['runs'][name]['all']}  ({time.time() - t0:.0f}s)")
    # tuning sweep for v2 (in-sample: read as a guide, not a guarantee)
    sweep = {}
    fit_b = C.size_exp
    for b in (0.4, 0.5, 0.6, 0.7, 0.8, 1.0):
        C.size_exp = b
        sweep[f"size_exp {b}"] = summarize(run(C, subjects, "v2", False))["all"]
    C.size_exp = fit_b
    for w in (0.0, 0.3, 0.5, 0.7, 1.0):
        county.ARV_CFG["weight_size"] = w
        sweep[f"weight_size {w}"] = summarize(run(C, subjects, "v2", False))["all"]
    county.ARV_CFG.pop("weight_size", None)
    for q in (0.4, 0.5, 0.6, 0.7):
        county.ARV_CFG["fallback_pct"] = q
        sweep[f"fallback_pct {q} (no flips)"] = summarize(run(C, subjects, "v2", True))["all"]
    county.ARV_CFG.pop("fallback_pct", None)
    res["sweep_v2"] = sweep
    res["live"] = live(C)
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(OUT / "results.json", "w"), indent=1, default=str)
    json.dump(rows_out, open(OUT / "rows.json", "w"), default=str)
    (OUT / "results.md").write_text(report(res))
    print(f"done in {time.time() - t0:.0f}s -> {OUT}")


def report(res):
    L = [f"# County ARV backtest ({res['county_data']} county data)", "",
         f"{res['subjects']} flip resales since {START}; size exponent fit b = {res['size_exp_fit']}; "
         f"parcel coordinates for {res['xy_coverage_subjects']:.0%} of them.", "",
         "| run | coverage | n | median miss | within 10% | within 20% | median bias |", "|---|---|---|---|---|---|---|"]
    for name, r in res["runs"].items():
        a = r["all"]
        L.append(f"| {name} | {r['coverage']:.0%} | {a.get('n', 0)} | {a.get('median_miss', 0):.1%} | {a.get('within_10', 0):.0%} | "
                 f"{a.get('within_20', 0):.0%} | {a.get('median_bias', 0):+.1%} |")
    for name, r in res["runs"].items():
        L += ["", f"## {name}", "", "| group | n | median miss | within 20% | median bias |", "|---|---|---|---|---|"]
        for g in ("by_path", "by_conf", "by_size", "by_price", "by_radius"):
            for k, a in r[g].items():
                if a.get("n"):
                    L.append(f"| {g[3:]}: {k} | {a['n']} | {a['median_miss']:.1%} | {a['within_20']:.0%} | {a['median_bias']:+.1%} |")
        for k in ("part_size_adjusted_or_ppsf", "part_price_to_assessed"):
            a = r[k]
            if a.get("n"):
                L.append(f"| {k} alone | {a['n']} | {a['median_miss']:.1%} | {a['within_20']:.0%} | {a['median_bias']:+.1%} |")
    L += ["", "## v2 tuning sweep (in-sample)", "", "| setting | n | median miss | within 20% | median bias |", "|---|---|---|---|---|"]
    for k, a in res["sweep_v2"].items():
        if a.get("n"):
            L.append(f"| {k} | {a['n']} | {a['median_miss']:.1%} | {a['within_20']:.0%} | {a['median_bias']:+.1%} |")
    lv = res.get("live") or {}
    if lv:
        L += ["", f"## Current On Market listings ({lv['n']})", "", "ARV / list price (median, listings $40k+):", "",
              "| size | v1 | v2 |", "|---|---|---|"]
        for k in lv["v1_arv_over_list_by_size"]:
            a, b = lv["v1_arv_over_list_by_size"][k], lv["v2_arv_over_list_by_size"].get(k, {})
            L.append(f"| {k} | {a['median']} (n {a['n']}) | {b.get('median')} (n {b.get('n')}) |")
        L += ["", f"Paths v1: {lv['v1_paths']}; v2: {lv['v2_paths']}", f"Confidence v1: {lv['v1_conf']}; v2: {lv['v2_conf']}",
              f"v2 'check' flags (ARV over arv.check_multiple x list, $40k+ listings): {lv['v2_check_flags']}", "", "Spot checks:", ""]
        for r in lv["spot"]:
            L.append(f"- {r['addr']}: list ${r['price']:,}; v1 ${r['v1'] or 0:,.0f} ({r['v1_conf']}); v2 ${r['v2'] or 0:,.0f} ({r['v2_conf']}). {r['v2_note']}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main()
