"""Comp tool data (open-work item 6): every comparable sale and listing in Allegheny County, plus the adjustment model,
for the CRM's /comps page (Base44 entities CompSale and CompModel, via scripts/push_comps.py -> ingestComps).

Rows (state/comps/comps.jsonl, not committed; rebuilt each run):
  - County deeds (WPRDC) for residential parcels (1-4 units) in the last MONTHS months, real sales only (family,
    corrective, multi-parcel, quit-claim deeds and token prices are left out). Sale type: valid / sheriff / bank /
    estate / unverified (not analyzed yet) / other. House details from the assessment (sqft, beds, full/half baths,
    year, style, stories, basement, garage, lot, grade, condition, assessed value) and parcel centroid lat/lon.
  - Coldwell Banker broker sweep (state/broker_sweep/): sold (last ~6 months), pending/contingent and active
    listings, with MLS history, list/original price, days on market, cuts, photos and description
    (state/broker_sweep/photos.jsonl, kept since the Dec 2026 photo change). Matched to the county parcel by address
    for the house details. A broker sale that matches a county deed on the same parcel (deed 45 days before to 150
    days after the MLS sold date, price within 15%) becomes one row (source "both", county price and date).
  - Flip label from the county flips (scripts/county.py): flip_resale (the resale of a flip), asis_buy (the buy that
    was later flipped). An MLS sale not yet in the county gets flip_resale when the parcel's last real buy was
    60-548 days earlier at 1.4x+ below the sale.

Model (state/comps/model.json, committed): numbers the page uses for per-comp adjustments, all from county sales:
  - time index: monthly median price/assessed of valid single-family sales (3-month smoothed), latest full month = 1.
  - per area (AreaInsight area_key): dollar value of a full bath, half bath, bedroom and garage, from a regression of
    log price on log sqft, baths, beds, garage, assessor grade and age with assessor-neighborhood fixed effects,
    shrunk toward the county-wide values when the area has few sales. Valued at the area's median sale price, then
    capped (CAPS) because rehabs add baths, so the regression still carries some renovation premium.
  - size exponent (county.py's fitted b, as in ARV v2).
  - condition factors: median within-neighborhood price/assessed of flip resales (renovated) and of as-is buys
    (distressed) vs all valid sales (average); high-end renovation and needs work from sales whose MLS description
    reads that way (null until MIN_LEVEL_N such sales).

Usage: python3 scripts/comps.py            (needs cache/county.pkl.gz version 2: python3 scripts/county.py build)
"""
import datetime as dt, hashlib, json, math, re, statistics as st, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import county  # noqa: E402
import market  # noqa: E402
from area_lookup import area_of  # noqa: E402
from broker_sweep import facts, short_url  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# Pittsburgh: state/comps and the Allegheny sweep. Another market (MARKET=milwaukee|southbend, COUNTY_CACHE = its city
# records): state/comps_<market> and that market's own sweep folder, so the cities never mix with Pittsburgh's files.
OUT = ROOT / "state" / ("comps" if market.DEFAULT else f"comps_{market.KEY}")
SWEEP = ROOT / "state" / (market.M.get("sweep") or {}).get("folder", "broker_sweep")
MONTHS = 36
# Milwaukee's building-type codes -> house styles (matched on 2024-25 sales, where the city spells the style out)
MKE_STYLE = {"01": "Ranch", "02": "Bi-Level", "03": "Split Level", "04": "Cape Cod", "05": "Colonial", "06": "Tudor", "07": "Townhouse",
             "08": "Old Style 2 Story", "09": "Mansion", "10": "Cottage", "11": "Duplex Old Style", "12": "Duplex New Style",
             "13": "Duplex-Cottage", "15": "Triplex", "16": "Contemporary", "17": "Old Style 1 Story", "18": "Milwaukee Bungalow",
             "19": "Old Style 1.5 Story", "20": "Modern 1 Story", "21": "Modern 2 Story", "22": "Duplex Bungalow"}
