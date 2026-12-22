"""City of Milwaukee records in the same shape as scripts/county.py's Allegheny cache, so County.arv() runs on them unchanged.

Data (data.milwaukee.gov, Creative Commons Attribution, no key):
  property-sales-data  arm's-length sales by year (price, date, size, beds, baths); refreshed every month or two
  mprop                every parcel, daily (assessment, size, last deed and its transfer fee, owner-occupied)
  parcel-outlines      parcel shapes -> centroids; neighborhoods -> neighborhood names
File addresses change with each refresh, so they are looked up in the portal's catalog on every build.
A flip = an arm's-length sale resold 60-548 days later for 1.4x+, $25k+ more and $50k+ (county.py's rule). Buys that the
city does not count as arm's-length (foreclosures, some wholesale) are missing, so flips are undercounted, not overcounted.
Owner names are never kept. Usage: COUNTY_CACHE=cache_milwaukee/county.pkl.gz python3 scripts/county_milwaukee.py build [workdir]
"""
import csv, datetime as dt, gzip, json, pickle, sys, urllib.request, zipfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from county import CACHE, XY_CACHE, NOT_A_BUY, _download, _num, norm_street  # noqa: E402

API = "https://data.milwaukee.gov/api/3/action/package_show?id="
FIRST_YEAR = 2023
FEE = 0.003  # Wisconsin transfer fee: $3 per $1,000 of price, so price = fee / 0.003


def resources(ds):
    req = urllib.request.Request(API + ds, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read())["result"]["resources"]


def day(s):
    s = (s or "").split(" ")[0].split("T")[0]
    if not s or s == "NULL":
        return None
    return dt.date.fromisoformat(s) if "-" in s else dt.datetime.strptime(s, "%m/%d/%Y").date()


def _shapes(z, work):
    import pyproj, shapefile
    d = work / z.stem
    zipfile.ZipFile(z).extractall(d)
    shp = next(d.rglob("*.shp"))
    t = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(shp.with_suffix(".prj").read_text()), 4326, always_xy=True)
    return shapefile.Reader(str(shp)), t


def _inside(x, y, ring):
    hit, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i], ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def neighborhoods(work):
    """[(name, bbox, [rings])] in lon/lat."""
    _download(next(r["url"] for r in resources("neighborhoods") if r["format"] == "SHP"), work / "neighborhood.zip")
    sf, t = _shapes(work / "neighborhood.zip", work)
    names = [f[0] for f in sf.fields[1:]]
    k = next((i for i, n in enumerate(names) if "NEIGHBOR" in n.upper()), None)
    if k is None:
        k = next(i for i, n in enumerate(names) if "NAME" in n.upper())
    out = []
    for sr in sf.iterShapeRecords():
        pts = [t.transform(*p[:2]) for p in sr.shape.points]
        ends = list(sr.shape.parts)[1:] + [len(pts)]
        rings = [pts[a:b] for a, b in zip(sr.shape.parts, ends)]
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        out.append((str(sr.record[k]).strip().title(), (min(xs), min(ys), max(xs), max(ys)), rings))
    return out


