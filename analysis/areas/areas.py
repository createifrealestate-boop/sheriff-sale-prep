"""Area-level cash-flow model for Allegheny County (Pittsburgh neighborhoods + other municipalities)."""
import sys, json, re, statistics as st, datetime as dt
from collections import defaultdict
sys.path.insert(0, "/home/claude/sheriff-sale-prep/scripts")
sys.path.insert(0, "/home/claude/analysis")
import numpy as np, pandas as pd
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
import county as CO, deal as D
from crm_scores import CRIME_MUNI, CRIME_EST, CRIME_PGH, SCHOOL

REPO = "/home/claude/sheriff-sale-prep"
C = CO.County()
SAFMR = json.load(open(f"{REPO}/state/onmarket/hud_safmr.json"))
ACS = json.load(open(f"{REPO}/reference/acs_allegheny.json"))
OM = json.load(open(f"{REPO}/state/onmarket/listings.json"))["listings"]

# ---------------------------------------------------------------- area of each parcel
G = json.load(open("/home/claude/analysis/pgh_nb.geojson"))
polys = [shape(f["geometry"]) for f in G["features"]]
hood_of = [f["properties"]["hood"] for f in G["features"]]
hood_tracts = defaultdict(set)
for f in G["features"]:
    hood_tracts[f["properties"]["hood"]].add(f["properties"]["tractce10"])
tree = STRtree(polys)


def muni_name(m):
    x = re.search(r"ward\s*-\s*(.+)$", m or "", re.I)
    base = (x.group(1) if x else m or "").strip()
    base = base.title().replace("Mckeesport", "McKeesport").replace("Mckees", "McKees")
    return base


def area_of(pid):
    p = C.P[pid]
    m = p["muni"]
    if "PITTSBURGH" in m.upper():
        xy = C.XY.get(pid)
        if xy:
            pt = Point(xy[1], xy[0])
            for i in tree.query(pt):
                if polys[i].contains(pt):
                    return "Pittsburgh: " + hood_of[i], "Pittsburgh neighborhood"
        return "Pittsburgh: (unplaced)", "Pittsburgh neighborhood"
    return muni_name(m), "Municipality"


AREA = {}
for pid in C.P:
    AREA[pid] = area_of(pid)
print("areas assigned", len(AREA))
import pickle; pickle.dump(AREA, open("/home/claude/analysis/area_map.pkl","wb"))

# ---------------------------------------------------------------- parcel stats
par = defaultdict(lambda: {"n": 0, "home": 0, "fmv": [], "multi": 0, "muni": None, "school": defaultdict(int), "zip": defaultdict(int), "yr": []})
for pid, p in C.P.items():
    a, _ = AREA[pid]
    s = par[a]
    s["n"] += 1
    s["home"] += p["homestead"]
    s["multi"] += p["units"] > 1
    if p["fmv"]:
        s["fmv"].append(p["fmv"])
    if p["yr"]:
        s["yr"].append(p["yr"])
    s["muni"] = s["muni"] or p["muni"]
    s["school"][p["school"]] += 1
    s["zip"][p["zip"]] += 1

# ---------------------------------------------------------------- county sales (market, 1-4 units, Jun 2024 - now)
LO = dt.date(2024, 6, 1)
sales = defaultdict(list)
for pid, ss in C.SP.items():
    for d_, price, desc in ss:
        if desc in CO.MARKET and d_ >= LO and price >= 10000:
            p = C.P[pid]
            sales[AREA[pid][0]].append({"price": price, "sqft": p["sqft"], "tax": D.property_tax(p)[0], "fmv": p["fmv"], "pid": pid})
sales2 = defaultdict(list)
for pid, ss in C.SP.items():
    p = C.P[pid]
    if p["units"] != 2:
        continue
    for d_, price, desc in ss:
        if desc in CO.MARKET and d_ >= LO and price >= 10000:
            sales2[AREA[pid][0]].append({"price": price, "sqft": p["sqft"], "tax": D.property_tax(p)[0]})
flips = defaultdict(list)
for f in C.flips:
    if f["buy_d"] >= dt.date(2024, 1, 1):
        flips[AREA[f["pid"]][0]].append(f)