UNIT_USE = {1: "Single Family", 2: "Two Family", 3: "Three Family", 4: "Four Family"}
ACTIVE_DAYS = 10          # an active/pending listing must have been seen in the last N days
VALID = {"VALID SALE", "TIME ON MARKET (INSUFF/EXCESS)"}
SHERIFF = {"SHERIFF SALE", "CITY TREASURER SALE", "COURT ORDERED SALE"}
BANK = {"BANK/FINANCIAL INSTITUTION", "SALE OF PREVIOUS FORECLOSURE - INVALID", "SHORT SALE - INVALID"}
UNVERIFIED = {"SALE NOT ANALYZED", "BUILDING NOT YET ASSESSED", "DATE OF TRANSFER (RECORD YR <> SALE YR)"}
SKIP = county.NOT_A_BUY


def sale_type(desc):
    if desc in VALID:
        return "valid"
    if desc in SHERIFF:
        return "sheriff"
    if desc in BANK:
        return "bank"
    if desc == "ESTATE SALE":
        return "estate"
    if desc in UNVERIFIED:
        return "unverified"
    return "other"


def zillow_url(addr, city, zip5):
    s = re.sub(r"[^A-Za-z0-9]+", "-", f"{addr} {city} {market.M['state']} {zip5 or ''}".strip()).strip("-")
    return f"https://www.zillow.com/homes/{s}_rb/"


def nz(x, nd=None):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return None
    return round(x, nd) if nd is not None else x


def tidy_records(C):
    """Other cities' records in Pittsburgh's words: Milwaukee's type codes as house styles, basement Y/N as Yes/No,
    South Bend's class codes as Single Family / Two Family. Condos in Milwaukee keep the word Condo."""
    for p in C.P.values():
        code = p["use"]
        if market.KEY == "milwaukee":
            p["style"] = MKE_STYLE.get(code, "") or p.get("style") or ""
            p["bsmt"] = {"Y": "Yes", "N": "None"}.get(p.get("bsmt"), "")
        p["use"] = "Condo" if market.KEY == "milwaukee" and not code else UNIT_USE.get(p["units"], "")


def apply_listing_facts(C):
    """A city whose records have no rooms and unreliable sizes (sweep.facts in markets.json; South Bend, where the county
    counts some houses two or three times over): details from the house's own MLS listing replace the county's.
    Returns how many parcels got them; those are marked, so the CRM can say where a size comes from."""
    lf, n = SWEEP / "listings.jsonl", 0
    if not (market.M.get("sweep") or {}).get("facts") or not lf.exists():
        return 0
    for line in open(lf):
        r = json.loads(line)
        f = (r.get("detail") or {}).get("facts")
        pid = C.match(r.get("line1"), (r.get("zip") or "")[:5]) if f else None
        if not pid:
            continue
        p = C.P[pid]
        n += 1
        p["_mls"] = True
        if p["units"] == 1 and f.get("units", 1) == 1 and f.get("sqft"):
            p["sqft"] = f["sqft"]
        for a, b in (("yr", "yr"), ("fb", "fb"), ("hb", "hb"), ("beds", "beds"), ("style", "style"), ("garage", "garage")):
            if f.get(a) is not None:
                p[b] = f[a]
        if f.get("fb") is not None:
            p["baths"] = f["fb"] + 0.5 * (f.get("hb") or 0)
    return n


