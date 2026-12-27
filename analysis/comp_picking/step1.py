"""Step 1: what appraisers pick. One vote per appraisal (each comp weighs 1 / comps in its appraisal).
Usage: python3 analysis/comp_picking/step1.py <Cleveland workbook>"""
import json, math, random, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from load import R, cleveland, county, pgh
BANDS = ["Under $100k", "$100-250k", "$250k+", "All"]
def wq(pairs, p):
    s = sorted(pairs); T = sum(w for _, w in s); a = 0
    for v, w in s:
        a += w
        if a >= p * T - 1e-9: return v
def group(xs):
    g = defaultdict(list)
    for x in xs: g[x["id"]].append(x)
    return g
def weighted(xs, f):
    out = []
    for g in group(xs).values():
        v = [f(x) for x in g]; v = [a for a in v if a is not None]
        out += [(a, 1 / len(v)) for a in v]
    return out
def share(xs, f):
    p = weighted(xs, lambda x: None if f(x) is None else float(f(x)))
    return (sum(v * w for v, w in p) / sum(w for _, w in p), len(p)) if p else (None, 0)
def absq(xs, f, ps=(.5, .8, .9)):
    p = weighted(xs, lambda x: None if f(x) is None else abs(f(x)))
    return ([wq(p, q) for q in ps], len(p), len({x["id"] for x in xs if f(x) is not None})) if p else None
def age(xs):
    """months between a comp's sale and the newest comp in the same report (a floor: Cleveland has no readable value dates)"""
    for g in group(xs).values():
        d = [x["date"] for x in g if x["date"]]
        for x in g: x["spread"] = (max(d) - x["date"]) * 12 if x["date"] and len(d) > 1 else None
def table(name, xs, extra):
    res = {}
    for b in BANDS:
        s = [x for x in xs if b == "All" or x["band"] == b]
        r = {"appraisals": len(group(s)), "comps": len(s)}
        for k, f in extra["abs"].items():
            a = absq(s, f)
            if a: r[k] = {"median": round(a[0][0], 3), "80%": round(a[0][1], 3), "90%": round(a[0][2], 3), "n": a[1], "appraisals": a[2]}
        for k, f in extra["share"].items():
            v, n = share(s, f)
            if n: r[k] = {"share": round(v, 3), "n": n}
        sg = weighted(s, lambda x: x["size"])
        if sg: r["size signed median"] = round(wq(sg, .5), 3)
        res[b] = r
    print("\n##", name)
    for b, r in res.items():
        print(b, r["appraisals"], "appraisals", r["comps"], "comps", "size signed", r.get("size signed median"))
        for k, v in r.items():
            if isinstance(v, dict): print("   ", k, v)
    return res
def giveup(xs, lim, key):
    """Which limits do reports break? any comp over; and when exactly one kind is broken in a report, which."""
    n = 0; anyb, only = Counter(), Counter()
    for g in group(xs).values():
        flags = {}
        for k, f in lim.items():
            v = [f(x) for x in g]; v = [a for a in v if a is not None]
            if len(v) < 2: flags = None; break
            flags[k] = any(v)
        if flags is None: continue
        n += 1
        b = [k for k, v in flags.items() if v]
        for k in b: anyb[k] += 1
        if len(b) == 1: only[b[0]] += 1
        if not b: only["none"] += 1
    print(f"  {key}: {n} reports with every field; broke:", {k: f"{anyb[k]/n:.0%}" for k in lim}, "| broke only one:", dict(only))
    return {"n": n, "any": {k: round(anyb[k] / n, 3) for k in lim}, "only": dict(only)}
def terts(xs, scarce, fields, key):
    g = group(xs); s = {i: scarce(v) for i, v in g.items()}; s = {i: v for i, v in s.items() if v is not None}
    o = sorted(s, key=s.get); k = len(o) // 3
    print(" ", key)
    out = {}
    for lab, ids in (("plenty", o[:k]), ("middle", o[k:2 * k]), ("scarce", o[2 * k:])):
        ss = [x for i in ids for x in g[i]]
        r = {f: (lambda a: [round(z, 3) for z in a[0]] if a else None)(absq(ss, fn, (.5, .8))) for f, fn in fields.items()}
        out[lab] = {"scarcity": [round(s[ids[0]], 2), round(s[ids[-1]], 2)], "n": len(ids), **r}; print("   ", lab, out[lab])
    return out
