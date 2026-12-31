"""Allegheny County's own records (WPRDC) for after-repair value (ARV), proven flips and parcel lookup.

Used by the On-Market pipeline (scripts/onmarket_update.py) and by the Sheriff Sale page, whose ARV it is since
2026-12-27 (scripts/county.py sheriff, then scripts/score.py). Runs in GitHub Actions and in the update session.

Data: Property Assessments (residential parcels, card 1) + Property Sale Transactions 2023-now. `build` downloads
them (about 330 MB) and writes a compact cache (cache/county.pkl.gz, kept by the workflow's actions/cache, not
committed). Everything else loads that cache.

ARV, two methods side by side (reference/onmarket_config.json arv.method picks one, v2 live since Dec 2 2026;
scripts/arv_backtest.py compares them; as scored, v2 reads ~10% under real flip resales and overshoots by 10%+ on 15%):
  v1 (Oct 2026; backtested on flip-comp houses only: median miss 12%): flip resales in the assessor neighborhood (else
     municipality) if 2+, else the TOP QUARTER of all similar sales; linear $/sqft; "high" when $/sqft and
     price/assessed agree within 25% (they share comps, so they nearly always do).
  v2 (Dec 2026): flip resales of similar houses (same units, size +-30%, beds +-1) in distance rings 0.5 / 1 / 1 (24 mo)
     / 1.5 / 2 miles (past 1 mile, same school district), from parcel centroids; 3+ flips = high, 2 = medium. Each
     comp size-adjusted as price x (subject sqft / comp sqft)^b, b fit from the data (~0.6). No flips within 2 miles:
     the 70th percentile of similar sales (size +-20%, beds +-1) within 1 mile, low confidence. Parcels without
     coordinates use neighborhood / municipality. Both: blended with price/assessed; ARV > 2.5x list ($40k+ listings) is flagged CHECK.

A flip = a buy (real price, not a family/corrective/multi-parcel/quit-claim deed) resold as a market sale
60-548 days later for 1.4x+, $25k+ more and $50k+.

Usage:
  python3 scripts/county.py build [workdir]          # download + build the cache (workflow, weekly)
  python3 scripts/county.py xy [workdir]             # parcel centroids only (cache/county_xy.pkl.gz)
  python3 scripts/county.py sheriff state/crm.json   # add county_arv* fields to the Sheriff payload in place
                                                     # (or to a list of classified cases, in scripts/run_update.py)
"""
import csv, datetime as dt, gzip, json, math, os, pickle, re, statistics as st, subprocess, sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("COUNTY_CACHE") or ROOT / "cache" / "county.pkl.gz")
XY_CACHE = CACHE.with_name("county_xy.pkl.gz")
# Parcel centroids (lat/lon by PARID), for limiting comps by distance. First file that parses wins.
CENTROIDS = [
    "https://data.wprdc.org/dataset/2536e5e2-253b-4c58-969d-687828bb94c6/resource/adf1fd38-c374-4c4e-9094-5e53bd12419f/download/parcelcentroid2022_08wgs.csv",
    "https://data.wprdc.org/dataset/6bb2a968-761d-48cf-ac5b-c1fc80b4fe6a/resource/42231cab-8341-48d6-b695-47612dd6514a/download/parcelcoords.csv",
]
try:
    ARV_CFG = json.load(open(ROOT / "reference" / "onmarket_config.json"))["arv"]
except Exception:
    ARV_CFG = {}
MI_LAT, MI_LON = 69.0, 52.6          # miles per degree at Pittsburgh's latitude
SIZE_SAME = 0.02                     # Zillow and county house sizes closer than this count as the same size
MATCH_MILES = 0.25                   # a house matched without its ZIP must be this close to the listing's map point
G_LAT, G_LON = 0.01, 0.013           # grid cell, about 0.69 x 0.68 miles
ASSESS_DUMP = "https://data.wprdc.org/datastore/dump/9a1c60bd-f9f7-4aba-aeb7-af8c3aaa44e5"
SALES = {2023: "9fbceb58-5bc1-4ad6-b93f-8147a9b34c5c", 2024: "9366b400-e4a2-403f-ab14-64cf708ec2f7",
         2025: "57b84145-f9eb-493b-a78f-9bc803413d99", 2026: "0bd13902-f2ee-4340-b7c8-c54ebd0f6bd0"}
RES_USES = {"SINGLE FAMILY": 1, "TWO FAMILY": 2, "THREE FAMILY": 3, "FOUR FAMILY": 4, "TOWNHOUSE": 1, "ROWHOUSE": 1}
MARKET = {"VALID SALE", "TIME ON MARKET (INSUFF/EXCESS)"}
NOT_A_BUY = {"LOVE AND AFFECTION SALE", "CORRECTIVE DEED / DUPLICATE SALE", "MULTI-PARCEL SALE", "QUIT CLAIM", "NOT APPLICABLE"}