def house(C, pid):
    """House details from the county assessment."""
    p = C.P.get(pid)
    if not p:
        return {}
    xy = C.XY.get(pid)
    muni = p["muni"]
    ak = area_of(muni, *(xy or (None, None)))[0]
    return {
        "parid": pid, "sqft": nz(p["sqft"]), "beds": nz(p["beds"]), "baths": nz(p["baths"]), "fb": nz(p.get("fb")),
        "hb": nz(p.get("hb")), "year": nz(p["yr"]), "units": p["units"], "use": p["use"].title(), "style": p.get("style") or None,
        "stories": nz(p.get("stories")), "basement": p.get("bsmt") or None, "garage": nz(p.get("garage")), "lot": nz(p["lot"]),
        "grade": p["grade"] or None, "county_cond": p["cond"] or None, "fmv": nz(p["fmv"]), "area_key": ak,
        "school": p["school"] or None, "muni": county_muni(muni), "nbhd": (p["nbname"].title() or None) if not p["nbname"].strip().isdigit() else None,
        "lat": round(xy[0], 6) if xy else None, "lon": round(xy[1], 6) if xy else None,
        "sqft_source": ("MLS" if p.get("_mls") else "county") if (market.M.get("sweep") or {}).get("facts") else None,
        "_addr": p["addr"], "_city": (p.get("city") or "").title(), "_zip": p["zip"],
    }


def county_muni(m):
    from area_lookup import muni_name
    return muni_name(m)


# ------------------------------------------------------------------ model
def month(d):
    return d.isoformat()[:7] if isinstance(d, dt.date) else str(d)[:7]


def time_index(C):
    by = defaultdict(list)
    for pid, d, price, desc in C.S:
        p = C.P[pid]
        if desc in VALID and p["units"] == 1 and price >= 30000 and (p["fmv"] or 0) >= 20000:
            by[month(d)].append(price / p["fmv"])
    ms = sorted(m for m in by if len(by[m]) >= 150)
    raw = {m: st.median(by[m]) for m in ms}
    sm = {}
    for i, m in enumerate(ms):
        w = [raw[x] for x in ms[max(0, i - 1):i + 2]]
        sm[m] = sum(w) / len(w)
    last = ms[-1]
    return {m: round(v / sm[last], 4) for m, v in sm.items()}, last, {m: len(by[m]) for m in ms}


def fit(X, y, ridge=1e-6):
    """Least squares via normal equations (tiny k)."""
    k = len(X[0])
    A = [[0.0] * k for _ in range(k)]
    b = [0.0] * k
    for xi, yi in zip(X, y):
        for i in range(k):
            b[i] += xi[i] * yi
            for j in range(k):
                A[i][j] += xi[i] * xi[j]
    for i in range(k):
        A[i][i] += ridge
    # Gauss-Jordan
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for c in range(k):
        piv = max(range(c, k), key=lambda r: abs(M[r][c]))
        M[c], M[piv] = M[piv], M[c]
        if abs(M[c][c]) < 1e-12:
            return None
        for r in range(k):
            if r != c:
                f = M[r][c] / M[c][c]
                M[r] = [a - f * bb for a, bb in zip(M[r], M[c])]
    return [M[i][k] / M[i][i] for i in range(k)]


FEATS = ["lsqft", "fb", "hb", "beds", "garage", "grade", "age"]
GRADES = ["POOR", "BELOW AVERAGE", "AVERAGE", "GOOD", "VERY GOOD", "EXCELLENT", "HIGHEST COST"]


def grade_num(g):
    """Assessor grade as a number: AVERAGE = 0, GOOD = 1, ... with +/- as thirds. Quality control in the regression."""
    g = (g or "").upper().strip()
    base = g.rstrip("+- ").strip()
    if base not in GRADES:
        return 0.0
    return GRADES.index(base) - 2 + (0.33 if g.endswith("+") else -0.33 if g.endswith("-") else 0)


