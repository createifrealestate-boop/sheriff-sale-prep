"""Monthly area model for the CRM's Market insights page and Area map (open-work item 5).

Where single-family BRRRR cash-flows in Allegheny County and at what buy price, per area (117 municipalities +
Pittsburgh neighborhoods), from the county records (scripts/county.py cache), the Coldwell Banker sweep
(state/broker_sweep/listings.jsonl), HUD SAFMR rents calibrated to Zillow, Census ACS and the CRM's crime/school scores.
Consolidates the Dec 3 2026 session scripts in analysis/areas/ (join, areas, grade, supply, offers).

Writes state/areas/: areas.json (one row per area, sent to the CRM's AreaInsight entity), summary.json (sale-to-asking
tables + run info, sent as one AreaInsightRun), areas.csv (same rows, flat), area_boundaries.geojson (map polygons keyed
by area; uploaded to the CRM as an asset when boundaries change).
Windows roll with the run date: county sales 30 months, flips 35 months, house sales 12 months, sweep sales = the
broker site's last 6 months. Needs shapely + pyproj (Pittsburgh ACS by tract overlap).
Usage: python3 scripts/area_insights.py [--today YYYY-MM-DD]"""
import sys, json, re, statistics as st, datetime as dt, csv
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
from shapely.geometry import shape, Point
from shapely.ops import unary_union
import county as CO, deal as D, broker_sweep as B, area_lookup as AL

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "areas"
# School scores 0-100 (scripts/school_scores.py, state test results) with the Niche grade
SCHOOL = {r["name"]: (r["score"], r["niche_grade"]) for r in json.load(open(ROOT / "state/schools/scores.json"))["rows"]}

# Safety scores: state/crime/scores.json (scripts/crime_scores.py, every 3 months; same numbers as the CRM's crime map)
_crime = [r for r in json.load(open(ROOT / "state/crime/scores.json"))["rows"] if r["score"] is not None]
CRIME_PGH = {r["name"]: r["score"] for r in _crime if r["location_type"] != "Municipality"}
CRIME_MUNI = {r["name"]: r["score"] for r in _crime if r["location_type"] == "Municipality"}
CRIME_EST = {r["name"] for r in _crime if r["location_type"] == "Municipality" and r["estimated"]}

TODAY = dt.date.fromisoformat(sys.argv[sys.argv.index("--today") + 1]) if "--today" in sys.argv else dt.date.today()