# ---------------------------------------------------------------- Coldwell Banker sweep (joined in join.py)
df = pd.read_pickle("/home/claude/analysis/listings.pkl")
df = df[df.parid.notna()].copy()
df["area"] = df.parid.map(lambda x: AREA.get(x, (None,))[0])
df.to_pickle("/home/claude/analysis/listings_area.pkl")

# ---------------------------------------------------------------- rents
# Zillow rent estimates on On-Market listings vs HUD SAFMR (same listing, same bedrooms): calibration
zr = []
for z, r in OM.items():
    b = r.get("beds")
    if r.get("rent_zestimate") and r.get("zip") in SAFMR["zips"] and b:
        hud = SAFMR["zips"][r["zip"]][min(int(b), 4)]
        zr.append(r["rent_zestimate"] / hud)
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


T20 = json.load(open("/home/claude/analysis/tracts2020.geojson"))
from pyproj import Transformer
from shapely.ops import transform as _tf
_to_ll = Transformer.from_crs("EPSG:2272", "EPSG:4326", always_xy=True).transform  # PA South state plane ft -> lon/lat
T20P = [(_tf(_to_ll, shape(f["geometry"])), f["properties"]["GEOID"]) for f in T20["features"]]
HOODP = defaultdict(list)
for poly, h in zip(polys, hood_of):
    HOODP[h].append(poly)
ACS_KEYS = ("rent_median", "rent_2br", "rent_3br", "value_median", "income_median", "renter_share", "poverty", "vacancy")


def acs_for(area, kind):
    """Municipalities: the county-subdivision row. Pittsburgh neighborhoods: 2020 tracts weighted by overlap area."""
    if kind == "Municipality":
        nm = D._norm_muni(area)
        for g, rec in ACS["munis"].items():
            if D._norm_muni(rec["name"]) == nm:
                return rec
        return None
    hood = area.split(": ", 1)[1]
    parts = HOODP.get(hood)
    if not parts:
        return None
    w = defaultdict(float)
    for hp in parts:
        for tp, gid in T20P:
            if tp.intersects(hp):
                a = tp.intersection(hp).area
                if a > 0:
                    w[gid] += a
    out = {}
    for k in ACS_KEYS:
        num = den = 0.0
        for gid, a in w.items():
            v = (ACS["tracts"].get(gid) or {}).get(k)
            if v is not None:
                num += v * a
                den += a
        out[k] = num / den if den else None
    return out


# ---------------------------------------------------------------- crime and schools
def crime_for(area, kind):
    if kind == "Pittsburgh neighborhood":
        h = area.split(": ", 1)[1]
        alias = {"Mt. Oliver": "Mt. Oliver"}
        return CRIME_PGH.get(h) if h in CRIME_PGH else CRIME_PGH.get(alias.get(h, h)), False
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
def brrrr(arv, rent, tax, sqft, level="Medium"):
    passing, allopts = D.refi_options(arv, rent, tax)
    rehab = D.rehab_for(sqft, arv, level)
    if not passing:
        best = max(allopts, key=lambda o: o["cash_flow"])
        return {"refi_ok": False, "cf": best["cash_flow"], "rehab": rehab}
    refi = passing[0]
    mao = {}
    for t in (0, 20000):
        try:
            mao[t] = round(D._solve(lambda P: D.brrrr_at(P, arv, rehab, 0, refi)["cash_left"], t, True))
        except Exception:
            mao[t] = None
    # the 75% / 30yr structure for the reported cash flow when it passes, else the best passing
    return {"refi_ok": True, "cf": refi["cash_flow"], "ltv": refi["ltv"], "loan_type": refi["loan_type"], "rehab": rehab,
            "mao0": mao[0], "mao20": mao[20000], "dscr": refi["dscr"]}