def hedonic(C, idx, idx_last):
    """Per-area dollar values of baths, beds, garage. Neighborhood means removed (fixed effects), then OLS."""
    lo = dt.date.fromisoformat(C.built) - dt.timedelta(days=24 * 31)
    rows = defaultdict(list)   # area -> [(nb, y, feats)]
    for pid, d, price, desc in C.S:
        p = C.P[pid]
        if desc not in VALID or d < lo or p["units"] != 1 or price < 40000 or not p["sqft"] or p["sqft"] < 500:
            continue
        if p.get("fb") is None or p["beds"] is None:
            continue
        f = idx.get(month(d)) or 1.0
        xy = C.XY.get(pid)
        ak = area_of(p["muni"], *(xy or (None, None)))[0]
        rows[ak].append((p["nb"], math.log(price / f), [math.log(p["sqft"]), p["fb"], p.get("hb") or 0, p["beds"],
                                                       1.0 if (p.get("garage") or 0) > 0 else 0.0, grade_num(p["grade"]),
                                                       math.log(max(5, d.year - p["yr"])) if p["yr"] else math.log(80)], price / f))

    def demean(rs):
        g = defaultdict(list)
        for r in rs:
            g[r[0]].append(r)
        X, Y = [], []
        for grp in g.values():
            if len(grp) < 3:
                continue
            my = sum(r[1] for r in grp) / len(grp)
            mx = [sum(r[2][i] for r in grp) / len(grp) for i in range(len(FEATS))]
            for r in grp:
                X.append([r[2][i] - mx[i] for i in range(len(FEATS))])
                Y.append(r[1] - my)
        return X, Y

    allrows = [r for rs in rows.values() for r in rs]
    if len(allrows) < 30:  # records without bedrooms/baths (St. Joseph County): nothing to measure, leave the values blank
        return {"n": len(allrows), "median_price": None, **{k: None for k in COEF}, "coef": {},
                "note": "Not measured: these records have no bedroom or bath counts."}, {}
    X, Y = demean(allrows)
    g = fit(X, Y)
    county_coef = dict(zip(FEATS, g))
    K = 300.0
    areas = {}
    for ak, rs in rows.items():
        n = len(rs)
        med = st.median(r[3] for r in rs)
        coef = dict(county_coef)
        if n >= 40:
            Xa, Ya = demean(rs)
            if len(Ya) >= 30:
                ca = fit(Xa, Ya, ridge=1.0)
                if ca:
                    w = len(Ya) / (len(Ya) + K)
                    coef = {f: w * a + (1 - w) * county_coef[f] for f, a in zip(FEATS, ca)}
        areas[ak] = {"n": n, "median_price": round(med, -3), **dollars(coef, med), "coef": {k: round(v, 4) for k, v in coef.items()}}
    cmed = st.median(r[3] for r in allrows)
    return {"n": len(allrows), "median_price": round(cmed, -3), **dollars(county_coef, cmed),
            "coef": {k: round(v, 4) for k, v in county_coef.items()}}, areas


# Guardrails: the regression still mixes in renovation quality (rehabs add baths), so each value is capped at a share
# of the area's median price and at a dollar range (ARV better too low than too high). All overridable on the page.
CAPS = {"bath": (0.08, 3000, 20000), "half_bath": (0.04, 1500, 8000), "bed": (0.04, 0, 10000), "garage": (0.06, 0, 15000)}
COEF = {"bath": "fb", "half_bath": "hb", "bed": "beds", "garage": "garage"}


def dollars(c, med):
    out = {}
    for k, (share, lo, hi) in CAPS.items():
        v = min((math.exp(c[COEF[k]]) - 1) * med, share * med)
        out[k] = int(round(min(hi, max(lo, v)) / 500.0) * 500)
    return out