# ---------------------------------------------------------------- addresses
_SUF = {"STREET": "ST", "AVENUE": "AVE", "AV": "AVE", "DRIVE": "DR", "ROAD": "RD", "LANE": "LN", "COURT": "CT", "PLACE": "PL",
        "BOULEVARD": "BLVD", "TERRACE": "TER", "TERR": "TER", "CIRCLE": "CIR", "HIGHWAY": "HWY", "EXTENSION": "EXT", "EXTN": "EXT",
        "PARKWAY": "PKWY", "SQUARE": "SQ", "TRAIL": "TRL", "ALLEY": "ALY", "HEIGHTS": "HTS", "MOUNT": "MT", "SAINT": "ST",
        "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W", "PIKE": "PIKE", "WAY": "WAY", "RUN": "RUN", "HOLLOW": "HOLW",
        "CROSSING": "XING", "POINT": "PT", "RIDGE": "RDG", "VIEW": "VW", "MANOR": "MNR"}
_SUFX = re.compile(r"\s(ST|AVE|DR|RD|LN|CT|PL|BLVD|TER|CIR|WAY|HWY|EXT|PKWY|TRL|ALY)$")
_UNIT = re.compile(r"\s+(APT|UNIT|STE|SUITE|FL|FLOOR|#)\s*\S*$|\s+#\S+$", re.I)


def norm_street(s):
    s = _UNIT.sub("", (s or "").upper().replace(".", "").replace(",", " "))
    words = [_SUF.get(w, w) for w in re.split(r"\s+", s.strip()) if w]
    return " ".join(words)


def split_line1(line1):
    """'720-722 Center St Apt 2' -> ('720', 'CENTER ST')"""
    m = re.match(r"\s*(\d+)[A-Z]?(?:\s*-\s*\d+[A-Z]?)?\s+(.*)$", (line1 or "").upper())
    return (m.group(1), norm_street(m.group(2))) if m else (None, None)


def place_words(s):
    """'Mt. Lebanon Twp' -> 'MOUNT LEBANON', '19th Ward - PITTSBURGH' -> '19TH WARD PITTSBURGH'."""
    s = re.sub(r"[^A-Z0-9 ]+", " ", str(s or "").upper())
    s = re.sub(r"\bMT\b", "MOUNT", re.sub(r"\b(BORO|BOROUGH|TWP|TOWNSHIP|CITY|OF)\b", " ", s))
    return re.sub(r"\s+", " ", s).strip()


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _hn(x):
    v = _num(x)
    return str(int(v)) if v is not None else None


# ---------------------------------------------------------------- build
def _download(url, dest):
    if dest.exists() and dest.stat().st_size > 1000:
        return
    subprocess.run(["curl", "-sSL", "-f", "--retry", "3", "-m", "1800", "-A", "Mozilla/5.0", "-o", str(dest), url], check=True)


def build(work):
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    _download(ASSESS_DUMP, work / "assess.csv")
    for y, rid in SALES.items():
        _download(f"https://data.wprdc.org/datastore/dump/{rid}", work / f"sales_{y}.csv")
    P, ADDR = {}, defaultdict(list)
    for r in csv.DictReader(open(work / "assess.csv", newline="", encoding="utf-8", errors="replace")):
        units = RES_USES.get(r["USEDESC"])
        if not units or r.get("CARDNUMBER") not in (None, "", "1", "1.0"):
            continue
        hn, street, z = _hn(r["PROPERTYHOUSENUM"]), norm_street(r["PROPERTYADDRESS"]), (_hn(r["PROPERTYZIP"]) or "")[:5]
        P[r["PARID"]] = {
            "units": units, "use": r["USEDESC"], "nb": r["NEIGHCODE"], "nbname": (r["NEIGHDESC"] or "").strip(),
            "muni": (r["MUNIDESC"] or "").strip(), "school": (r["SCHOOLDESC"] or "").strip(), "zip": z,
            "sqft": _num(r["FINISHEDLIVINGAREA"]), "beds": _num(r["BEDROOMS"]),
            "baths": (_num(r["FULLBATHS"]) or 0) + 0.5 * (_num(r["HALFBATHS"]) or 0), "yr": _num(r["YEARBLT"]),
            "cond": (r["CONDITIONDESC"] or "").strip(), "grade": (r["GRADEDESC"] or "").strip(),
            "addr": f"{hn or ''} {street}".strip(), "fmv": _num(r["FAIRMARKETTOTAL"]), "land": _num(r["FAIRMARKETLAND"]),
            "bldg": _num(r["FAIRMARKETBUILDING"]), "county": _num(r["COUNTYTOTAL"]), "lot": _num(r["LOTAREA"]),
            "homestead": (r["HOMESTEADFLAG"] or "").strip() == "HOM", "last_sale": (r["SALEDATE"] or "")[:10],
            "last_price": _num(r["SALEPRICE"]),
            # extra house details for the comp tool (scripts/comps.py)
            "fb": _num(r["FULLBATHS"]), "hb": _num(r["HALFBATHS"]), "style": sys.intern((r.get("STYLEDESC") or "").strip()),
            "stories": _num(r.get("STORIES")), "bsmt": sys.intern((r.get("BASEMENTDESC") or "").strip()),
            "garage": _num(r.get("BSMTGARAGE")), "cdu": sys.intern((r.get("CDUDESC") or "").strip()),
            "city": sys.intern((r.get("PROPERTYCITY") or "").strip()),
        }
        if hn and street:
            ADDR[f"{hn}|{street}|{z}"].append(r["PARID"])
            ADDR[f"{hn}|{street}"].append(r["PARID"])
    S, seen = [], set()
    for y in SALES:
        for r in csv.DictReader(open(work / f"sales_{y}.csv", newline="", encoding="utf-8", errors="replace")):
            pid = r["PARID"]
            price, d = _num(r["PRICE"]), r["SALEDATE"][:10]
            if pid not in P or not price or not d:
                continue
            k = (pid, d, r["PRICE"], r["DEEDBOOK"], r["DEEDPAGE"])
            if k in seen:
                continue
            seen.add(k)
            S.append((pid, dt.date.fromisoformat(d), price, r["SALEDESC"]))
    S.sort()
    by = defaultdict(list)
    for s in S:
        by[s[0]].append(s)
    flips = []
    for pid, ss in by.items():
        for i, b in enumerate(ss):
            if b[3] in NOT_A_BUY or b[2] < 3000:
                continue
            for r in ss[i + 1:]:
                days = (r[1] - b[1]).days
                if days < 60:
                    continue
                if days > 548:
                    break
                if r[3] in MARKET and r[2] >= 1.4 * b[2] and r[2] - b[2] >= 25000 and r[2] >= 50000:
                    flips.append({"pid": pid, "buy_d": b[1], "buy": b[2], "buy_type": b[3], "sale_d": r[1], "sale": r[2], "days": days})
                    break
                if r[3] not in NOT_A_BUY:
                    break
    data = {"built": dt.date.today().isoformat(), "v": 2, "P": P, "ADDR": dict(ADDR), "S": S, "flips": flips}
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(CACHE, "wb", compresslevel=5) as f:
        pickle.dump(data, f, protocol=pickle.HIGHEST_PROTOCOL)
    print(f"county cache: {len(P)} residential parcels, {len(S)} sales, {len(flips)} flips -> {CACHE} ({CACHE.stat().st_size / 1e6:.1f} MB)")
    build_xy(work, set(P))


