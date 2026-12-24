"""Area model for Milwaukee and South Bend (item 12, first version): where single-family BRRRR cash-flows and at what buy
price, per neighborhood, with the same deal math and verdict as scripts/area_insights.py (Pittsburgh's 182 areas).

Areas: the neighborhood each parcel's record carries (Milwaukee: the city's neighborhoods; South Bend: the assessor's
neighborhood codes, grouped by place outside the city). Per area: county sales (30 months), flips (35 months),
buy price (median flip buy, else 20th percentile sale), ARV (median flip resale, else 75th percentile sale), rent (HUD
Small Area FMR by ZIP x the city's Zillow-to-HUD ratio, blended with Zillow rents of listings there), tax (the city's
rate on the assessment), BRRRR refi at the pipeline's rules, max buy price, supply from the broker sweep (when that
city's sweep has run) and the verdict.
Not in this version: per-area census, crime and school scores (crime and schools aren't on a scale that compares across
states, and the census tracts aren't joined to areas yet), so there is no A-D class grade.

Writes state/areas_<market>/areas.json and areas.csv; scripts/push_areas.py --market <market> sends them to the CRM.
With --outlines (once; boundaries rarely change) also outlines.geojson, the shapes behind the CRM's Area map.
Usage: MARKET=milwaukee COUNTY_CACHE=cache_milwaukee/county.pkl.gz python3 scripts/area_cities.py
"""
import csv, datetime as dt, json, statistics as st, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import area_lookup as AL, county as CO, deal as D, market  # noqa: E402

if market.DEFAULT:
    sys.exit("Pittsburgh uses scripts/area_insights.py")
ROOT = Path(__file__).resolve().parent.parent
MK = market.M
OUT = ROOT / "state" / f"areas_{market.KEY}"
TODAY = dt.date.today()
IO = "interest-only"


def months_back(d, n):
    y, m = divmod(d.year * 12 + d.month - 1 - n, 12)
    return dt.date(y, m + 1, 1)


SALES_FROM, FLIPS_FROM, YEAR_FROM = months_back(TODAY, 30), months_back(TODAY, 35), months_back(TODAY, 12)
C = CO.County()
ST_DIR = market.STATE_DIR
HUD = json.load(open(ST_DIR / "hud_safmr.json"))
OM = json.load(open(ST_DIR / "listings.json"))["listings"]
PER_1000 = MK["property_tax"]["per_1000"]


def area_of(pid):
    return AL.city_area(market.KEY, C.P[pid], *(C.XY.get(pid) or (None, None)))


AREA = {pid: area_of(pid) for pid in C.P}
par = defaultdict(lambda: {"n": 0, "home": 0, "multi": 0, "yr": [], "zip": defaultdict(int)})
for pid, p in C.P.items():
    s = par[AREA[pid]]
    s["n"] += 1
    s["home"] += bool(p.get("homestead"))
    s["multi"] += p["units"] > 1
    if p.get("yr"):
        s["yr"].append(p["yr"])
    s["zip"][p.get("zip")] += 1

sales, sfr12 = defaultdict(list), defaultdict(list)
for pid, ss in C.SP.items():
    p, a = C.P[pid], AREA[pid]
    for d_, price, desc in ss:
        if desc not in CO.MARKET or price < 10000:
            continue
        if d_ >= SALES_FROM and p["units"] == 1:
            sales[a].append({"price": price, "sqft": p["sqft"], "tax": round(p["fmv"] * PER_1000 / 1000) if p.get("fmv") else None})
        if d_ >= YEAR_FROM and p["units"] == 1:
            sfr12[a].append(price)
flips = defaultdict(list)
for f in C.flips:
    if f["buy_d"] >= FLIPS_FROM:
        flips[AREA[f["pid"]]].append(f)

# rents: Zillow / HUD ratio on this city's listings, and Zillow 3-bed rents per area
zr, om_area, om_open = [], defaultdict(list), defaultdict(list)
for z, r in OM.items():
    b, zp = r.get("beds"), str(r.get("zip") or "").zfill(5)
    if r.get("rent_zestimate") and zp in HUD["zips"] and b:
        zr.append(r["rent_zestimate"] / HUD["zips"][zp][min(int(b), 4)])
    pid = r.get("parid") or C.match(r.get("line1") or "", r.get("zip"))
    if pid in AREA:
        if r.get("rent_zestimate") and r.get("beds") == 3:
            om_area[AREA[pid]].append(r["rent_zestimate"])
        if r.get("status") == "active":
            om_open[AREA[pid]].append(r)
ZCAL = st.median(zr) if zr else 1.0
print(f"Zillow rent / HUD SAFMR on {len(zr)} listings: median {ZCAL:.2f}")