rows = []
for a, s in par.items():
    if s["n"] < 150:
        continue
    kind = "Pittsburgh neighborhood" if a.startswith("Pittsburgh:") else "Municipality"
    sl = sales[a]
    pr = sorted(x["price"] for x in sl)
    if len(pr) < 15:
        continue
    q = lambda f: pr[min(len(pr) - 1, int(f * len(pr)))]
    sq = [x["sqft"] for x in sl if x["sqft"]]
    taxes = [x["tax"] for x in sl if x["tax"]]
    fl = flips[a]
    sub = df[df.area == a]
    sold = sub[(sub.status == "Sold") & sub.sale_to_ask.notna() & (sub.sale_to_ask.between(0.3, 2))]
    act = sub[sub.status.isin(["Active", "Contingent", "Sale Pending", "Coming Soon"])]
    a_open = act[act.status == "Active"]
    acs = acs_for(a, kind) or {}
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
    b = brrrr(arv, rent3, tax, sqft)
    bc = brrrr(arv, rent3, tax, sqft, "Cosmetic")
    s2l = sales2[a]
    dx = {}
    if len(s2l) >= 8:
        p2 = sorted(x["price"] for x in s2l)
        q2 = lambda f: p2[min(len(p2) - 1, int(f * len(p2)))]
        rent_dx = round(2 * s2 * ZCAL)
        tax2 = st.median([x["tax"] for x in s2l if x["tax"]] or [tax or 2400])
        sq2 = st.median([x["sqft"] for x in s2l if x["sqft"]] or [2000])
        bd = brrrr(q2(0.75), rent_dx, tax2, sq2)
        dx = {"dx_n": len(p2), "dx_p20": q2(0.2), "dx_med": q2(0.5), "dx_arv": q2(0.75), "dx_rent": rent_dx, "dx_tax": tax2,
              "dx_refi_ok": bd["refi_ok"], "dx_cf": bd["cf"], "dx_mao20": bd.get("mao20")}
    months_sold = 6
    rows.append({
        "area": a, "kind": kind, "muni_raw": s["muni"], "parcels": s["n"], "owner_occ": round(s["home"] / s["n"], 3),
        "multi_share": round(s["multi"] / s["n"], 3), "year_built": st.median(s["yr"]) if s["yr"] else None,
        "sales_n": len(pr), "sale_p20": q(0.2), "sale_med": q(0.5), "sale_p75": q(0.75), "sqft_med": sqft,
        "ppsf_med": st.median([x["price"] / x["sqft"] for x in sl if x["sqft"] and x["sqft"] > 400]) if sq else None,
        "under100_share": round(sum(x < 100000 for x in pr) / len(pr), 3),
        "flips_n": len(fl), "flip_buy_med": st.median([f["buy"] for f in fl]) if fl else None,
        "flip_sale_med": st.median([f["sale"] for f in fl]) if fl else None,
        "flip_rate": C.area.get(s["muni"], {}).get("rate") if kind == "Municipality" else None,
        "tax_med": tax, "safmr2": round(s2), "safmr3": round(s3), "zillow3_n": len(zl), "zillow3_med": st.median(zl) if zl else None,
        "rent3": rent3, "acs_rent": acs.get("rent_median"), "acs_rent3": acs.get("rent_3br"), "acs_value": acs.get("value_median"),
        "income": acs.get("income_median"), "renter_share": acs.get("renter_share"), "poverty": acs.get("poverty"), "vacancy": acs.get("vacancy"),
        "crime": crime, "crime_est": crime_est, "school_district": sd, "school_score": sch, "school_niche": sch_g,
        "cb_sold": len(sold), "cb_sale_to_ask": sold.sale_to_ask.median() if len(sold) else None,
        "cb_le90": (sold.sale_to_ask <= 0.9).mean() if len(sold) else None,
        "cb_days": sold.days_on_market.median() if len(sold) else None,
        "cb_active": len(a_open), "cb_pending": len(act) - len(a_open),
        "cb_cut_share": (a_open.price_cuts.fillna(0) > 0).mean() if len(a_open) else None,
        "months_supply": round(len(a_open) / (len(sold) / months_sold), 1) if len(sold) else None,
        "arv": arv, "arv_src": "flips" if arv_flip else "75th pct sale", "buy_typ": buy, "buy_src": "flip buys" if len(fl) >= 4 else "20th pct sale",
        "tax_to_rent": round(tax / 12 / rent3, 3) if tax else None, "rent_to_arv": round(rent3 / arv, 4),
        "rent_to_buy": round(rent3 / buy, 4) if buy else None,
        **{f"b_{k}": v for k, v in b.items()}, "c_mao20": bc.get("mao20"), **dx,
    })
A = pd.DataFrame(rows)
A.to_pickle("/home/claude/analysis/areas.pkl")
print(len(A), "areas;", A.kind.value_counts().to_dict())
print(A[["b_refi_ok"]].value_counts())