# Condition from the MLS description, checked worst first. Twin of DESC_HINTS in the CRM (src/lib/comps.js and
# base44/functions/queryComps/entry.ts): keep all three the same.
DESC_HINTS = [
    ("distressed", re.compile(r"investor special|contractor special|\bgut\b|gutted|cash (buyers? )?only|not habitable|uninhabitable|fire damage|structural (issue|damage|problem)|needs (a )?(complete|full|total) (rehab|renovation)|sold (strictly )?as[- ]is")),
    ("needs_work", re.compile(r"\btlc\b|needs (some )?(work|updating|updates|love)|handyman|fixer|bring your (ideas|vision)|cosmetic updates|sweat equity|update to your taste")),
    ("high_end", re.compile(r"\bhigh[- ]end\b|custom[- ]built|designer (finishes|kitchen)|chef'?s kitchen|spa[- ]like|heated floors|wine (fridge|cellar)|luxury(?! vinyl| plank| lvp)")),
    ("renovated", re.compile(r"(fully|completely|totally|newly|beautifully|recently) (renovated|remodeled|updated|rehabbed)|renovated throughout|new kitchen|new (bath|bathroom)s?\b|quartz|granite|luxury vinyl|\blvp\b|move[- ]in ready|turn[- ]?key")),
]
MIN_LEVEL_N = 30          # sales needed before a description-based level gets a factor (else null: not measured)


def desc_hint(text):
    t = (text or "").lower()
    for lvl, rx in DESC_HINTS:
        if rx.search(t):
            return lvl
    return None


def sale_descriptions(C, today):
    """(parcel, county sale date) -> MLS description, for county sales the broker sweep saw sold (same parcel, deed
    45 days before to 150 days after the MLS sold date, price within 15%, as in broker_rows)."""
    descs = {}
    pf, lf = SWEEP / "photos.jsonl", SWEEP / "listings.jsonl"
    if not pf.exists() or not lf.exists():
        return descs
    text = {}
    for line in open(pf):
        if line.strip():
            r = json.loads(line)
            t = r.get("description") or r.get("desc")
            if t:
                text[r["pid"]] = t
    sales = defaultdict(list)
    for pid, d, price, _ in C.S:
        sales[pid].append((d, price))
    for line in open(lf):
        r = json.loads(line)
        t = text.get(r["pid"])
        if not t:
            continue
        log = r.get("log") or []
        if ((log[-1]["s"] if log else "") or "") != "Sold":
            continue
        f = facts(r, today.isoformat())
        sp, sd = f.get("sold_price"), f.get("sold_date")
        if not sp or not sd:
            continue
        pid = C.match(r.get("line1"), (r.get("zip") or "")[:5])
        if not pid:
            continue
        sd = dt.date.fromisoformat(sd)
        for d, price in sales.get(pid, []):
            if -45 <= (d - sd).days <= 150 and abs(price - sp) <= 0.15 * sp:
                descs[(pid, d)] = t
                break
    return descs