# broker sweep (sale-to-asking, days, supply), when this city's sweep has saved anything
SW = defaultdict(lambda: {"sold": [], "open": []})
try:
    import broker_sweep as B
    L = B.load()
    for r in L.values():
        f = B.facts(r, TODAY.isoformat())
        pid = C.match(r.get("line1") or "", r.get("zip"))
        if pid not in AREA:
            continue
        if f.get("status") == "Sold" and f.get("sale_to_ask") and 0.3 <= f["sale_to_ask"] <= 2:
            SW[AREA[pid]]["sold"].append(f)
        elif f.get("status") in ("Active", "Contingent", "Sale Pending", "Coming Soon"):
            SW[AREA[pid]]["open"].append(f)
    print("sweep listings:", len(L))
except Exception as e:  # noqa: BLE001
    L = {}
    print("no sweep data yet:", e)


def safmr(area, beds):
    zs = par[area]["zip"]
    tot = sum(n for z, n in zs.items() if z in HUD["zips"])
    if not tot:
        return HUD["metro"][beds] if HUD.get("metro") else None
    return sum(HUD["zips"][z][beds] * n for z, n in zs.items() if z in HUD["zips"]) / tot


def brrrr(arv, rent, tax, sqft, level="Medium", fixed=False):
    """fixed: only the 30/15-yr loans, not the 5-yr interest-only (as in area_insights.py)."""
    passing, allopts = D.refi_options(arv, rent, tax)
    if fixed:
        passing, allopts = [[o for o in x if IO not in o["loan_type"]] for x in (passing, allopts)]
    rehab = D.rehab_for(sqft, arv, level)
    if not passing:
        best = max(allopts, key=lambda o: o["cash_flow"]) if allopts else {}
        return {"ok": False, "cf": best.get("cash_flow"), "rehab": rehab, "loan_type": best.get("loan_type"), "ltv": best.get("ltv")}
    refi = passing[0]
    mao = {}
    for t in (0, 20000):
        try:
            mao[t] = round(D._solve(lambda P: D.brrrr_at(P, arv, rehab, 0, refi)["cash_left"], t, True))
        except Exception:  # noqa: BLE001
            mao[t] = None
    return {"ok": True, "cf": refi["cash_flow"], "rehab": rehab, "loan_type": refi["loan_type"], "ltv": refi["ltv"],
            "mao0": mao[0], "mao20": mao[20000]}


def verdict(r):
    if not r["refi_ok"]:
        return "Refi fails at area prices"
    m = r["max_buy"]
    if m is None or m <= 15000:
        return "Too cheap to refi"
    gap = m - r["low_buy"]
    if gap >= 10000:
        return "Cash-flow zone"
    if gap >= -15000:
        return "Possible with a discount"
    return "Thin: buys trade above BRRRR max"


rows = []
for a, s in par.items():
    sl = sales[a]
    pr = sorted(x["price"] for x in sl)
    if s["n"] < 150 or len(pr) < 15:
        continue
    q = lambda f: pr[min(len(pr) - 1, int(f * len(pr)))]  # noqa: E731
    fl = flips[a]
    s3 = safmr(a, 3)
    zl = om_area.get(a, [])
    rent3 = round(st.median(zl) * 0.5 + s3 * ZCAL * 0.5) if len(zl) >= 3 and s3 else round(s3 * ZCAL) if s3 else None
    arv_flip = st.median([f["sale"] for f in fl]) if len(fl) >= 4 else None
    arv = arv_flip or q(0.75)
    buy = st.median([f["buy"] for f in fl]) if len(fl) >= 4 else q(0.2)
    taxes = [x["tax"] for x in sl if x["tax"]]
    tax = st.median(taxes) if taxes else None
    sq = [x["sqft"] for x in sl if x["sqft"]]
    sqft = st.median(sq) if sq else 1200
    b = brrrr(arv, rent3, tax, sqft) if rent3 else {"ok": False, "cf": None}
    bf = brrrr(arv, rent3, tax, sqft, fixed=True) if rent3 else {"ok": False}
    sw = SW[a]
    sold = sw["sold"]
    sw_active = sum(1 for f in sw["open"] if f.get("status") == "Active")
    r = {"area": a, "market": market.KEY, "homes": s["n"], "owner_occ": round(s["home"] / s["n"], 3), "multi_share": round(s["multi"] / s["n"], 3),
         "year_built": st.median(s["yr"]) if s["yr"] else None, "sales_30m": len(pr), "sale_p20": q(0.2), "sale_med": q(0.5),
         "sale_p75": q(0.75), "sqft_med": sqft, "flips_n": len(fl), "flip_buy_med": st.median([f["buy"] for f in fl]) if fl else None,
         "flip_sale_med": st.median([f["sale"] for f in fl]) if fl else None, "arv": arv,
         "arv_src": "flip resales" if arv_flip else "75th pct sale", "low_buy": buy, "low_buy_src": "flip buys" if len(fl) >= 4 else "20th pct sale",
         "rent3": rent3, "hud3": round(s3) if s3 else None, "zillow3_n": len(zl), "tax_med": tax,
         "refi_ok": b["ok"], "cash_flow": round(b["cf"]) if b.get("cf") is not None else None, "max_buy": b.get("mao20"),
         "refi_loan": b.get("loan_type"), "refi_fixed": bf["ok"], "max_buy_fixed": bf.get("mao20"), "sales_12m": len(sfr12[a]),
         "sold_under_max_12m": sum(1 for x in sfr12[a] if b.get("mao20") and b["ok"] and x <= b["mao20"]),
         "active_listings": len(om_open.get(a, [])), "sweep_sold_6m": len(sold),
         "sweep_sale_to_ask": round(st.median(f["sale_to_ask"] for f in sold), 3) if sold else None,
         "sweep_days": st.median(f["days_on_market"] for f in sold if f.get("days_on_market") is not None) if any(f.get("days_on_market") is not None for f in sold) else None,
         "sweep_open": len(sw["open"]), "sweep_active": sw_active,
         "months_supply": round(sw_active / (len(sold) / 6), 1) if sold else None}
    r["verdict"] = verdict(r)
    rows.append(r)