def _pick(cols, names):
    low = {c.lower().strip(): c for c in cols}
    return next((low[n] for n in names if n in low), None)


def build_xy(work, parids=None):
    """Parcel centroids -> cache/county_xy.pkl.gz ({PARID: (lat, lon)}). Tries each CENTROIDS file until one parses."""
    work = Path(work); work.mkdir(parents=True, exist_ok=True)
    for i, url in enumerate(CENTROIDS):
        dest = work / f"centroids_{i}.csv"
        try:
            _download(url, dest)
        except Exception as e:
            print(f"centroids: could not download {url}: {e}")
            continue
        rd = csv.DictReader(open(dest, newline="", encoding="utf-8", errors="replace"))
        cols = rd.fieldnames or []
        kid = _pick(cols, ["parid", "pin", "parcel_id", "mapblocklo"])
        klat = _pick(cols, ["latitude", "lat", "intptlat", "y"])
        klon = _pick(cols, ["longitude", "lon", "long", "intptlon", "x"])
        print(f"centroids file {i}: columns {cols[:25]} -> id={kid} lat={klat} lon={klon}")
        if not (kid and klat and klon):
            continue
        XY = {}
        for r in rd:
            lat, lon = _num(r[klat]), _num(r[klon])
            if lat is None or lon is None or not (40.0 < lat < 41.0 and -80.6 < lon < -79.4):
                continue
            XY[(r[kid] or "").strip().upper().replace("-", "")] = (lat, lon)
        if len(XY) < 100000:
            print(f"centroids file {i}: only {len(XY)} usable points, skipping")
            continue
        with gzip.open(XY_CACHE, "wb", compresslevel=5) as f:
            pickle.dump(XY, f, protocol=pickle.HIGHEST_PROTOCOL)
        cov = f"; {sum(1 for p in parids if p in XY) / max(1, len(parids)):.1%} of residential parcels have one" if parids else ""
        print(f"centroids: {len(XY)} parcels -> {XY_CACHE}{cov}")
        return True
    print("::warning::no parcel centroids: ARV falls back to assessor neighborhood / municipality")
    return False


