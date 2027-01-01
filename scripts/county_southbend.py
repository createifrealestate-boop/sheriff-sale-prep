"""St. Joseph County, Indiana (South Bend) records in the same shape as scripts/county.py's Allegheny cache, so County.arv()
runs on them unchanged.

Data (public, no key):
  City of South Bend GIS, LandRecords/Parcels_County layer  every county parcel: class, assessment, finished sqft, shape
  STATS Indiana sales disclosure files (SDF_<year>.zip)     every sale filed with the county, refreshed through the year
The GIS table also holds owner names and mailing addresses: they are never requested, so they are never downloaded or kept.
Not in the records: bedrooms, bathrooms, year built, condition. Comps are matched on size, units and distance only.

Sales are labelled from the deed facts: quit-claim, no payment, several parcels and partial interests are not market sales;
sheriff deeds count as a buy but not as a resale. The assessor's own "valid" mark is not used: it is filled in months late
and leaves out most renovated houses. A flip = county.py's rule (resold 60-548 days later for 1.4x+, $25k+ more, $50k+).
Usage: COUNTY_CACHE=cache_southbend/county.pkl.gz python3 scripts/county_southbend.py build [workdir]
"""
import csv, datetime as dt, gzip, io, json, pickle, re, statistics as st, subprocess, sys, urllib.parse, zipfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from county import CACHE, XY_CACHE, MARKET, NOT_A_BUY, _download, _num, norm_street, split_line1  # noqa: E402

GIS = "https://gis.southbendin.gov/arcgis/rest/services/LandRecords/Parcels_County/MapServer/0/query"
SDF = "https://www.stats.indiana.edu/sdfdata/SDF_{}.zip"
FIRST_YEAR = 2023
FIELDS = ["OBJECTID", "PARCELSTAT", "CLASSCODE", "neighborho", "PROP_ADDR", "PROP_CITY", "PROP_ZIP", "REALLANDVA", "REALIMPROV",
          "Total_Fini", "SALESDATE", "SALESPRICE", "PastTNetTa", "EXEMPT1", "EXEMPT2", "EXEMPT3", "ACREAGE", "last_edited_date"]
# Taxing district = last three digits of the state parcel number: (place, school corporation). State 2026 budget order.
DISTRICTS = {
    "001": ("Centre Township", "SB"), "002": ("South Bend", "SB"), "003": ("Clay Township", "SB"), "004": ("South Bend", "SB"),
    "005": ("Mishawaka", "SB"), "006": ("Indian Village", "SB"), "007": ("Roseland", "SB"), "008": ("German Township", "SB"),
    "009": ("South Bend", "SB"), "010": ("Greene Township", "SB"), "011": ("Harris Township", "PHM"), "014": ("Lincoln Township", "JG"),
    "015": ("Walkerton", "JG"), "016": ("Madison Township", "PHM"), "017": ("Olive Township", "NP"), "018": ("New Carlisle", "NP"),
    "022": ("Mishawaka", "PHM"), "023": ("Mishawaka", "MISH"), "025": ("Portage Township", "SB"), "026": ("South Bend", "SB"),
    "027": ("Union Township", "UN"), "028": ("Lakeville", "UN"), "029": ("Warren Township", "SB"), "030": ("Osceola", "PHM"),
    "031": ("Penn Township", "PHM"), "032": ("Penn Township", "MISH"), "033": ("South Bend", "PHM"), "034": ("Liberty Township", "JG"),
    "035": ("North Liberty", "JG"), "036": ("Mishawaka", "PHM"), "037": ("South Bend", "SB"),
}
UNITS = {"51": 1, "52": 2, "53": 3}  # state class codes: one-, two-, three-family (mobile homes 54x and condos 55x left out)


def _get(params):
    r = subprocess.run(["curl", "-sSL", "-f", "--retry", "3", "-m", "180", "-A", "Mozilla/5.0", GIS + "?" + urllib.parse.urlencode(params)],
                       capture_output=True, check=True)
    d = json.loads(r.stdout)
    if "error" in d:
        raise RuntimeError(d["error"])
    return d


def parcels(work):
    """Every house parcel (class 51x-53x) with its attributes and the centre of its shape."""
    out, last = [], -1
    while True:
        d = _get({"where": f"OBJECTID > {last} AND (CLASSCODE LIKE '51%' OR CLASSCODE LIKE '52%' OR CLASSCODE LIKE '53%')",
                  "outFields": ",".join(FIELDS), "orderByFields": "OBJECTID", "resultRecordCount": 1000, "returnGeometry": "true",
                  "outSR": 4326, "geometryPrecision": 6, "maxAllowableOffset": 0.0001, "f": "json"})
        fs = d.get("features") or []
        if not fs:
            break
        for f in fs:
            a = f["attributes"]
            pts = [p for ring in (f.get("geometry") or {}).get("rings") or [] for p in ring]
            if pts:
                xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                a["_xy"] = (round((min(ys) + max(ys)) / 2, 6), round((min(xs) + max(xs)) / 2, 6))
            out.append(a)
        last = max(f["attributes"]["OBJECTID"] for f in fs)
    json.dump(out, open(work / "parcels.json", "w"))
    return out


