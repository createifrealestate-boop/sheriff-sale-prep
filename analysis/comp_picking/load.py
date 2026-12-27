"""Reads the appraisal comps (Cleveland workbook, Pittsburgh CSVs) into one shape. Nothing here is used live."""
import csv, datetime as dt, re, sys, collections
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))

def miles(s):
    m = re.search(r"(\d+\.\d+|\d+)\s*mi", str(s or ""), re.I)
    v = float(m.group(1)) if m else None
    return v if v is not None and v < 40 else None

def sale_date(s):
    """'s07/24;c06/24' -> settled month; '08/28/2023'. Scans turn the s into $ or 3. Returns (year + month/12) or None."""
    s = str(s or "").replace(" ", "")
    full = re.search(r"(\d{1,2})/(\d{1,2})/(20\d\d|\d\d)(?!\d)", s)
    if full:
        mo, y = int(full.group(1)), int(full.group(3))
    else:
        m = re.search(r"(\d{1,3})/(\d{2}|20\d\d)(?!\d)", s)
        if not m: return None
        mo, y = int(m.group(1)[-2:]) , int(m.group(2))
        if mo > 12: mo = int(m.group(1)[-1])
    y += 2000 if y < 100 else 0
    return y + (mo - 0.5) / 12 if 1 <= mo <= 12 and 2015 <= y <= 2026 else None

def rooms(s):
    """'6 3 1.1' -> (beds 3, baths 1.5). Only clean three-part strings; baths '.1' = one half bath."""
    m = re.fullmatch(r"\s*(\d{1,2})\s+(\d)\s+(\d)(?:\.(\d)0?)?\s*", str(s or ""))
    if not m: return None, None
    beds, full, h = int(m.group(2)), int(m.group(3)), int(m.group(4) or 0)
    if not (1 <= beds <= 9 and 1 <= full <= 8 and h in (0, 1, 2, 5)): return None, None
    return beds, full + (0.5 if h in (1, 5) else 1.0 if h == 2 else 0)

WORD = {"very poor": 0, "poor": 1, "fair": 2, "average": 3, "avg": 3, "good": 4, "gd": 4, "very good": 5, "excellent": 5}
def cond(s):
    """('C', 6-n) or ('W', level); higher = better."""
    t = str(s or "").strip().lower()
    m = re.fullmatch(r"\W*c([1-6])\W*", t)
    if m: return "C", 7 - int(m.group(1)) - 1
    parts = [p.strip(" .-+'") for p in t.split("/")]
    v = [WORD[p] for p in parts if p in WORD]
    return ("W", sum(v) / len(v)) if v and len(v) == len(parts) else (None, None)
def cond_gap(comp, subj):
    a, b = cond(comp), cond(subj)
    return a[1] - b[1] if a[0] and a[0] == b[0] else None

def band(v): return "Under $100k" if v < 1e5 else "$100-250k" if v < 2.5e5 else "$250k+"