# ---------------------------------------------------------------- queries
class County:
    def __init__(self, path=CACHE):
        with gzip.open(path, "rb") as f:
            d = pickle.load(f)
        self.built, self.P, self.ADDR, self.flips = d["built"], d["P"], d["ADDR"], d["flips"]
        self.version = d.get("v", 1)  # 2 = keeps the comp-tool house details (fb, hb, style, bsmt, garage, ...)
        self.S = d["S"]
        fk = {(f["pid"], f["sale_d"]) for f in self.flips}
        self.C, self.CM = defaultdict(list), defaultdict(list)
        self.SP = defaultdict(list)  # every recorded sale by parcel: (date, price, sale type)
        for pid, d_, price, desc in d["S"]:
            self.SP[pid].append((d_, price, desc))
        for pid, d_, price, desc in d["S"]:
            p = self.P[pid]
            if desc in MARKET and p["sqft"] and p["sqft"] >= 400 and price >= 20000 and p["fmv"]:
                c = {"pid": pid, "d": d_, "price": price, "sqft": p["sqft"], "beds": p["beds"], "units": p["units"],
                     "ppsf": price / p["sqft"], "ratio": price / p["fmv"], "flip": (pid, d_) in fk, "school": p["school"]}
                self.C[p["nb"]].append(c)
                self.CM[p["muni"]].append(c)
        self.HZ = self.HS = None
        # How often a market buy of $25k-150k got flipped within 18 months, per municipality (scripts/risk.py)
        buys = {(f["pid"], f["buy_d"]) for f in self.flips}
        cut = dt.date.fromisoformat(self.built) - dt.timedelta(days=548)
        n, k = defaultdict(int), defaultdict(int)
        for pid, d_, price, desc in d["S"]:
            if desc in MARKET and 25000 <= price <= 150000 and dt.date(2023, 1, 1) <= d_ <= cut:
                m = self.P[pid]["muni"]
                n[m] += 1
                k[m] += (pid, d_) in buys
        self.area = {m: {"n": n[m], "flipped": k[m], "rate": round(k[m] / n[m], 4)} for m in n}
        self.FN = defaultdict(list)
        for f in self.flips:
            self.FN[self.P[f["pid"]]["nb"]].append(f)
        # parcel coordinates (optional) + a grid of comps for distance searches
        self.XY = {}
        if XY_CACHE.exists():
            with gzip.open(XY_CACHE, "rb") as f:
                self.XY = pickle.load(f)
        self.G = defaultdict(list)
        for cs in self.C.values():
            for c in cs:
                xy = self.XY.get(c["pid"])
                if xy:
                    c["lat"], c["lon"] = xy
                    self.G[(int(xy[0] // G_LAT), int(xy[1] // G_LON))].append(c)
        self.size_exp = ARV_CFG.get("size_exp") or self.fit_size_exp()

    def fit_size_exp(self, months=36):
        """Price ~ sqft^b within an assessor neighborhood: least squares on log price vs log sqft, neighborhood means removed.
        Single-family market sales of $50k+ in the last `months`. Clamped to 0.3-1.0."""
        lo = dt.date.fromisoformat(self.built) - dt.timedelta(days=int(months * 30.5))
        sxy = sxx = 0.0
        for cs in self.C.values():
            pts = [(math.log(c["sqft"]), math.log(c["price"])) for c in cs if c["units"] == 1 and c["price"] >= 50000 and c["d"] >= lo]
            if len(pts) < 5:
                continue
            mx, my = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
            sxy += sum((x - mx) * (y - my) for x, y in pts)
            sxx += sum((x - mx) ** 2 for x, _ in pts)
        return round(min(1.0, max(0.3, sxy / sxx)), 3) if sxx else 0.6

    # parcel lookup ---------------------------------------------------
    def miles(self, pid, lat, lng):
        """Miles from a parcel to a map point, or None when either has no position."""
        xy = self.XY.get(pid)
        if not xy or not lat or not lng:
            return None
        return math.hypot((xy[0] - float(lat)) * MI_LAT, (xy[1] - float(lng)) * MI_LON)

    def in_place(self, pid, place):
        """Does the county put this parcel in the town or neighborhood named? "Pittsburgh" says nothing: it is also the
        mailing city of dozens of boroughs."""
        p, w = self.P[pid], place_words(place)
        if not w or w == "PITTSBURGH":
            return False
        names = [p.get(k) for k in ("muni", "nbname", "city")]
        if "PITTSBURGH" in place_words(p.get("muni")) and pid in self.XY:  # the city's neighborhoods, from their outlines
            from area_lookup import hood_at
            names.append(hood_at(*self.XY[pid]))
        return any(re.search(rf"\b{re.escape(w)}\b", place_words(n)) for n in names)

    def wrong_house(self, pid, zip5=None, city=None, lat=None, lng=None):
        """True when a parcel can't be the listing's house: another ZIP, and too far from the listing's map point (or, with
        no map point, not in its town). Duquesne's 414 Grant Ave got Millvale's (Yomi, 2026-12-31)."""
        p = self.P.get(pid)
        if not p or not zip5 or p["zip"] == str(zip5)[:5]:
            return False
        d = self.miles(pid, lat, lng)
        if d is not None:
            return d > MATCH_MILES
        return bool(p["zip"]) and not self.in_place(pid, city)

    def match(self, line1, zip5=None, city=None, lat=None, lng=None):
        """Address line -> PARID (or None). House number + street + ZIP; else a house with that number and street whose place
        checks out: within MATCH_MILES of the map point, or in the town named when there is no map point."""
        hn, street = split_line1(line1)
        if not hn:
            return None
        zip5 = str(zip5)[:5] if zip5 else None
        if zip5:
            ids = set(self.ADDR.get(f"{hn}|{street}|{zip5}") or [])
            if len(ids) == 1:
                return ids.pop()
        ids = set(self.ADDR.get(f"{hn}|{street}") or [])
        if not zip5:
            return self._by_place(hn, street, ids, city, lat, lng)
        z = [i for i in ids if self.P[i]["zip"] == zip5]
        if len(z) == 1:
            return z[0]
        near = [i for i in ids if not self.wrong_house(i, zip5, city, lat, lng)] if not z else []
        if len(near) == 1:
            return near[0]
        # street written without its suffix on one side ("Jenny Lind" vs "JENNY LIND ST")
        if self.HZ is None:
            self.HZ = defaultdict(list)
            for k, ids in self.ADDR.items():
                parts = k.split("|")
                if len(parts) == 3:
                    self.HZ[f"{parts[0]}|{parts[2]}"].append((_SUFX.sub("", parts[1]), ids))
        base = _SUFX.sub("", street)
        cands = {i for b, ids in self.HZ.get(f"{hn}|{zip5}", []) if b == base for i in ids}
        return cands.pop() if len(cands) == 1 else None

    def _by_place(self, hn, street, ids, city, lat, lng):
        """No ZIP ("806 Gallion in Brookline"): the one house with that number and street, suffix or not, in the place named
        or by the map point. With neither, only a full street name that is unique in the county."""
        if self.HS is None:
            self.HS = defaultdict(set)
            for k, v in self.ADDR.items():
                parts = k.split("|")
                if len(parts) == 2:
                    self.HS[f"{parts[0]}|{_SUFX.sub('', parts[1])}"].update(v)
        cands = ids or (self.HS.get(f"{hn}|{street}") or set() if not _SUFX.search(street) else self.HS.get(f"{hn}|{_SUFX.sub('', street)}") or set())
        if lat and lng:
            ok = [i for i in cands if (self.miles(i, lat, lng) or 99) <= MATCH_MILES]
        elif city:
            ok = [i for i in cands if self.in_place(i, city)]
            if not ok and place_words(city) == "PITTSBURGH":
                ok = [i for i in cands if "PITTSBURGH" in place_words(self.P[i]["muni"])]
        else:
            ok = list(ids)
        return ok[0] if len(ok) == 1 else None

    # ARV -------------------------------------------------------------
    def _cands(self, p, pid, when, months, tol, scope, sqft):
        lo = when - dt.timedelta(days=int(months * 30.5))
        pool = self.C[p["nb"]] if scope == "nb" else self.CM[p["muni"]]
        return [c for c in pool if lo <= c["d"] < when and c["pid"] != pid and c["units"] == p["units"]
                and (1 - tol) * sqft <= c["sqft"] <= (1 + tol) * sqft]

    @staticmethod
    def _q(xs, f):
        xs = sorted(xs)
        return xs[min(len(xs) - 1, int(f * len(xs)))]

    def _method(self, p, pid, when, sqft, tol, key, base, hide_flips=False):
        for scope in ("nb", "muni"):
            cs = self._cands(p, pid, when, 18, tol, scope, sqft)
            fl = [c[key] for c in cs if c["flip"] and not hide_flips]
            if len(fl) >= 2:
                return st.median(fl) * base, f"{len(fl)} flip resales ({'neighborhood' if scope == 'nb' else 'municipality'})", cs
            if len(cs) >= 5:
                return self._q([c[key] for c in cs], 0.75) * base, f"top quarter of {len(cs)} sales ({'neighborhood' if scope == 'nb' else 'municipality'})", cs
        return None, None, []

    def arv(self, pid, when=None, sqft=None, list_price=None, method=None, hide_flips=False):
        """County ARV for a parcel as of `when` (default today). sqft overrides the county's living area.
        method: "v2" (distance rings, size exponent; the default once switched in reference/onmarket_config.json arv.method)
        or "v1" (the original). hide_flips (backtest only) treats no sale as a flip, to test the fallback path."""
        method = method or ARV_CFG.get("method", "v1")
        r = (self.arv_v2 if method == "v2" else self.arv_v1)(pid, when or dt.date.today(), sqft, hide_flips)
        if r.get("county_arv") and list_price and list_price >= ARV_CFG.get("check_min_list", 40000):
            mult = r["county_arv"] / list_price
            r["county_arv_check"] = mult > ARV_CFG.get("check_multiple", 2.5)
            if r["county_arv_check"]:
                r["county_arv_note"] += f"; CHECK: ARV is {mult:.1f}x the list price"
        return r

    def arv_v1(self, pid, when, sqft=None, hide_flips=False):
        """The original method (Oct 2026): flips in the neighborhood/municipality, else the top quarter of sales; linear $/sqft."""
        p = self.P.get(pid)
        if not p:
            return {"county_arv": None, "county_arv_note": "not a residential parcel in county records"}
        sqft = sqft or p["sqft"]
        if not sqft or not p["fmv"]:
            return {"county_arv": None, "county_arv_note": "county record has no living area or assessment"}
        a, ma, ca = self._method(p, pid, when, sqft, 0.30, "ppsf", sqft, hide_flips)
        b, mb, cb = self._method(p, pid, when, sqft, 0.35, "ratio", p["fmv"], hide_flips)
        est = (a + b) / 2 if a and b else (a or b)
        if not est:
            return {"county_arv": None, "county_arv_note": "too few comparable sales nearby"}
        agree = abs(a - b) / est if a and b else None
        conf = "high" if agree is not None and agree < 0.25 and est >= 100000 else "low"
        why = [] if conf == "high" else (["only one method had comps"] if agree is None else
                                         [f"the two methods differ by {agree:.0%}"] if agree >= 0.25 else []) + (["under $100k, where it tends to read high"] if est < 100000 else [])
        comps = {(c["pid"], c["d"]): c for c in ca + cb}.values()
        top = sorted(comps, key=lambda c: (not c["flip"], -c["d"].toordinal()))[:8]
        return {
            "county_arv": round(est, -2), "county_arv_conf": conf, "county_arv_comps": len(comps),
            "county_arv_flips": sum(1 for c in comps if c["flip"] and not hide_flips),
            "county_arv_method": "flips" if "flip" in (ma or mb or "") else "fallback",
            "county_arv_parts": [a, b],
            "county_arv_note": (f"${a:,.0f} by $/sqft ({ma}); ${b:,.0f} by price/assessed ({mb})" if a and b else
                                f"${est:,.0f} by {'$/sqft' if a else 'price/assessed'} ({ma or mb})")
                               + f"; {conf} confidence" + (f": {', '.join(why)}" if why else ""),
            "county_arv_top": [{"addr": self.P[c["pid"]]["addr"], "date": c["d"].isoformat(), "price": c["price"],
                                "sqft": c["sqft"], "beds": c["beds"], "flip": c["flip"]} for c in top],
        }

    # v2 ----------------------------------------------------------------
    FLIP_RINGS = [(0.5, 18), (1.0, 18), (1.0, 24), (1.5, 24), (2.0, 24)]    # (miles, months), widened in this order
    FALLBACK_RINGS = [(0.5, 18), (1.0, 18), (1.0, 24)]
    NO_XY_RINGS = [("nb", 18), ("nb", 24), ("muni", 24)]                     # parcels without coordinates

    def _pool(self, p, pid, when, ring, months):
        """Sales before `when` within `ring` miles (or 'nb'/'muni') and `months`, with their distance in miles."""
        lo = when - dt.timedelta(days=int(months * 30.5))
        xy = self.XY.get(pid)
        if ring in ("nb", "muni") or not xy:
            pool = self.C[p["nb"]] if ring == "nb" else self.CM[p["muni"]]
            return [(c, None) for c in pool if lo <= c["d"] < when and c["pid"] != pid]
        lat, lon = xy
        gi, gj, k = int(lat // G_LAT), int(lon // G_LON), int(ring / 0.68) + 1
        out = []
        for i in range(gi - k, gi + k + 1):
            for j in range(gj - k, gj + k + 1):
                for c in self.G.get((i, j), ()):
                    if not (lo <= c["d"] < when) or c["pid"] == pid:
                        continue
                    d = math.hypot((c["lat"] - lat) * MI_LAT, (c["lon"] - lon) * MI_LON)
                    # past a mile, stay in the same school district (rivers and district lines split markets)
                    if d <= ring and (ring <= 1.0 or c["school"] == p["school"]):
                        out.append((c, d))
        return out

    @staticmethod
    def _like(c, p, sqft, tol, beds_tol):
        return (c["units"] == p["units"] and (1 - tol) * sqft <= c["sqft"] <= (1 + tol) * sqft
                and (beds_tol is None or c["beds"] is None or p["beds"] is None or abs(c["beds"] - p["beds"]) <= beds_tol))

    def arv_v2(self, pid, when, sqft=None, hide_flips=False):
        """Flip resales of similar houses (same units, size +-30%, beds +-1) in widening distance rings: 3+ flips is the
        normal case; 2 flips is medium confidence. Each comp's price is size-adjusted as price x (subject/comp sqft)^b.
        No flips within 2 miles: the 70th percentile of similar sales (size +-20%, beds +-1) within a mile, low confidence."""
        p = self.P.get(pid)
        if not p:
            return {"county_arv": None, "county_arv_note": "not a residential parcel in county records"}
        sqft = sqft or p["sqft"]
        if not sqft or not p["fmv"]:
            return {"county_arv": None, "county_arv_note": "county record has no living area or assessment"}
        b, w = self.size_exp, ARV_CFG.get("weight_size", 0.5)
        has_xy = pid in self.XY
        rings = self.FLIP_RINGS if has_xy else self.NO_XY_RINGS
        where = lambda r, m: (f"within {r:g} mi" if isinstance(r, float) else "same neighborhood" if r == "nb" else "same municipality") + f", {m} months"
        pick, two = None, None
        for r, m in rings:
            cs = [(c, d) for c, d in self._pool(p, pid, when, r, m) if c["flip"] and not hide_flips and self._like(c, p, sqft, 0.30, 1)]
            if len(cs) >= 3:
                pick = (cs, r, m)
                break
            if len(cs) == 2 and not two:
                two = (cs, r, m)
        pick = pick or two
        if pick:
            cs, r, m = pick
            kind, q = "flips", None
            label = f"{len(cs)} flip resales {where(r, m)}"
        else:
            for r, m in (self.FALLBACK_RINGS if has_xy else self.NO_XY_RINGS):
                cs = [(c, d) for c, d in self._pool(p, pid, when, r, m) if self._like(c, p, sqft, 0.20, 1)]
                if len(cs) >= 5:
                    break
            else:
                return {"county_arv": None, "county_arv_note": "too few comparable sales nearby", "county_arv_method": None}
            kind, q = "fallback", ARV_CFG.get("fallback_pct", 0.70)
            label = f"{q:.0%} percentile of {len(cs)} similar sales {where(r, m)} (no flips nearby)"
        sz = [c["price"] * (sqft / c["sqft"]) ** b for c, _ in cs]
        ra = [c["ratio"] for c, _ in cs]
        a = st.median(sz) if q is None else self._q(sz, q)
        bb = (st.median(ra) if q is None else self._q(ra, q)) * p["fmv"]
        est = w * a + (1 - w) * bb
        agree = abs(a - bb) / est
        why = []
        if kind == "fallback":
            conf = "low"
            why.append("no flips of a similar house within 2 miles")
        else:
            conf = "high" if len(cs) >= 3 else "medium"
            if len(cs) < 3:
                why.append("only 2 flips")
            if agree >= 0.25:
                conf = "medium"; why.append(f"the two methods differ by {agree:.0%}")
            if est < 100000:
                conf = "medium" if conf == "high" else conf; why.append("under $100k, where it tends to read high")
        dists = [d for _, d in cs if d is not None]
        top = sorted(cs, key=lambda x: (x[1] if x[1] is not None else 9, -x[0]["d"].toordinal()))[:8]
        return {
            "county_arv": round(est, -2), "county_arv_conf": conf, "county_arv_comps": len(cs),
            "county_arv_flips": len(cs) if kind == "flips" else 0, "county_arv_method": kind,
            "county_arv_radius_mi": r if isinstance(r, float) else None,
            "county_arv_parts": [a, bb],
            "county_arv_note": f"${a:,.0f} by size-adjusted price, ${bb:,.0f} by price/assessed ({label}"
                               + (f", median {st.median(dists):.1f} mi away" if dists else "") + f"); {conf} confidence"
                               + (f": {', '.join(why)}" if why else ""),
            "county_arv_top": [{"addr": self.P[c["pid"]]["addr"], "date": c["d"].isoformat(), "price": c["price"],
                                "sqft": c["sqft"], "beds": c["beds"], "flip": c["flip"] and not hide_flips,
                                "miles": round(d, 2) if d is not None else None} for c, d in top],
        }

    def flips_like(self, pid, beds=None, sqft=None, months=24, when=None):
        """Flips resold in the same assessor neighborhood in the last `months` with beds within 1 and size within 25%."""
        when = when or dt.date.today()
        p = self.P.get(pid)
        if not p:
            return []
        beds = beds if beds is not None else p["beds"]
        sqft = sqft or p["sqft"]
        lo = when - dt.timedelta(days=int(months * 30.5))
        out = []
        for f in self.FN[p["nb"]]:
            q = self.P[f["pid"]]
            if f["pid"] == pid or not (lo <= f["sale_d"] <= when):
                continue
            if beds is not None and q["beds"] is not None and abs(q["beds"] - beds) > 1:
                continue
            if sqft and q["sqft"] and not (0.75 * sqft <= q["sqft"] <= 1.25 * sqft):
                continue
            out.append({"addr": q["addr"], "buy": f["buy"], "buy_date": f["buy_d"].isoformat(), "sale": f["sale"],
                        "sale_date": f["sale_d"].isoformat(), "days": f["days"], "beds": q["beds"], "sqft": q["sqft"]})
        return sorted(out, key=lambda x: x["sale_date"], reverse=True)

    def sale_between(self, pid, start, end):
        """First real sale of a parcel recorded from `start` to `end` (dates): {date, price, type} or None.
        Skips family, corrective and multi-parcel deeds and token prices (under $1,000)."""
        for d_, price, desc in self.SP.get(pid, []):
            if start <= d_ <= end and price >= 1000 and desc not in NOT_A_BUY:
                return {"date": d_.isoformat(), "price": price, "type": desc}
        return None

    def last_sale(self, pid):
        """(date, price) of the last real sale: the assessment record's, else the sales files' (the record's date is empty
        on nearly every Allegheny parcel). Same sale types as sale_between."""
        p = self.P.get(pid) or {}
        if p.get("last_sale"):
            return p["last_sale"], p.get("last_price")
        real = [(d_, price) for d_, price, desc in self.SP.get(pid, []) if price >= 1000 and desc not in NOT_A_BUY]
        if not real:
            return None, p.get("last_price")
        d_, price = max(real)
        return d_.isoformat(), price

    def assessed_rec(self, pid):
        """Same shape as state/assessed.json entries, for deal.property_tax."""
        p = self.P.get(pid) or {}
        return {"fmv": p.get("fmv"), "county": p.get("county"), "land": p.get("land"), "bldg": p.get("bldg"),
                "lot": p.get("lot"), "muni": p.get("muni"), "school": p.get("school"), "cond": p.get("cond")} if p else None


# ---------------------------------------------------------------- sheriff
def good_fit(C, pid, when=None, cfg=None):
    """Does a house fit the pattern of the past good sheriff deals? reference/scoring_config.json good_deal_pattern.
    (fits, median $/sqft of ordinary sales nearby); (None, None) when the county doesn't know the house."""
    G = cfg or json.load(open(ROOT / "reference" / "scoring_config.json"))["good_deal_pattern"]
    p = C.P.get(pid)
    if not p:
        return None, None
    near = [c["ppsf"] for c, d in C._pool(p, pid, when or dt.date.today(), max(1.0, G["near_miles"]), G["near_months"])
            if d is not None and d <= G["near_miles"] and c["units"] == 1]
    med = st.median(near) if len(near) >= G["near_min_sales"] else None
    fits = (p["units"] == 1 and G["min_sqft"] <= (p["sqft"] or 0) <= G["max_sqft"] and (p["yr"] or 0) >= G["min_year"]
            and p["cond"] in G["conditions"] and med is not None and med >= G["near_ppsf"])
    return bool(fits), round(med) if med is not None else None


def sheriff(payload_path):
    """County ARV on every Sheriff Sale property (first parcel), plus the county's size, beds and year. scripts/score.py turns it
    into the ARV used. Takes the CRM payload or a plain list of classified cases."""
    C = County()
    payload = json.load(open(payload_path))
    props = payload["properties"] if isinstance(payload, dict) else [c for c in payload if c.get("bucket") != "excluded"]
    n = 0
    zc = ROOT / "state" / "zillow_cache.json"
    cache = json.load(open(zc)) if zc.exists() else {}
    for p in props:
        for k in [k for k in p if k.startswith("county_arv") or k in ("good_fit", "near_ppsf", "arv_by_size")]:
            del p[k]
        addr = (p.get("address") or "").split(";")[0].strip()
        parcels = [x.strip() for x in (p.get("portal_parcel") or "").split(";") if x.strip()]
        pid = parcels[0].replace("-", "") if parcels else ""
        if pid not in C.P and len(parcels) == 1 and (not pid[:1].isdigit() or pid[10:] != "000000"):
            # a parcel number with a sub-number the county writes another way: find the house by its address
            alt = C.match(addr, p.get("zip"))
            if alt:
                pid = alt
                p["portal_parcel"] = f"{alt[:4]}-{alt[4]}-{alt[5:10]}-{alt[10:14]}-{alt[14:]}"
        if not pid:
            continue
        h = C.P.get(pid) or {}
        # One size for the ARV and the repairs: Zillow's, as on the On-Market page, else the county's. When the two differ,
        # scripts/score.py works out both and keeps the lower max bid (Yomi, 2026-12-31): a small difference in size can
        # change which sales are compared, and the ARV with it.
        zsq = (cache.get(f"{addr.lower()}|{p.get('zip') or ''}") or {}).get("sqft") or p.get("sqft")
        r = C.arv(pid, sqft=zsq or None)
        r.pop("county_arv_top", None)
        p.update({k: v for k, v in r.items()})
        if zsq and h.get("sqft") and abs(zsq / h["sqft"] - 1) > SIZE_SAME:
            r2 = C.arv(pid)
            r2.pop("county_arv_top", None)
            p["arv_by_size"] = [{"sqft": zsq, "from": "Zillow", **r}, {"sqft": h["sqft"], "from": "the county", **r2}]
        p.update({k: v for k, v in (("county_sqft", h.get("sqft")), ("county_beds", h.get("beds")), ("county_year", h.get("yr"))) if v})
        fits, near = good_fit(C, pid)
        if fits is not None:
            p["good_fit"], p["near_ppsf"] = bool(fits and len(parcels) == 1), near
        n += bool(r.get("county_arv"))
    json.dump(payload, open(payload_path, "w"), indent=1, default=str)
    if isinstance(payload, dict):
        json.dump(dict(sorted(C.area.items())), open(ROOT / "state" / "area_flip_rates.json", "w"), indent=0)
    print(f"county ARV on {n} of {len(props)} sheriff properties, {sum(bool(p.get('good_fit')) for p in props)} fit the good-deal pattern "
          f"(county data as of {C.built})")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "build":
        build(sys.argv[2] if len(sys.argv) > 2 else "/tmp/county")
    elif cmd == "xy":
        build_xy(sys.argv[2] if len(sys.argv) > 2 else "/tmp/county")
    elif cmd == "sheriff":
        sheriff(sys.argv[2])
    else:
        sys.exit(__doc__)