def months_back(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    return dt.date(y, m + 1, 1)


SALES_FROM = months_back(TODAY, 30)   # Dec 2026 -> Jun 2024 (the deep dive's window)
FLIPS_FROM = months_back(TODAY, 35)   # Dec 2026 -> Jan 2024
YEAR_FROM = months_back(TODAY, 12)    # Dec 2026 -> Dec 2025
IO = "interest-only"


def nz(x, nd=None):
    """JSON-safe number (None for NaN)."""
    if x is None:
        return None
    try:
        if isinstance(x, (bool, np.bool_)):
            return bool(x)
        f = float(x)
    except (TypeError, ValueError):
        return x
    if f != f:
        return None
    if nd is None and f.is_integer():
        return int(f)
    return round(f, nd) if nd is not None else (int(round(f)) if abs(f) >= 100 else round(f, 4))


# ---------------------------------------------------------------- load
C = CO.County()
SAFMR = json.load(open(ROOT / "state/onmarket/hud_safmr.json"))
ACS = json.load(open(ROOT / "reference/acs_allegheny.json"))
OM = json.load(open(ROOT / "state/onmarket/listings.json"))["listings"]


def area_of_pid(pid):
    p = C.P[pid]
    xy = C.XY.get(pid) if C.XY else None
    return AL.area_of(p["muni"], *(xy if xy else (None, None)))


AREA = {pid: area_of_pid(pid) for pid in C.P}
print("parcels placed:", len(AREA), "unplaced Pittsburgh:", sum(1 for a in AREA.values() if a[0].endswith("(unplaced)")))

# ---------------------------------------------------------------- parcel stats
par = defaultdict(lambda: {"n": 0, "home": 0, "multi": 0, "muni": None, "school": defaultdict(int), "zip": defaultdict(int), "yr": [], "pids": []})
for pid, p in C.P.items():
    s = par[AREA[pid][0]]
    s["n"] += 1
    s["home"] += p["homestead"]
    s["multi"] += p["units"] > 1
    if p["yr"]:
        s["yr"].append(p["yr"])
    s["muni"] = s["muni"] or p["muni"]
    s["school"][p["school"]] += 1
    s["zip"][p["zip"]] += 1
    if len(s["pids"]) < 400:
        s["pids"].append(pid)

# ---------------------------------------------------------------- county sales
sales, sales2, sfr12 = defaultdict(list), defaultdict(list), defaultdict(list)
for pid, ss in C.SP.items():
    p = C.P[pid]
    a = AREA[pid][0]
    for d_, price, desc in ss:
        if desc not in CO.MARKET or price < 10000:
            continue
        if d_ >= SALES_FROM:
            sales[a].append({"price": price, "sqft": p["sqft"], "tax": D.property_tax(p)[0]})
            if p["units"] == 2:
                sales2[a].append({"price": price, "sqft": p["sqft"], "tax": D.property_tax(p)[0]})
        if d_ >= YEAR_FROM and p["units"] == 1:
            sfr12[a].append(price)
flips = defaultdict(list)
for f in C.flips:
    if f["buy_d"] >= FLIPS_FROM:
        flips[AREA[f["pid"]][0]].append(f)

# ---------------------------------------------------------------- broker sweep joined to parcels
L = B.load()
rows = []
for pid, r in L.items():
    f = B.facts(r, TODAY.isoformat())
    par_id = C.match(r.get("line1") or "", r.get("zip"))
    p = C.P.get(par_id) if par_id else None
    if not p:
        continue
    rows.append({**f, "parid": par_id, "area": AREA[par_id][0], "units": p["units"], "fmv": p["fmv"], "cond": p["cond"]})
SW = pd.DataFrame(rows)
print("sweep listings matched to parcels:", len(SW), "of", len(L))

# ---------------------------------------------------------------- rents
zr = []
for z, r in OM.items():
    b = r.get("beds")
    if r.get("rent_zestimate") and r.get("zip") in SAFMR["zips"] and b:
        zr.append(r["rent_zestimate"] / SAFMR["zips"][r["zip"]][min(int(b), 4)])
ZCAL = st.median(zr) if zr else 1.0
print(f"Zillow rent / SAFMR on {len(zr)} listings: median {ZCAL:.2f}")
om_area = defaultdict(list)
for z, r in OM.items():
    pidm = C.match(r.get("line1") or "", r.get("zip"))
    if pidm and r.get("rent_zestimate") and r.get("beds") == 3:
        om_area[AREA[pidm][0]].append(r["rent_zestimate"])


def safmr(area, beds):
    zs = par[area]["zip"]
    tot = sum(n for z, n in zs.items() if z in SAFMR["zips"])
    if not tot:
        return SAFMR["metro"][beds]
    return sum(SAFMR["zips"][z][beds] * n for z, n in zs.items() if z in SAFMR["zips"]) / tot


# ---------------------------------------------------------------- ACS (municipality row; Pittsburgh: 2020 tracts by overlap)
TR_URL = "https://data.wprdc.org/dataset/93634185-1779-45dd-a593-c8e8aba3f95b/resource/83b2018d-70e5-4bad-b99d-89781f7425ed/download/data.geojson"
TR_FILE = ROOT / "cache" / "tracts2020.geojson"
if not TR_FILE.exists():
    import urllib.request
    TR_FILE.parent.mkdir(exist_ok=True)
    urllib.request.urlretrieve(TR_URL, TR_FILE)
from pyproj import Transformer  # noqa: E402
import shapely  # noqa: E402
_tf = Transformer.from_crs("EPSG:2272", "EPSG:4326", always_xy=True)


def _to_ll(g):
    return shapely.transform(g, lambda c: np.column_stack(_tf.transform(c[:, 0], c[:, 1])))


T20P = []
for f in json.load(open(TR_FILE))["features"]:
    g = shape(f["geometry"])
    T20P.append((_to_ll(g) if abs(g.bounds[0]) > 360 else g, f["properties"]["GEOID"]))
NBG = {f["properties"]["hood"]: shape(f["geometry"]) for f in json.load(open(ROOT / "reference/pgh_neighborhoods.geojson"))["features"]}
MUG = json.load(open(ROOT / "reference/allegheny_munis.geojson"))["features"]
ACS_KEYS = ("rent_median", "rent_2br", "rent_3br", "value_median", "income_median", "renter_share", "poverty", "vacancy")


def acs_for(area, kind):
    if kind == "Municipality":
        nm = D._norm_muni(area)
        for g, rec in ACS["munis"].items():
            if D._norm_muni(rec["name"]) == nm:
                return rec
        return {}
    hp = NBG.get(area.split(": ", 1)[1])
    if hp is None:
        return {}
    w = {gid: tp.intersection(hp).area for tp, gid in T20P if tp.intersects(hp)}
    out = {}
    for k in ACS_KEYS:
        num = den = 0.0
        for gid, a in w.items():
            v = (ACS["tracts"].get(gid) or {}).get(k)
            if v is not None and a > 0:
                num += v * a
                den += a
        out[k] = num / den if den else None
    return out


def crime_for(area, kind):
    if kind == "Pittsburgh neighborhood":
        return CRIME_PGH.get(area.split(": ", 1)[1]), False
    nm = D._norm_muni(par[area]["muni"])
    for k, v in CRIME_MUNI.items():
        if D._norm_muni(k) == nm:
            return v, k in CRIME_EST
    return None, False


def school_for(area):
    sd = max(par[area]["school"].items(), key=lambda kv: kv[1])[0]
    k = re.sub(r"[^a-z]", "", sd.lower().replace("twp", "").replace("boro", "").replace("area", "").replace("township", "").replace("borough", ""))
    for name, v in SCHOOL.items():
        nk = re.sub(r"[^a-z]", "", name.lower().replace("township", "").replace("borough", "").replace("area", "").replace("city", "").replace(".", ""))
        if nk and (nk == k or nk.startswith(k) or k.startswith(nk)):
            return sd, v[0], v[1]
    if "pittsburgh" in k:
        return sd, SCHOOL["Pittsburgh Public Schools"][0], "B-"
    return sd, None, None


# ---------------------------------------------------------------- BRRRR at the pipeline's rules
def brrrr(arv, rent, tax, sqft, level="Medium", kind="any"):
    """kind: any | fixed (30/15-yr amortizing only) | io (5-yr interest-only only)."""
    passing, allopts = D.refi_options(arv, rent, tax)
    keep = (lambda o: True) if kind == "any" else (lambda o: (IO in o["loan_type"]) == (kind == "io"))
    passing, allopts = [o for o in passing if keep(o)], [o for o in allopts if keep(o)]
    rehab = D.rehab_for(sqft, arv, level)
    if not passing:
        best = max(allopts, key=lambda o: o["cash_flow"])
        return {"ok": False, "cf": best["cash_flow"], "rehab": rehab, "ltv": best["ltv"], "points": best["points"],
                "loan_type": best["loan_type"], "rate": best["rate"], "payment": best["payment"], "dscr": best["dscr"], "loan": best["refi_loan"]}
    refi = passing[0]
    mao = {}
    for t in (0, 20000):
        try:
            mao[t] = round(D._solve(lambda P: D.brrrr_at(P, arv, rehab, 0, refi)["cash_left"], t, True))
        except Exception:
            mao[t] = None
    return {"ok": True, "cf": refi["cash_flow"], "ltv": refi["ltv"], "points": refi["points"], "loan_type": refi["loan_type"],
            "rate": refi["rate"], "payment": refi["payment"], "dscr": refi["dscr"], "loan": refi["refi_loan"], "rehab": rehab,
            "mao0": mao[0], "mao20": mao[20000]}


def slim(b):
    return {k: nz(v, 2 if k in ("dscr", "rate") else None) for k, v in b.items()}


# ---------------------------------------------------------------- per area
OPEN = ["Active", "Contingent", "Sale Pending", "Coming Soon"]
A = []
for a, s in par.items():
    if s["n"] < 150 or a.endswith("(unplaced)"):
        continue
    kind = "Pittsburgh neighborhood" if a.startswith("Pittsburgh:") else "Municipality"
    sl = sales[a]
    pr = sorted(x["price"] for x in sl)
    if len(pr) < 15:
        continue
    q = lambda f: pr[min(len(pr) - 1, int(f * len(pr)))]  # noqa: E731
    sq = [x["sqft"] for x in sl if x["sqft"]]
    taxes = [x["tax"] for x in sl if x["tax"]]
    fl = flips[a]
    sub = SW[SW.area == a] if len(SW) else SW
    sold = sub[(sub.status == "Sold") & sub.sale_to_ask.notna() & sub.sale_to_ask.between(0.3, 2)]
    act = sub[sub.status.isin(OPEN)]
    a_open = act[act.status == "Active"]
    acs = acs_for(a, kind)
    crime, crime_est = crime_for(a, kind)
    sd, sch, sch_g = school_for(a)
    s3, s2 = safmr(a, 3), safmr(a, 2)
    zl = om_area.get(a, [])
    rent3 = round(st.median(zl) * 0.5 + s3 * ZCAL * 0.5) if len(zl) >= 3 else round(s3 * ZCAL)
    arv_flip = st.median([f["sale"] for f in fl]) if len(fl) >= 4 else None
    arv = arv_flip or q(0.75)
    buy = st.median([f["buy"] for f in fl]) if len(fl) >= 4 else q(0.2)
    tax = st.median(taxes) if taxes else None
    sqft = st.median(sq) if sq else 1200
    b_any, b_fix, b_io = brrrr(arv, rent3, tax, sqft), brrrr(arv, rent3, tax, sqft, kind="fixed"), brrrr(arv, rent3, tax, sqft, kind="io")
    c_any, c_fix = brrrr(arv, rent3, tax, sqft, "Cosmetic"), brrrr(arv, rent3, tax, sqft, "Cosmetic", "fixed")
    b85 = brrrr(arv, rent3 * 0.85, tax, sqft)
    dx = None
    s2l = sales2[a]
    if len(s2l) >= 8:
        p2 = sorted(x["price"] for x in s2l)
        q2 = lambda f: p2[min(len(p2) - 1, int(f * len(p2)))]  # noqa: E731
        rent_dx = round(2 * s2 * ZCAL)
        tax2 = st.median([x["tax"] for x in s2l if x["tax"]] or [tax or 2400])
        sq2 = st.median([x["sqft"] for x in s2l if x["sqft"]] or [2000])
        bd, bdf = brrrr(q2(0.75), rent_dx, tax2, sq2), brrrr(q2(0.75), rent_dx, tax2, sq2, kind="fixed")
        dx = {"sales": len(p2), "p20": q2(0.2), "median": q2(0.5), "arv": q2(0.75), "rent": rent_dx, "tax": nz(tax2),
              "refi_any": bd["ok"], "refi_fixed": bdf["ok"], "cf": nz(bd["cf"]), "max_any": bd.get("mao20"), "max_fixed": bdf.get("mao20"),
              "loan_type": bd["loan_type"], "ltv": bd["ltv"]}
    sfr_sales = sfr12[a]
    max_any = b_any.get("mao20")
    open_sfr = a_open[a_open.units == 1] if len(a_open) else a_open
    A.append({
        "area_key": a, "name": a.split(": ", 1)[1] if kind != "Municipality" else a, "kind": kind, "muni_raw": s["muni"],
        "homes": s["n"], "owner_occ": s["home"] / s["n"], "multi_share": s["multi"] / s["n"],
        "year_built": st.median(s["yr"]) if s["yr"] else None,
        "sales_30m": len(pr), "sale_p20": q(0.2), "sale_med": q(0.5), "sale_p75": q(0.75), "sqft_med": sqft,
        "ppsf_med": st.median([x["price"] / x["sqft"] for x in sl if x["sqft"] and x["sqft"] > 400]) if sq else None,
        "under100_share": sum(x < 100000 for x in pr) / len(pr),
        "flips_n": len(fl), "flip_buy_med": st.median([f["buy"] for f in fl]) if fl else None,
        "flip_sale_med": st.median([f["sale"] for f in fl]) if fl else None,
        "tax_med": tax, "rent2": round(s2 * ZCAL), "rent3": rent3, "safmr3": round(s3), "zillow3_n": len(zl),
        "acs_rent3": acs.get("rent_3br"), "acs_rent": acs.get("rent_median"), "acs_value": acs.get("value_median"),
        "income": acs.get("income_median"), "renter_share": acs.get("renter_share"), "poverty": acs.get("poverty"), "vacancy": acs.get("vacancy"),
        "crime": crime, "crime_est": crime_est, "school_district": sd, "school_score": sch, "school_niche": sch_g,
        "cb_sold": len(sold), "cb_sale_to_ask": sold.sale_to_ask.median() if len(sold) else None,
        "cb_le90": (sold.sale_to_ask <= 0.9).mean() if len(sold) else None,
        "cb_days": sold.days_on_market.median() if len(sold) else None,
        "cb_active": len(a_open), "cb_pending": len(act) - len(a_open),
        "cb_cut_share": (a_open.price_cuts.fillna(0) > 0).mean() if len(a_open) else None,
        "months_supply": round(len(a_open) / (len(sold) / 6), 1) if len(sold) else None,
        "arv": arv, "arv_src": "flip resales" if arv_flip else "75th pct sale", "low_buy": buy,
        "low_buy_src": "flip buys" if len(fl) >= 4 else "20th pct sale",
        "tax_to_rent": tax / 12 / rent3 if tax else None, "rent_to_arv": rent3 / arv, "rent_to_sale": rent3 / q(0.5),
        "refi_any": b_any["ok"], "refi_fixed": b_fix["ok"], "refi_io": b_io["ok"], "cf_refi": b_any["cf"],
        "max_any_med": max_any, "max_any_light": c_any.get("mao20"), "max_fixed_med": b_fix.get("mao20"), "max_fixed_light": c_fix.get("mao20"),
        "rent15_ok": bool(b85["ok"]),
        "sales_12m": len(sfr_sales), "sold_under_max_12m": sum(1 for x in sfr_sales if max_any and b_any["ok"] and x <= max_any),
        "active_sfr": len(open_sfr), "active_under_max": int((open_sfr.last_ask <= max_any).sum()) if max_any and b_any["ok"] and len(open_sfr) else 0,
        "brrrr": {"fixed": slim(b_fix), "io": slim(b_io), "any": slim(b_any), "light_any": slim(c_any), "rent_minus15": slim(b85)},
        "duplex": dx,
    })
A = pd.DataFrame(A)
print(len(A), "areas;", A.kind.value_counts().to_dict())


# ---------------------------------------------------------------- investor class A-D (grade.py)
def wpct(s, w):
    v = s.astype(float)
    order = v[v.notna()].sort_values()
    ww = w[order.index]
    pct = (ww.cumsum() - ww / 2) / ww.sum() * 100
    out = pd.Series(np.nan, index=s.index)
    out[order.index] = pct
    return out


w = A.homes.astype(float)
A["p_price"] = wpct(np.log(A.sale_med.astype(float)), w)
A["p_income"] = wpct(A.income, w)
A["p_poverty"] = 100 - wpct(A.poverty, w)
A["p_owner"] = wpct(A.owner_occ, w)
A["p_school"] = wpct(A.school_score, w)
A["p_crime"] = np.nan
for k in A.kind.unique():
    m = A.kind == k
    c = A.loc[m, "crime"].astype(float).where(A.loc[m, "crime"].astype(float) > -1000)
    A.loc[m, "p_crime"] = wpct(c, w[m])
W = {"p_price": 0.30, "p_income": 0.20, "p_poverty": 0.10, "p_owner": 0.15, "p_school": 0.10, "p_crime": 0.15}
A["class_score"] = sum(A[k].fillna(0) * v for k, v in W.items()) / sum(A[k].notna() * v for k, v in W.items())
A["class_pct"] = wpct(A.class_score, w)
BANDS = [(88, "A"), (75, "B+"), (60, "B"), (48, "B-"), (36, "C+"), (24, "C"), (12, "C-"), (0, "D")]
A["class"] = A.class_pct.map(lambda p: next(g for t, g in BANDS if p >= t))
A["student_area"] = A.area_key.isin(["Pittsburgh: South Oakland", "Pittsburgh: Central Oakland", "Pittsburgh: West Oakland", "Pittsburgh: North Oakland"])


def verdict(r):
    if not r.refi_any:
        return "Refi fails at area prices"
    if r.max_any_med is None or r.max_any_med != r.max_any_med or r.max_any_med <= 15000:
        return "Too cheap to refi"
    gap = r.max_any_med - r.low_buy
    if gap >= 10000:
        return "Cash-flow zone"
    if gap >= -15000:
        return "Possible with a discount"
    return "Thin: buys trade above BRRRR max"


A["verdict"] = A.apply(verdict, axis=1)
CLASSES = ["A", "B+", "B", "B-", "C+", "C", "C-", "D"]
print(A["class"].value_counts().reindex(CLASSES).to_dict())
print(A.verdict.value_counts().to_dict())
print("refi on 30-yr/15-yr fixed:", int(A.refi_fixed.sum()), "any refi:", int(A.refi_any.sum()), "rent -15%:", int(A.rent15_ok.sum()))

# ---------------------------------------------------------------- sale-to-asking tables (offers.py)
S = SW[(SW.status == "Sold") & SW.sale_to_ask.between(0.3, 2)].copy() if len(SW) else SW
S = S.merge(A[["area_key", "class"]], left_on="area", right_on="area_key", how="left")


def table(df, col, bins, labels, name):
    df = df.copy()
    df["g"] = pd.cut(df[col], bins, labels=labels)
    out = []
    for i, (lab, g) in enumerate(df.groupby("g", observed=False)):
        if not len(g):
            continue
        out.append({name: str(lab), "order": i, "sales": int(len(g)), "typical_sale_pct": round(g.sale_to_ask.median() * 100, 1),
                    "share_le90_pct": round((g.sale_to_ask <= 0.9).mean() * 100, 1), "share_le80_pct": round((g.sale_to_ask <= 0.8).mean() * 100, 1),
                    "sale_pct_first_ask": round(g.sale_to_original.median() * 100, 1) if g.sale_to_original.notna().any() else None})
    return out


by_price = table(S, "last_ask", [0, 50e3, 100e3, 150e3, 200e3, 350e3, 1e12],
                 ["Under $50k", "$50–100k", "$100–150k", "$150–200k", "$200–350k", "$350k+"], "asking_price")
U = S[S.last_ask < 150e3].copy()
U["days"] = U.days_on_market - 30
by_days = table(U, "days", [-1e9, 14, 30, 60, 90, 180, 1e9], ["Under 2 weeks", "2–4 weeks", "1–2 months", "2–3 months", "3–6 months", "6 months +"], "time_on_market")
by_cuts = table(U.assign(c=U.price_cuts.fillna(0)), "c", [-1, 0, 1, 2, 99], ["No cuts", "1 cut", "2 cuts", "3+ cuts"], "price_cuts")
U["over"] = U.last_ask / U.fmv
by_assessed = table(U, "over", [0, 1.0, 1.5, 2.0, 3.0, 99], ["At or under assessed", "1–1.5× assessed", "1.5–2×", "2–3×", "3×+"], "ask_vs_assessed")
by_class = table(U.assign(ci=U["class"].map(lambda c: CLASSES.index(c) if c in CLASSES else None)), "ci",
                 [-0.5 + i for i in range(len(CLASSES) + 1)], CLASSES, "class")

# ---------------------------------------------------------------- write
OUT.mkdir(parents=True, exist_ok=True)
KEEP = ["area_key", "name", "kind", "class", "class_pct", "verdict", "refi_fixed", "refi_any", "refi_io", "rent15_ok", "student_area",
        "low_buy", "low_buy_src", "sale_p20", "sale_med", "sale_p75", "arv", "arv_src", "sqft_med", "ppsf_med", "rent2", "rent3",
        "safmr3", "acs_rent3", "acs_rent", "acs_value", "tax_med", "tax_to_rent", "rent_to_arv", "rent_to_sale", "cf_refi",
        "max_any_med", "max_any_light", "max_fixed_med", "max_fixed_light", "sales_12m", "sold_under_max_12m", "sales_30m",
        "under100_share", "flips_n", "flip_buy_med", "flip_sale_med", "cb_sold", "cb_sale_to_ask", "cb_le90", "cb_days",
        "cb_active", "cb_pending", "cb_cut_share", "months_supply", "active_sfr", "active_under_max", "income", "poverty",
        "renter_share", "vacancy", "owner_occ", "multi_share", "year_built", "crime", "crime_est", "school_district",
        "school_score", "school_niche", "homes", "p_price", "p_income", "p_poverty", "p_owner", "p_school", "p_crime"]
recs = []
for _, r in A.sort_values("class_pct", ascending=False).iterrows():
    o = {k: nz(r[k]) if not isinstance(r[k], str) else r[k] for k in KEEP}
    for k in ("class_pct", "p_price", "p_income", "p_poverty", "p_owner", "p_school", "p_crime", "cb_sale_to_ask", "cb_le90",
              "cb_cut_share", "tax_to_rent", "rent_to_arv", "rent_to_sale", "owner_occ", "multi_share", "under100_share", "school_score"):
        o[k] = nz(r[k], 4)
    o["brrrr"], o["duplex"] = r["brrrr"], (r["duplex"] if isinstance(r["duplex"], dict) else None)
    recs.append(o)
json.dump(recs, open(OUT / "areas.json", "w"), indent=0, default=str)
with open(OUT / "areas.csv", "w", newline="") as fh:
    wcsv = csv.DictWriter(fh, fieldnames=KEEP)
    wcsv.writeheader()
    for o in recs:
        wcsv.writerow({k: o[k] for k in KEEP})
summary = {"run_date": TODAY.isoformat(), "county_data": C.built, "areas": len(recs), "zillow_rent_cal": round(ZCAL, 3),
           "windows": {"county_sales_from": SALES_FROM.isoformat(), "flips_from": FLIPS_FROM.isoformat(), "house_sales_from": YEAR_FROM.isoformat()},
           "sweep_sold": int(len(S)), "sweep_matched": int(len(SW)),
           "offer_by_price": by_price, "offer_by_days": by_days, "offer_by_cuts": by_cuts, "offer_by_assessed": by_assessed, "offer_by_class": by_class}
json.dump(summary, open(OUT / "summary.json", "w"), indent=1)

# map polygons keyed by area: Pittsburgh neighborhoods as drawn; municipalities by the polygon holding most of their parcels
feats = []
keys = set(A.area_key)
for h, g in NBG.items():
    if "Pittsburgh: " + h in keys:
        feats.append({"type": "Feature", "properties": {"area_key": "Pittsburgh: " + h}, "geometry": g.__geo_interface__})
mpolys = [(f["properties"]["label"], shape(f["geometry"])) for f in MUG]  # label: names repeat (Elizabeth borough/township)
used, muni_map = set(), {}
for a in A[A.kind == "Municipality"].area_key:
    votes = defaultdict(int)
    for pid in par[a]["pids"]:
        xy = C.XY.get(pid) if C.XY else None
        if xy:
            pt = Point(xy[1], xy[0])
            for nm, g in mpolys:
                if g.contains(pt):
                    votes[nm] += 1
                    break
    if votes:
        nm = max(votes, key=votes.get)
        used.add(nm)
        muni_map[nm] = a
        g = next(g for n, g in mpolys if n == nm)
        feats.append({"type": "Feature", "properties": {"area_key": a}, "geometry": g.__geo_interface__})
    else:
        print("no polygon for", a)
for nm, g in mpolys:  # towns too small to model: drawn grey on the map
    if nm not in used and not nm.upper().startswith("PITTSBURGH"):
        feats.append({"type": "Feature", "properties": {"area_key": None, "label": nm}, "geometry": g.__geo_interface__})
json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "area_boundaries.geojson", "w"), separators=(",", ":"))

json.dump(muni_map, open(OUT / "muni_polygons.json", "w"), indent=0)  # WPRDC label -> area_key (CRM map build)
print("wrote", OUT, len(recs), "areas,", len(feats), "map shapes")