def cleveland(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    A = {r[0]: r for r in wb["Appraisals"].iter_rows(min_row=2, values_only=True)}
    out = []
    for r in wb["Comps"].iter_rows(min_row=2, values_only=True):
        a = A[r[0]]
        sf, ss = r[5], r[6]
        b, ba = rooms(r[9]); sb, sba = rooms(r[10])
        m = re.search(r"([A-Za-z .]+?),?\s*OH\b", str(r[1] or ""))
        out.append({"id": r[0], "town": a[2], "value": a[4], "band": band(a[4]), "taxyear": int(a[1]), "type": a[3], "price": r[3],
            "miles": miles(r[2]), "date": sale_date(r[4]), "sf": sf, "ssf": ss,
            "size": sf / ss - 1 if sf and ss and 300 < sf < 15000 and 300 < ss < 15000 and .3 < sf / ss < 3 else None,
            "beds": b - sb if b and sb else None, "baths": ba - sba if ba and sba else None, "cond": cond_gap(r[7], r[8]),
            "cond_adj": r[19] / r[3] if r[3] else None, "age_adj": r[18] / r[3] if r[3] else None, "design_adj": r[17] / r[3] if r[3] else None,
            "loc_adj": r[15] / r[3] if r[3] else None, "ctown": m.group(1).strip().title() if m else None, "ppsf": r[3] / sf if sf else None})
    return out

def county():
    from county import County
    return County()

ALIAS = {}
def pgh(C):
    A = {r["Appraisal"]: r for r in csv.DictReader(open(R / "state/appraisals/appraisals.csv"))}
    out = []
    zipish = None
    def find(addr, near=None):
        from county import split_line1
        hn, st = split_line1(addr)
        ids = set(C.ADDR.get(f"{hn}|{st}") or [])
        if not ids and st:
            from county import _SUFX
            base = _SUFX.sub("", st)
            for k, v in HN.get(hn, []):
                if _SUFX.sub("", k) == base: ids |= set(v)
        return ids
    HN = collections.defaultdict(list)
    for k, v in C.ADDR.items():
        p = k.split("|")
        if len(p) == 2: HN[p[0]].append((p[1], v))
    from area_lookup import muni_name
    norm = lambda s: re.sub(r"[^a-z]", "", s.lower())
    for r in csv.DictReader(open(R / "state/appraisals/comps.csv")):
        a = A[r["Appraisal"]]
        num = lambda x: float(x) if x not in ("", None) else None
        sf, ss = num(r["Comp sf"]), num(r["Subject sf"])
        b, ba = rooms(r["Comp rooms/beds/baths"]); sb, sba = rooms(r["Subject rooms/beds/baths"])
        P = num(r["Sale price"])
        out.append({"id": r["Appraisal"], "town": a["Municipality"], "value": float(a["Value"]), "band": band(float(a["Value"])), "purpose": a["Purpose"],
            "appraiser": a["Appraiser"], "vdate": dt.date.fromisoformat(a["Value date"]), "comp": r["Comp"], "price": P, "miles": num(r["Miles"]),
            "months": num(r["Months before value date"]), "sold": r["Sold"], "sf": sf, "ssf": ss, "size": sf / ss - 1, "beds": b - sb if b and sb else None,
            "baths": ba - sba if ba and sba else None, "cond": cond_gap(r["Comp condition"], r["Subject condition"]),
            "cond_adj": num(r["Condition / upgrades"]) / P, "age_adj": num(r["Age"]) / P, "design_adj": num(r["Quality"]) / P, "scond": r["Subject condition"],
            "comp_ids": find(r["Comp"]), "sub_ids": find(r["Appraisal"]) if re.match(r"\d", r["Appraisal"]) else set(), "ppsf": P / sf})
    # settle parcels: subject by municipality, comp by sale month + price, else nearest to the printed distance
    from collections import defaultdict
    g = defaultdict(list)
    for x in out: g[x["id"]].append(x)
    for xs in g.values():
        for x in xs:
            best = None
            for pid in x["comp_ids"]:
                for d, pr, desc in C.SP.get(pid, []):
                    if x["sold"][:2] == "20" and abs((d.year - int(x["sold"][:4])) * 12 + d.month - int(x["sold"][5:7])) <= 3 and abs(pr - x["price"]) <= .03 * x["price"]:
                        best = (pid, d, desc)
            x["cpid"], x["cdate"], x["cdesc"] = best or (None, None, None)
        ids = xs[0]["sub_ids"]
        cand = [i for i in ids if norm(muni_name(C.P[i]["muni"]) or "")[:6] == norm(xs[0]["town"])[:6]] or list(ids)
        sub = cand[0] if len(cand) == 1 else None
        if not sub and len(cand) > 1:
            import math
            def e(i):
                xy = C.XY.get(i); s = 0
                for x in xs:
                    q = C.XY.get(x["cpid"]) if x["cpid"] else None
                    if xy and q and x["miles"] is not None: s += abs(math.hypot((xy[0]-q[0])*69, (xy[1]-q[1])*52.6) - x["miles"])
                return s
            sub = min(cand, key=e)
        for x in xs: x["spid"] = sub
        for x in xs:
            if not x["cpid"] and len(x["comp_ids"]) == 1: x["cpid_loose"] = next(iter(x["comp_ids"]))
    return out