OUT.mkdir(parents=True, exist_ok=True)
meta = {"market": market.KEY, "built": TODAY.isoformat(), "records": C.built, "hud_fy": HUD.get("fy"), "zillow_to_hud": round(ZCAL, 3),
        "sweep_listings": len(L), "areas": len(rows), "verdicts": {v: sum(1 for r in rows if r["verdict"] == v) for v in sorted({r["verdict"] for r in rows})},
        "windows": {"sales_from": SALES_FROM.isoformat(), "flips_from": FLIPS_FROM.isoformat()},
        "not_included": "per-area census, crime and school scores; class grade"}
json.dump({"meta": meta, "areas": rows}, open(OUT / "areas.json", "w"), indent=0, default=str)
with open(OUT / "areas.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["area"])
    w.writeheader()
    w.writerows(rows)
print(json.dumps(meta))


# ---------------------------------------------------------------- outlines for the CRM's Area map
def outlines(keys):
    """Milwaukee: the city's own neighborhood map. South Bend: the association areas, overlaps given to the one the model
    uses; areas without a published outline (assessor areas, townships, towns) get the ground their own houses cover."""
    import math, tempfile
    from shapely import make_valid, set_precision
    from shapely.geometry import MultiPolygon, Polygon, box, mapping
    from shapely.ops import transform, unary_union
    lat0 = st.median(xy[0] for xy in C.XY.values())
    kx, ky = 111320 * math.cos(math.radians(lat0)), 110574  # meters per degree
    known = {}
    if market.KEY == "milwaukee":
        import county_milwaukee as CM
        with tempfile.TemporaryDirectory() as tmp:
            for name, _, rings in CM.neighborhoods(Path(tmp)):
                g = None
                for r in rings:  # even-odd, the rule that placed the houses
                    q = make_valid(Polygon(r))
                    g = q if g is None else g.symmetric_difference(q)
                known[name] = unary_union([known[name], g]) if name in known else g
    else:
        taken = None
        for name, _, polys in AL.sb_hoods():
            g = make_valid(MultiPolygon([(p[0], p[1:]) for p in polys]))
            g = g if taken is None else g.difference(taken)
            taken = g if taken is None else unary_union([taken, g])
            known[f"South Bend: {name}"] = g
    pts = defaultdict(list)
    for pid, a in AREA.items():
        if a in keys and a not in known and pid in C.XY:
            pts[a].append(C.XY[pid])
    drawn = unary_union(list(known.values()))
    feats = []
    for a in sorted(keys):
        g, src = known.get(a), "map"
        if g is None and pts.get(a):
            c = 80 if a.startswith("South Bend:") else 250  # grid cells with a house in them, in meters, then smoothed
            cells = {(math.floor(x * kx / c), math.floor(y * ky / c)) for y, x in pts[a]}
            g = unary_union([box(i * c, j * c, (i + 1) * c, (j + 1) * c) for i, j in cells]).buffer(c).buffer(-c)
            g, src = transform(lambda x, y: (x / kx, y / ky), g).difference(drawn), "houses"
        if g is None or g.is_empty:
            print("no outline:", a)
            continue
        g = make_valid(set_precision(g.simplify(0.00006 if src == "map" else 0.0004), 0.00001))
        parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type in ("Polygon", "MultiPolygon")]
        m = json.loads(json.dumps(mapping(unary_union(parts))), parse_float=lambda v: round(float(v), 5))
        feats.append({"type": "Feature", "properties": {"area_key": a, "label": a.replace("South Bend: ", ""), "source": src}, "geometry": m})
    json.dump({"type": "FeatureCollection", "features": feats}, open(OUT / "outlines.geojson", "w"), separators=(",", ":"))
    print(f"{len(feats)} outlines for {len(keys)} areas")


if "--outlines" in sys.argv:
    outlines({r["area"] for r in rows})