def main(path):
    out = {}
    cl = cleveland(path); age(cl)
    cabs = {"miles": lambda x: x["miles"], "months behind newest comp": lambda x: x["spread"], "size gap": lambda x: x["size"], "bed gap": lambda x: x["beds"],
            "bath gap": lambda x: x["baths"], "condition steps": lambda x: x["cond"], "age adj share": lambda x: x["age_adj"]}
    csh = {"same beds": lambda x: None if x["beds"] is None else x["beds"] == 0, "beds within 1": lambda x: None if x["beds"] is None else abs(x["beds"]) <= 1,
           "same baths": lambda x: None if x["baths"] is None else x["baths"] == 0, "baths within 1": lambda x: None if x["baths"] is None else abs(x["baths"]) <= 1,
           "within 0.5 mi": lambda x: None if x["miles"] is None else x["miles"] <= .5, "within 1 mi": lambda x: None if x["miles"] is None else x["miles"] <= 1,
           "size within 20%": lambda x: None if x["size"] is None else abs(x["size"]) <= .2, "size within 30%": lambda x: None if x["size"] is None else abs(x["size"]) <= .3,
           "same condition word": lambda x: None if x["cond"] is None else x["cond"] == 0, "comp in better condition": lambda x: None if x["cond"] is None else x["cond"] > 0,
           "no condition adj": lambda x: x["cond_adj"] == 0, "no age adj": lambda x: x["age_adj"] == 0, "no design/quality adj": lambda x: x["design_adj"] == 0,
           "same town (if printed)": lambda x: None if not x["ctown"] or not x["town"] else x["ctown"][:7] == x["town"][:7]}
    out["cleveland"] = table("Cleveland", cl, {"abs": cabs, "share": csh})
    lim = {"distance >1 mi": lambda x: None if x["miles"] is None else x["miles"] > 1, "sale >12 mo behind newest": lambda x: None if x["spread"] is None else x["spread"] > 12,
           "size >20%": lambda x: None if x["size"] is None else abs(x["size"]) > .2, "condition adj": lambda x: x["cond_adj"] != 0}
    print("\nWhat gives (Cleveland)")
    out["cleveland_giveup"] = {b: giveup([x for x in cl if b == "All" or x["band"] == b], lim, b) for b in BANDS}
    F = {"months behind newest": cabs["months behind newest comp"], "size gap": cabs["size gap"], "condition steps": cabs["condition steps"], "cond adj share": lambda x: x["cond_adj"], "bath gap": cabs["bath gap"]}
    near = lambda v: (lambda m: min(m) if m else None)([x["miles"] for x in v if x["miles"] is not None])
    out["cleveland_scarce"] = terts(cl, near, F, "by distance to the NEAREST comp used (stand-in for scarcity)")
    # robustness: no appraiser names in the workbook -> one town at a time out, and random halves
    base = absq(cl, cabs["miles"], (.5, .8))[0], absq(cl, cabs["size gap"], (.5, .8))[0]
    lo = defaultdict(list)
    for t in {x["town"] for x in cl}:
        s = [x for x in cl if x["town"] != t]
        lo["miles"].append(absq(s, cabs["miles"], (.5,))[0][0]); lo["size"].append(absq(s, cabs["size gap"], (.5,))[0][0])
    random.seed(1); ids = sorted({x["id"] for x in cl}); g = group(cl); bs = defaultdict(list)
    for _ in range(300):
        s = [{**x, "id": n} for n, i in enumerate(random.choices(ids, k=len(ids))) for x in g[i]]
        bs["miles"].append(absq(s, cabs["miles"], (.5,))[0][0]); bs["size"].append(absq(s, cabs["size gap"], (.5,))[0][0])
    out["cleveland_robust"] = {k: {"drop one town": [round(min(lo[k]), 3), round(max(lo[k]), 3)], "resampled 95%": [round(sorted(bs[k])[7], 3), round(sorted(bs[k])[292], 3)]} for k in lo}
    print("robust", base, out["cleveland_robust"])
    # ---- Pittsburgh
    C = county(); pg = pgh(C); from area_lookup import muni_name
    for x in pg:
        s, c = C.P.get(x["spid"]) if x["spid"] else None, C.P.get(x["cpid"] or x.get("cpid_loose")) if (x["cpid"] or x.get("cpid_loose")) else None
        x["yr"] = c["yr"] - s["yr"] if s and c and s["yr"] and c["yr"] else None
        x["style"] = (s["style"] == c["style"]) if s and c and s["style"] and c["style"] else None
        x["school"] = (s["school"] == c["school"]) if s and c else None
        x["muni"] = (muni_name(s["muni"]) == muni_name(c["muni"])) if s and c else (norm(muni_name(c["muni"])) == norm(x["town"]) if c else None)
        x["nb"] = (s["nb"] == c["nb"]) if s and c else None
    pabs = {**{k: v for k, v in cabs.items() if "newest" not in k}, "months before value date": lambda x: x["months"], "age gap yrs": lambda x: x["yr"]}
    psh = {**{k: v for k, v in csh.items() if "town" not in k}, "within 12 mo": lambda x: None if x["months"] is None else x["months"] <= 12, "same style": lambda x: x["style"],
           "same school district": lambda x: x["school"], "same municipality": lambda x: x["muni"], "same assessor nbhd": lambda x: x["nb"]}
    out["pittsburgh"] = table("Pittsburgh", pg, {"abs": pabs, "share": psh})
    plim = {"distance >1 mi": lim["distance >1 mi"], "sale >12 mo": lambda x: None if x["months"] is None else x["months"] > 12, "size >20%": lim["size >20%"], "condition adj": lim["condition adj"]}
    out["pittsburgh_giveup"] = giveup(pg, plim, "All")
    for lab, s in (("without C. M. Fleck", [x for x in pg if x["appraiser"] != "C. M. Fleck"]), ("only Fleck", [x for x in pg if x["appraiser"] == "C. M. Fleck"]), ("existing homes (not C1)", [x for x in pg if x["scond"] != "C1"])):
        r = {k: [round(z, 3) for z in absq(s, f)[0]] for k, f in pabs.items() if absq(s, f)}
        out["pittsburgh " + lab] = {"n": len(group(s)), **r}; print(lab, len(group(s)), r)
    json.dump(out, open(Path(__file__).with_name("step1.json"), "w"), indent=1)
norm = lambda s: "".join(ch for ch in str(s).lower() if ch.isalpha()).replace("mount", "mt")
if __name__ == "__main__": main(sys.argv[1])