def condition_factors(C, descs=None):
    """Renovated (flip resale) and distressed (as-is buy that got flipped) vs an average valid sale, as ratios of
    price/assessed within the same assessor neighborhood, then the county median of those ratios.
    Needs work (Dec 21, for the CRM's five condition levels): valid sales whose MLS description reads that way
    (desc_hint), same within-neighborhood ratio, relative to the flip resales (standard renovation).
    High-end renovation: flips only, flip resales whose description reads high-end against the other flip resales
    (Yomi, Dec 21: across all sales the high-end words mostly marked houses already assessed high, which came out at
    0.96). Kept only above 1.00: at or below it, or with fewer than MIN_LEVEL_N high-end flips, it is null and the
    CRM leaves those comps unadjusted and out of the top 5. high_end_measured / n_high_end show what was found.
    Null when fewer than MIN_LEVEL_N such sales: the CRM then gives those comps no condition adjustment."""
    descs = descs or {}
    flips = {(f["pid"], f["sale_d"]) for f in C.flips}
    buys = {(f["pid"], f["buy_d"]) for f in C.flips}
    nb = defaultdict(lambda: {"all": [], "reno": [], "asis": [], "reno_high": [], "reno_std": [], "needs_work": []})
    for pid, d, price, desc in C.S:
        p = C.P[pid]
        if not p["fmv"] or p["fmv"] < 15000 or p["units"] != 1 or price < 3000:
            continue
        r = price / p["fmv"]
        if (pid, d) in flips:
            nb[p["nb"]]["reno"].append(r)
            if (pid, d) in descs:
                nb[p["nb"]]["reno_high" if desc_hint(descs[(pid, d)]) == "high_end" else "reno_std"].append(r)
        elif (pid, d) in buys:
            nb[p["nb"]]["asis"].append(r)
        elif desc in VALID and price >= 20000:
            nb[p["nb"]]["all"].append(r)
        lvl = desc_hint(descs.get((pid, d))) if (pid, d) in descs else None
        if lvl == "needs_work" and (desc in VALID or (pid, d) in flips or (pid, d) in buys) and price >= 20000:
            nb[p["nb"]][lvl].append(r)
    reno, asis, lv = [], [], {"reno_high": [], "reno_std": [], "needs_work": []}
    for g in nb.values():
        if len(g["all"]) < 8:
            continue
        m = st.median(g["all"])
        reno += [x / m for x in g["reno"]]
        asis += [x / m for x in g["asis"]]
        for k in lv:
            lv[k] += [x / m for x in g[k]]
    # factor = price of a house in that condition relative to a renovated one
    rp = st.median(reno) if len(reno) > 30 else 1.35
    ap = st.median(asis) if len(asis) > 30 else 0.55
    out = {"renovated": 1.0, "average": round(1 / rp, 3), "distressed": round(ap / rp, 3),
           "n_reno": len(reno), "n_asis": len(asis)}
    nw = lv["needs_work"]
    out["needs_work"] = round(st.median(nw) / rp, 3) if len(nw) >= MIN_LEVEL_N else None
    out["n_needs_work"] = len(nw)
    hi, std = lv["reno_high"], lv["reno_std"]
    he = round(st.median(hi) / st.median(std), 3) if len(hi) >= MIN_LEVEL_N and len(std) >= MIN_LEVEL_N else None
    out["high_end_measured"] = he
    out["high_end"] = he if he is not None and he > 1.0 else None
    out["n_high_end"], out["n_high_end_vs"] = len(hi), len(std)
    return out


# ------------------------------------------------------------------ rows
def county_rows(C, today):
    lo = today - dt.timedelta(days=int(MONTHS * 30.5))
    flips = {(f["pid"], f["sale_d"]): f for f in C.flips}
    buys = {(f["pid"], f["buy_d"]): f for f in C.flips}
    out = {}
    for pid, d, price, desc in C.S:
        if d < lo or price < 1000 or desc in SKIP:
            continue
        h = house(C, pid)
        if not h:
            continue
        fl, note = "", None
        if (pid, d) in flips:
            f = flips[(pid, d)]
            fl, note = "flip_resale", f"bought {f['buy_d']} for ${f['buy']:,.0f}, resold after {f['days']} days"
        elif (pid, d) in buys:
            f = buys[(pid, d)]
            fl, note = "asis_buy", f"resold {f['sale_d']} for ${f['sale']:,.0f} after {f['days']} days"
        key = f"co:{pid}:{d.isoformat()}"
        out[key] = {**h, "key": key, "status": "sold", "source": "county", "price": price, "date": d.isoformat(),
                    "sale_type": sale_type(desc), "sale_desc": desc.title(), "flip": fl, "flip_note": note}
    return out


def last_buy(C, pid, before):
    best = None
    for d_, price, desc in C.SP.get(pid, []):
        if d_ < before and price >= 3000 and desc not in SKIP:
            best = (d_, price)
    return best