def build(work):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    parcels = [r for r in resources("parcel-outlines") if (r.get("name") or "").strip() == "ParcelPolygonTax"]
    _download(parcels[0]["url"], work / "parcels.zip")
    sf, t = _shapes(work / "parcels.zip", work)
    names = [f[0].upper() for f in sf.fields[1:]]
    k = next(i for i, n in enumerate(names) if "TAXKEY" in n)
    XY = {}
    for sr in sf.iterShapeRecords():
        if sr.shape.points:
            b = sr.shape.bbox
            lon, lat = t.transform((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            XY[str(sr.record[k]).zfill(10)] = (round(lat, 6), round(lon, 6))
    hoods = neighborhoods(work)

    def hood(pid):
        if pid not in XY:
            return ""
        lat, lon = XY[pid]
        return next((n for n, b, rings in hoods if b[0] <= lon <= b[2] and b[1] <= lat <= b[3]
                     and sum(_inside(lon, lat, r) for r in rings) % 2), "")

    _download(next(r["url"] for r in resources("mprop") if r["format"] == "CSV"), work / "mprop.csv")
    P, ADDR = {}, defaultdict(list)
    for m in csv.DictReader(open(work / "mprop.csv", newline="", encoding="utf-8-sig", errors="replace")):
        units = int(_num(m["NR_UNITS"]) or 0)
        # LAND_USE_GP 1-4: single-family, two-family, small multi-family, condo (keeps shops and offices out)
        if not 1 <= units <= 4 or m["LAND_USE_GP"] not in ("1", "2", "3", "4") or not (_num(m["BLDG_AREA"]) or 0) > 0:
            continue
        pid = m["TAXKEY"].zfill(10)
        street = norm_street(" ".join(x for x in (m["SDIR"], m["STREET"], m["STTYPE"]) if x))
        z, lo = (m["GEO_ZIP_CODE"] or "")[:5], int(_num(m["HOUSE_NR_LO"]) or 0)
        hi = int(_num(m["HOUSE_NR_HI"]) or lo)
        fee, name = _num(m["CONVEY_FEE"]) or 0, hood(pid)
        P[pid] = {
            "units": units, "use": m["BLDG_TYPE"], "nb": m["NEIGHBORHOOD"], "nbname": name, "muni": name or "Milwaukee", "school": "Milwaukee",
            "zip": z, "sqft": _num(m["BLDG_AREA"]), "beds": _num(m["BEDROOMS"]) or None,
            "baths": (_num(m["BATHS"]) or 0) + 0.5 * (_num(m["POWDER_ROOMS"]) or 0), "yr": _num(m["YR_BUILT"]) or None, "cond": "", "grade": "",
            "addr": f"{lo} {street}", "fmv": _num(m["C_A_TOTAL"]) or None, "land": _num(m["C_A_LAND"]), "bldg": _num(m["C_A_IMPRV"]),
            "county": _num(m["C_A_TOTAL"]), "lot": _num(m["LOT_AREA"]), "homestead": (m["OWN_OCPD"] or "").strip() == "O",
            "last_sale": (m["CONVEY_DATE"] or "")[:10], "last_price": round(fee / FEE) if fee > 0 else None,
            "fb": _num(m["BATHS"]), "hb": _num(m["POWDER_ROOMS"]), "style": "", "stories": _num(m["NR_STORIES"]),
            "bsmt": m["BASEMENT"] or "", "garage": _num(m["PARKING_SPACES"]), "cdu": "", "city": "Milwaukee",
        }
        for h in range(lo, min(hi, lo + 20) + 1):  # a duplex is one parcel with a house-number range
            ADDR[f"{h}|{street}|{z}"].append(pid)
            ADDR[f"{h}|{street}"].append(pid)

    S = set()
    years = {int(r["name"].strip()): r["url"] for r in resources("property-sales-data") if (r.get("name") or "").strip().isdigit()}
    for y in sorted(y for y in years if y >= FIRST_YEAR):
        _download(years[y], work / f"sales_{y}.csv")
        for s in csv.DictReader(open(work / f"sales_{y}.csv", newline="", encoding="utf-8-sig", errors="replace")):
            pid, d, price = s["taxkey"].zfill(10), day(s["Sale_date"]), _num(s["Sale_price"])
            vacant = (s.get("SoldasVacantFlag") or s.get("SoldAsVacantLand") or "0").strip().upper() in ("1", "Y")
            if s["PropType"] == "Residential" and pid in P and d and price and not vacant:
                S.add((pid, d, price, "VALID SALE"))
    S = sorted(S)
    by, flips = defaultdict(list), []
    for s in S:
        by[s[0]].append(s)
    for pid, ss in by.items():
        for i, b in enumerate(ss):
            for r in ss[i + 1:]:
                days = (r[1] - b[1]).days
                if days < 60:
                    continue
                if days <= 548 and r[2] >= 1.4 * b[2] and r[2] - b[2] >= 25000 and r[2] >= 50000:
                    flips.append({"pid": pid, "buy_d": b[1], "buy": b[2], "buy_type": b[3], "sale_d": r[1], "sale": r[2], "days": days})
                break
    today, newest = dt.date.today(), max((s[1] for s in S), default=dt.date(2000, 1, 1))
    # never replace a good cache with a half-empty download
    problems = [f"{len(P)} houses" if len(P) < 120000 else "", f"{len(S)} sales" if len(S) < 10000 else "",
                f"{len(XY)} parcel points" if len(XY) < 120000 else "", f"newest sale {newest}" if (today - newest).days > 200 else ""]
    if any(problems):
        raise SystemExit("Milwaukee data looks wrong, keeping the old cache: " + ", ".join(p for p in problems if p))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(CACHE, "wb", compresslevel=5) as f:
        pickle.dump({"built": today.isoformat(), "v": 2, "P": P, "ADDR": dict(ADDR), "S": S, "flips": flips}, f, protocol=pickle.HIGHEST_PROTOCOL)
    with gzip.open(XY_CACHE, "wb", compresslevel=5) as f:
        pickle.dump(XY, f, protocol=pickle.HIGHEST_PROTOCOL)
    named = sum(1 for p in P.values() if p["nbname"])
    print(f"Milwaukee cache: {len(P)} houses ({named} in a named neighborhood), {len(S)} sales to {newest}, {len(flips)} flips -> {CACHE}")


if __name__ == "__main__":
    if sys.argv[1:2] != ["build"]:
        raise SystemExit(__doc__)
    build(sys.argv[2] if len(sys.argv) > 2 else "/tmp/milwaukee")