def _rows(z, name):
    """The yearly files are tab-separated, UTF-16 in some years and UTF-8 in others."""
    with z.open(name) as f:
        enc = "utf-16" if f.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    with z.open(name) as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding=enc, errors="replace"), delimiter="\t")


def sales(work):
    """[(parcel digits, date, price, sale type)] for St. Joseph County (71)."""
    csv.field_size_limit(10 ** 9)
    yes = lambda x, k: (x.get(k) or "").strip().upper() == "Y"
    out = {}
    for y in range(FIRST_YEAR, dt.date.today().year + 1):
        try:
            _download(SDF.format(y), work / f"sdf_{y}.zip")
        except subprocess.CalledProcessError:
            if y == dt.date.today().year and dt.date.today().month < 4:
                print(f"::warning::no {y} sales file yet")
                continue
            raise
        try:
            z = zipfile.ZipFile(work / f"sdf_{y}.zip")
        except zipfile.BadZipFile:  # before the new year's file is out, the site can answer with a page instead of an error
            if y == dt.date.today().year and dt.date.today().month < 4:
                print(f"::warning::no {y} sales file yet (the download is not a zip)")
                continue
            raise RuntimeError(f"the {y} sales file is not a zip")
        D, on = {}, defaultdict(set)
        for x in _rows(z, "SALEDISC.txt"):
            if (x.get("County_ID") or "").strip().lstrip("0") == "71":
                D[x["SDF_ID"]] = x
        for x in _rows(z, "SALEPARCEL.txt"):
            if x["SDF_ID"] in D:
                on[x["SDF_ID"]].add(re.sub(r"\D", "", x.get("A1_Parcel_Number") or ""))
        for i, x in D.items():
            price = (_num(x.get("E1_Sales_Price")) or 0) / 100  # the files give cents
            d = (x.get("C7_Conveyance_Date") or "")[:10]
            if price <= 0 or not re.match(r"20\d\d-\d\d-\d\d$", d) or dt.date.fromisoformat(d) > dt.date.today():
                continue
            t = ("MULTI-PARCEL SALE" if len(on[i]) != 1 else "QUIT CLAIM" if yes(x, "C3_Quitclaim") else
                 "LOVE AND AFFECTION SALE" if (x.get("B1_Valuable_Consider") or "").strip().upper() == "N" else
                 "NOT APPLICABLE" if yes(x, "B6_Partial_Interest") or yes(x, "B4_Trade") or yes(x, "B10_Charity") else
                 "SHERIFF SALE" if yes(x, "C1_Sheriff_Sale") else
                 "VACANT LAND" if yes(x, "B3_Vacant_Land") else "VALID SALE")
            for pid in on[i]:
                out[(pid, d, price)] = t
    return sorted((p, dt.date.fromisoformat(d), pr, t) for (p, d, pr), t in out.items())


def find_flips(S):
    by, flips = defaultdict(list), []
    for s in S:
        by[s[0]].append(s)
    for pid, ss in by.items():
        for i, b in enumerate(ss):
            if b[3] in NOT_A_BUY or b[3] == "VACANT LAND" or b[2] < 3000:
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
    return flips


def _day(s):
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", str(s or ""))
    return dt.date(int(m[3]), int(m[1]), int(m[2])).isoformat() if m else None