def broker_rows(C, today, rows):
    photos = {}
    pf = SWEEP / "photos.jsonl"
    if pf.exists():
        for line in open(pf):
            if line.strip():
                r = json.loads(line)
                photos[r["pid"]] = r
    by_parcel = defaultdict(list)
    for k, r in rows.items():
        by_parcel[r["parid"]].append(k)
    stats = defaultdict(int)
    lf = SWEEP / "listings.jsonl"
    for line in (open(lf) if lf.exists() else []):  # a new market's sweep may not have saved anything yet
        r = json.loads(line)
        log = r.get("log") or []
        s = (log[-1]["s"] if log else "") or ""
        f = facts(r, today.isoformat())
        if s == "Sold":
            status = "sold"
        elif any(w in s.lower() for w in ("pending", "contingent", "under contract")):
            status = "pending"
        elif s in ("Active", "Coming Soon"):
            status = "active"
        else:
            continue
        if status != "sold" and (today - dt.date.fromisoformat(r["last_seen"])).days > ACTIVE_DAYS:
            continue
        zip5 = (r.get("zip") or "")[:5]
        pid = C.match(r.get("line1"), zip5)
        h = house(C, pid) if pid else {}
        d = r.get("detail") or {}
        ph = photos.get(r["pid"]) or {}
        mls = {
            "cb_pid": r["pid"], "cb_url": r.get("url"), "mls": d.get("mls"), "list_price": f.get("last_ask") or r.get("price"),
            "orig_price": f.get("original_price"), "list_date": f.get("list_date"), "dom": f.get("days_on_market"),
            "cuts": f.get("price_cuts"), "pending_seen": f.get("pending_seen"), "back_on_market": bool(f.get("back_on_market")),
            "history": [{"date": x["date"], "event": x["event"], "price": x.get("price")} for x in (d.get("history") or [])][-15:],
            "photos": [short_url(u) for u in (ph.get("photos") or ph.get("urls") or [])][:30],
            "description": (ph.get("description") or ph.get("desc") or None),
        }
        mls["photo_n"] = len(mls["photos"])
        sold_date, sold_price = f.get("sold_date"), f.get("sold_price")
        if status == "sold":
            if not sold_price:
                continue
            sd = dt.date.fromisoformat(sold_date) if sold_date else dt.date.fromisoformat(r.get("sold_seen") or r["first_seen"])
            # same sale already in the county deeds?
            hit = None
            for k in by_parcel.get(pid, []) if pid else []:
                c = rows[k]
                cd = dt.date.fromisoformat(c["date"])
                if -45 <= (cd - sd).days <= 150 and abs(c["price"] - sold_price) <= 0.15 * sold_price:
                    hit = k
                    break
            if hit:
                c = rows.pop(hit)
                key = f"cb:{r['pid']}"
                rows[key] = {**c, **mls, "key": key, "source": "both", "mls_price": sold_price, "mls_date": sd.isoformat(),
                             "sold_to_list": round(c["price"] / mls["list_price"], 3) if mls["list_price"] else None}
                by_parcel[pid] = [key if x == hit else x for x in by_parcel[pid]]
                stats["sold_matched"] += 1
                continue
            fl, note = "", None
            if pid:
                lb = last_buy(C, pid, sd)
                if lb and 60 <= (sd - lb[0]).days <= 548 and sold_price >= 1.4 * lb[1] and sold_price - lb[1] >= 25000:
                    fl, note = "flip_resale", f"county: bought {lb[0]} for ${lb[1]:,.0f}"
            price, date, stype, sdesc = sold_price, sd.isoformat(), "valid", "MLS sale (deed not recorded yet)"
            stats["sold_mls_only"] += 1
        else:
            price, date, stype, sdesc, fl, note = mls["list_price"], f.get("list_date") or r["first_seen"], "listing", s, "", None
            stats[status] += 1
        key = f"cb:{r['pid']}"
        addr = h.get("_addr") or (r.get("line1") or "").upper()
        mf = d.get("facts") or {}  # house details off the listing page (South Bend; its card's bedroom field is junk)
        base = h or {"parid": None, "sqft": mf.get("sqft"), "beds": mf.get("beds") if "facts" in d else r.get("beds") or None,
                     "baths": r.get("baths") or None, "fb": mf.get("fb"), "hb": mf.get("hb"), "year": mf.get("yr"),
                     "style": mf.get("style"), "garage": mf.get("garage"), "sqft_source": "MLS" if mf.get("sqft") else None,
                     "units": mf.get("units") or 1, "lat": r.get("lat"), "lon": r.get("lng"),
                     "area_key": area_of((r.get("city") or "").upper(), r.get("lat"), r.get("lng"))[0]}
        if not h:
            stats["no_parcel"] += 1
        rows[key] = {**base, **mls, "key": key, "status": status, "source": "mls", "price": price, "date": date,
                     "sale_type": stype, "sale_desc": sdesc, "flip": fl, "flip_note": note,
                     "sold_to_list": round(price / mls["list_price"], 3) if status == "sold" and mls["list_price"] else None,
                     "lat": base.get("lat") or r.get("lat"), "lon": base.get("lon") or r.get("lng"),
                     "_addr": addr, "_city": h.get("_city") or r.get("city"), "_zip": h.get("_zip") or zip5}
        if h and r.get("lat") and not h.get("lat"):
            rows[key]["lat"], rows[key]["lon"] = r["lat"], r["lng"]
    return dict(stats)


def finish(r):
    addr = " ".join(w.capitalize() if not re.match(r"^\d", w) else w for w in (r.pop("_addr", "") or "").split())
    city, zip5 = r.pop("_city", "") or "", r.pop("_zip", "") or ""
    r["address"] = addr
    r["city"] = city.title()
    r["zip"] = zip5
    r["zillow_url"] = zillow_url(addr, city, zip5)
    r["month"] = r["date"][:7]
    r["ppsf"] = round(r["price"] / r["sqft"], 1) if r.get("sqft") and r.get("price") else None
    r["per_unit"] = round(r["price"] / r["units"]) if r.get("units") and r.get("price") else None
    r.setdefault("photos", [])
    r["photo_n"] = len(r["photos"])
    r["has_photos"] = r["photo_n"] > 0
    return {k: v for k, v in r.items() if v is not None and v != "" and v != []} | {"photos": r["photos"], "flip": r.get("flip") or ""}


def main():
    C = county.County()
    if getattr(C, "version", 1) < 2:
        sys.exit("county cache is version 1 (no comp details): run python3 scripts/county.py build first")
    today = dt.date.today()
    if not market.DEFAULT:
        county.MI_LON = market.M["miles_per_deg_lon"]
        tidy_records(C)
        print("houses with details from their own listing:", apply_listing_facts(C))
    rows = county_rows(C, today)
    n_county = len(rows)
    stats = broker_rows(C, today, rows)
    if not market.DEFAULT:
        for r in rows.values():
            r["market"] = market.KEY
    out = [finish(r) for r in rows.values() if r.get("lat") and r.get("lon")]
    out.sort(key=lambda r: r["key"])
    idx, idx_last, idx_n = time_index(C)
    cty, areas = hedonic(C, idx, idx_last)
    model = {"run_date": today.isoformat(), "county_data": C.built, "size_exp": C.size_exp,
             "time_index": idx, "time_index_month": idx_last, "time_index_n": idx_n, "county": cty, "areas": areas,
             "condition": condition_factors(C, sale_descriptions(C, today)),
             "counts": {"rows": len(out), "county_deeds": n_county, **stats,
                        "sold": sum(r["status"] == "sold" for r in out), "active": sum(r["status"] == "active" for r in out),
                        "pending": sum(r["status"] == "pending" for r in out), "with_photos": sum(r["has_photos"] for r in out)}}
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "comps.jsonl", "w") as f:
        for r in out:
            f.write(json.dumps(r, sort_keys=True, separators=(",", ":"), default=str) + "\n")
    json.dump(model, open(OUT / "model.json", "w"), indent=1, sort_keys=True)
    print(json.dumps(model["counts"]), "| county:", {k: cty[k] for k in ("bath", "half_bath", "bed", "garage", "median_price")},
          "| condition:", model["condition"], "| size_exp", C.size_exp, "| index month", idx_last)


if __name__ == "__main__":
    main()