def build(work, report=None):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    raw = parcels(work)
    P, ADDR, XY, tax = {}, defaultdict(list), {}, defaultdict(list)
    for a in raw:
        pid = re.sub(r"\D", "", a["PARCELSTAT"] or "")
        units = UNITS.get(str(a["CLASSCODE"] or "").strip()[:2])
        if len(pid) != 18 or not units:
            continue
        hn, street = split_line1(a["PROP_ADDR"])
        muni, school = DISTRICTS.get(pid[-3:], ("St. Joseph County", ""))
        land, bldg = _num(a["REALLANDVA"]) or 0, _num(a["REALIMPROV"]) or 0
        z = str(a["PROP_ZIP"] or "").strip()[:5]
        ex = " ".join(str(a.get(k) or "") for k in ("EXEMPT1", "EXEMPT2", "EXEMPT3")).upper()
        sqft = _num(a["Total_Fini"]) or None
        P[pid] = {
            "units": units, "use": str(a["CLASSCODE"]).strip(), "nb": (str(a["neighborho"] or "").strip() or pid[-3:]), "nbname": "", "muni": muni,
            "school": school, "zip": z, "sqft": sqft, "beds": None, "baths": None, "yr": None, "cond": "", "grade": "",
            "addr": f"{hn or ''} {street or ''}".strip(), "fmv": (land + bldg) or None, "land": land, "bldg": bldg, "county": (land + bldg) or None,
            "lot": round((_num(a["ACREAGE"]) or 0) * 43560) or None, "homestead": "HMSTD" in ex,  # "Std Hmstd Deduct" = the owner lives there
            "last_sale": _day(a["SALESDATE"]) or "", "last_price": _num(a["SALESPRICE"]) if _day(a["SALESDATE"]) else None,
            "fb": None, "hb": None, "style": "", "stories": None, "bsmt": "", "garage": None, "cdu": "", "city": str(a["PROP_CITY"] or "").strip().title(),
        }
        if a.get("_xy"):
            XY[pid] = a["_xy"]
        if hn and street:
            ADDR[f"{hn}|{street}|{z}"].append(pid)
            ADDR[f"{hn}|{street}"].append(pid)
        t = _num(re.sub(r"[^\d.]", "", str(a["PastTNetTa"] or "")))  # the last full year's bills (TNETTAX is 0 until the new bills are out)
        if t and land + bldg > 20000:
            tax[(pid[-3:], ex.strip()[:24])].append(1000 * t / (land + bldg))
    every = sales(work)
    S = [s for s in every if s[0] in P and s[3] != "VACANT LAND"]
    for pid, d, price, t in S:  # the sales files are newer than the GIS table's last-sale column
        if t not in NOT_A_BUY and d.isoformat() >= (P[pid]["last_sale"] or ""):
            P[pid]["last_sale"], P[pid]["last_price"] = d.isoformat(), price
    flips = find_flips(S)
    today, newest = dt.date.today(), max((s[1] for s in S), default=dt.date(2000, 1, 1))
    sized = sum(1 for p in P.values() if p["sqft"])
    print(f"South Bend: {len(P)} houses ({sized} with a size, {len(XY)} with a location), {len(S)} sales to {newest}, {len(flips)} flips")
    # never replace a good cache with a half-empty download
    problems = [f"{len(P)} houses" if len(P) < 75000 else "", f"{sized} sizes" if sized < 70000 else "", f"{len(S)} sales" if len(S) < 10000 else "",
                f"{len(XY)} parcel points" if len(XY) < 75000 else "", f"newest sale {newest}" if (today - newest).days > 150 else ""]
    if report:
        diagnose(report, P, S, flips, tax, raw)
    if any(problems):
        raise SystemExit("South Bend data looks wrong, keeping the old cache: " + ", ".join(p for p in problems if p))
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(CACHE, "wb", compresslevel=5) as f:
        pickle.dump({"built": today.isoformat(), "v": 2, "P": P, "ADDR": dict(ADDR), "S": S, "flips": flips}, f, protocol=pickle.HIGHEST_PROTOCOL)
    with gzip.open(XY_CACHE, "wb", compresslevel=5) as f:
        pickle.dump(XY, f, protocol=pickle.HIGHEST_PROTOCOL)


def diagnose(path, P, S, flips, tax, raw):
    """Counts only (no names, no addresses): how complete the records are and what investors' tax bills really are."""
    L = [f"houses {len(P)}; sales {len(S)}; flips {len(flips)}",
         f"sale types {Counter(s[3] for s in S).most_common()}", f"sales by year {sorted(Counter(s[1].year for s in S).items())}",
         f"last months {sorted(Counter(s[1].isoformat()[:7] for s in S).items())[-6:]}",
         f"flips by resale year {sorted(Counter(f['sale_d'].year for f in flips).items())}; South Bend only {sum(P[f['pid']]['muni'] == 'South Bend' for f in flips)}",
         f"median flip {st.median(f['buy'] for f in flips):,.0f} -> {st.median(f['sale'] for f in flips):,.0f}" if flips else "no flips",
         f"units {Counter(p['units'] for p in P.values())}; places {Counter(p['muni'] for p in P.values()).most_common(12)}",
         f"no size {sum(not p['sqft'] for p in P.values())}; no assessment {sum(not p['fmv'] for p in P.values())}; no address {sum(not p['addr'] for p in P.values())}",
         f"assessor areas {len({p['nb'] for p in P.values()})}; exemption codes {Counter(str(a.get('EXEMPT1')) for a in raw).most_common(8)}",
         f"last edited {Counter(str(a.get('last_edited_date'))[:6] for a in raw).most_common(3)}",
         "net tax per $1,000 assessed, by district and exemption (30+ houses):"]
    L += [f"  {k}: median {st.median(v):.2f} (n {len(v)})" for k, v in sorted(tax.items()) if len(v) >= 30]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    if sys.argv[1:2] != ["build"]:
        raise SystemExit(__doc__)
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    rep = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--report=")), None)
    build(args[0] if args else "/tmp/southbend", rep)
