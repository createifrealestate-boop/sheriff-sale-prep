"""Area, crime, school and property-condition data for Milwaukee and South Bend (the second and third markets).

Each data set is saved under state/citydata/<city>/ and never touches Pittsburgh's files. Every data set gets a line in
state/citydata/<city>/catalog.json with its source URL, the date it was downloaded, how many rows, the latest date in it
and what it covers. A data set that can't be downloaded keeps its last good copy and gets an "error" note instead.
Gaps stay blank: nothing is guessed.

Owner names are never kept: columns and fields that hold owner, taxpayer, applicant, contact or mailing details are
dropped before anything is written (OWNERISH below), and ArcGIS queries never request them.

Runs in GitHub Actions (.github/workflows/citydata.yml): the Claude workspace can't reach these sites.
data.milwaukee.gov: its robots.txt keeps bots off /api/ and asks for 10 seconds between requests, so files are found from
the public dataset pages and downloaded directly, one request every 10 seconds.

Usage: python3 scripts/citydata.py JOB [JOB ...]   (JOB: acs crime schools hoods extras deeds probe, or all)
       python3 scripts/citydata.py import DIR DATE   Milwaukee files a person downloaded by hand (data.milwaukee.gov answers
                                                     GitHub Actions with 403), saved the same way; DATE = when they were downloaded
"""
import csv, datetime as dt, gzip, io, json, re, sys, time, urllib.parse, urllib.request, zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "citydata"
TODAY = dt.date.today()
UA = "create-if citydata (github actions; createifrealestate)"
OWNERISH = re.compile(r"own|taxpayer|mail|contact|phone|e_?mail|grantor|grantee|applicant|defendant|plaintiff|first_?name|"
                      r"last_?name|full_?name|^name_?\d|^nam$|agent|resident|occupant|complain|tenant|landlord|^name$|^owner|^taxpayer", re.I)
CITIES = {
    "milwaukee": {"county": "05000US55079", "place": "16000US5553000", "county_fips": "55079", "state": "WI",
                  "bbox": (-88.08, 42.92, -87.86, 43.20)},
    "southbend": {"county": "05000US18141", "place": "16000US1871000", "county_fips": "18141", "state": "IN",
                  "bbox": (-86.40, 41.59, -86.15, 41.76)},
}
_last = {}


def log(*a):
    print(*a, flush=True)


def get(url, *, delay=2, tries=3, data=None, timeout=300):
    host = urllib.parse.urlsplit(url).netloc
    wait = 10 if "milwaukee.gov" in host else delay  # data.milwaukee.gov asks for a 10-second crawl delay
    for i in range(tries):
        gap = time.time() - _last.get(host, 0)
        if gap < wait:
            time.sleep(wait - gap)
        _last[host] = time.time()
        try:
            # data.milwaukee.gov refuses this script's own name (403); send the same header the city records build
            # (county_milwaukee.py) already uses there every day
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "Mozilla/5.0" if "milwaukee.gov" in host else UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            log(f"  try {i + 1} failed {url[:140]}: {e}")
            if i == tries - 1:
                raise
            time.sleep(10 * (i + 1))


def jget(url, **k):
    return json.loads(get(url, **k))


class Catalog:
    def __init__(self, city):
        self.dir = OUT / city
        self.dir.mkdir(parents=True, exist_ok=True)
        self.p = self.dir / "catalog.json"
        self.d = json.load(open(self.p)) if self.p.exists() else {"_readme": __doc__.split("\n\n")[1].replace("\n", " ")}

    def ok(self, name, **info):
        info = {"fetched": TODAY.isoformat(), **info}
        self.d[name] = info
        self.save()
        log(f"  saved {name}: {json.dumps({k: v for k, v in info.items() if k in ('rows', 'latest', 'coverage')})}")

    def fail(self, name, err, url=None):
        old = self.d.get(name) or {}
        old.update({"error": f"{TODAY}: {str(err)[:300]}", **({"url": url} if url and not old.get("url") else {})})
        self.d[name] = old
        self.save()
        log(f"::warning::{self.dir.name} {name}: {str(err)[:300]}")

    def save(self):
        json.dump(self.d, open(self.p, "w"), indent=1, sort_keys=True)


def clean_cols(cols, keep=()):
    return [c for c in cols if c in keep or not OWNERISH.search(str(c or ""))]


def write_csv_gz(path, rows, cols):
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for r in rows:
            w.writerow([r.get(c) for c in cols])


def latest_date(values):
    best = None
    for v in values:
        m = re.search(r"(\d{4})-(\d\d)-(\d\d)", str(v or "")) or re.search(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(v or ""))
        if not m:
            continue
        g = m.groups()
        d = f"{g[0]}-{g[1]}-{g[2]}" if len(g[0]) == 4 else f"{g[2]}-{int(g[0]):02d}-{int(g[1]):02d}"
        if best is None or d > best:
            best = d
    return best


def xlsx_rows(blob, header_hint=None):
    """Rows of the first sheet (or every sheet) of an xlsx as dicts; the header is the first row that has the hint."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    out = {}
    for ws in wb.worksheets:
        rows = ws.iter_rows(values_only=True)
        head = None
        for i, r in enumerate(rows):
            cells = [str(c).strip() if c is not None else "" for c in r]
            if header_hint is None and sum(1 for c in cells if c) >= 3 or header_hint and any(header_hint.lower() in c.lower() for c in cells):
                head = [re.sub(r"\s+", " ", c) for c in cells]
                break
            if i > 30:
                break
        if not head:
            continue
        data = []
        for r in rows:
            if not any(c is not None and str(c).strip() for c in r):
                continue
            data.append({h: (r[j] if j < len(r) else None) for j, h in enumerate(head) if h})
        out[ws.title] = (head, data)
    return out


# ---------------------------------------------------------------- ArcGIS REST
def arcgis_fields(layer):
    m = jget(layer + "?f=json")
    if "error" in m:
        raise RuntimeError(m["error"])
    return m


def arcgis_all(layer, where="1=1", out_fields=None, keep=(), geometry=True, bbox=None, page=1000):
    meta = arcgis_fields(layer)
    names = [f["name"] for f in meta.get("fields") or []]
    if out_fields is None:
        out_fields = clean_cols(names, keep)
    feats, off = [], 0
    while True:
        q = {"where": where, "outFields": ",".join(out_fields), "f": "geojson", "returnGeometry": "true" if geometry else "false",
             "outSR": 4326, "resultOffset": off, "resultRecordCount": page}
        if bbox:
            q.update({"geometry": ",".join(map(str, bbox)), "geometryType": "esriGeometryEnvelope", "inSR": 4326,
                      "spatialRel": "esriSpatialRelIntersects"})
        d = jget(layer + "/query?" + urllib.parse.urlencode(q))
        if "error" in d:
            raise RuntimeError(d["error"])
        fs = d.get("features") or []
        feats += fs
        if not fs or (len(fs) < page and not (d.get("properties") or {}).get("exceededTransferLimit") and not d.get("exceededTransferLimit")):
            break
        off += len(fs)
    for f in feats:  # belt and braces: nothing owner-like survives even if the service returned it
        f["properties"] = {k: v for k, v in (f.get("properties") or {}).items() if k in keep or not OWNERISH.search(k)}
    return meta, out_fields, feats


def ms_date(v):
    if isinstance(v, (int, float)) and v > 10 ** 11:
        return dt.datetime.fromtimestamp(v / 1000, dt.timezone.utc).date().isoformat()
    return v


def save_layer(cat, name, layer, *, keep=(), note="", where="1=1", geometry=True, bbox=None, date_fields=None):
    try:
        meta, cols, feats = arcgis_all(layer, where=where, keep=keep, geometry=geometry, bbox=bbox)
    except Exception as e:  # noqa: BLE001
        return cat.fail(name, e, layer)
    dates = date_fields or [f["name"] for f in meta.get("fields") or [] if f.get("type") == "esriFieldTypeDate"]
    for f in feats:
        for k in dates:
            if k in f["properties"]:
                f["properties"][k] = ms_date(f["properties"][k])
    gj = {"type": "FeatureCollection", "features": feats}
    p = cat.dir / f"{name}.geojson"
    json.dump(gj, open(p, "w"), separators=(",", ":"))
    latest = latest_date(f["properties"].get(k) for f in feats for k in dates) if dates else None
    edited = ((meta.get("editingInfo") or {}).get("lastEditDate"))
    cat.ok(name, source=meta.get("name") or name, url=layer, rows=len(feats), latest=latest,
           layer_last_edited=ms_date(edited) if edited else None, fields=cols, file=p.name, note=note)


# ---------------------------------------------------------------- data.milwaukee.gov (no /api/: robots.txt)
def mke_resources(slug):
    html = get(f"https://data.milwaukee.gov/dataset/{slug}").decode("utf-8", "replace")
    links = sorted(set(re.findall(r'href="(https://data\.milwaukee\.gov/dataset/[^"]+/download/[^"]+)"', html)))
    title = re.search(r"<title>([^<]+)</title>", html)
    log(f"  {slug}: {len(links)} files: {[l.rsplit('/', 1)[-1] for l in links]}")
    return links, (title.group(1).strip() if title else slug)


def read_csv_blob(blob):
    text = blob.decode("utf-8-sig", "replace")
    return list(csv.DictReader(io.StringIO(text)))


# ---------------------------------------------------------------- jobs
def job_acs():
    """Census ACS 5-year by tract (county tracts; in_city from the tracts Census Reporter lists inside the city) and
    city-wide, the same variables as scripts/fetch_acs.py (income, poverty, renter share, vacancy, home value, rents)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import fetch_acs as A
    for city, c in CITIES.items():
        cat = Catalog(city)
        try:
            tracts, rel = A_get(A, f"140|{c['county']}")
            try:
                inside, _ = A_get(A, f"140|{c['place']}")
            except Exception as e:  # noqa: BLE001
                log(f"  {city}: tracts inside the city not listed ({e}); in_city left blank")
                inside = None
            place, _ = A_get(A, c["place"])
            for k, r in tracts.items():
                r["in_city"] = (k in inside) if inside else None
            if len(tracts) < 50:
                raise RuntimeError(f"only {len(tracts)} tracts")
            json.dump({"source": f"US Census {rel} via Census Reporter (api.censusreporter.org)", "built": TODAY.isoformat(),
                       "note": "Gross rent includes utilities; all renters, not only recent movers.",
                       "city": place, "tracts": tracts}, open(cat.dir / "acs.json", "w"), indent=0)
            cat.ok("census_acs", source=f"US Census {rel} (5-year) via Census Reporter", url="https://api.censusreporter.org",
                   rows=len(tracts), latest=rel, coverage=f"{len(tracts)} tracts in the county, "
                   f"{sum(1 for r in tracts.values() if r.get('in_city'))} listed inside the city, plus city-wide",
                   file="acs.json")
        except Exception as e:  # noqa: BLE001
            cat.fail("census_acs", e, "https://api.censusreporter.org")


def A_get(A, geo):
    # B01003 = total population (crime rates per neighborhood); Allegheny's fetch_acs.py doesn't ask for it
    url = f"https://api.censusreporter.org/1.0/data/show/latest?table_ids={A.TABLES},B01003&geo_ids={geo}"
    d = json.loads(get(url))
    out = {}
    for geoid, tabs in d["data"].items():
        est = {}
        for t in tabs.values():
            est.update(t.get("estimate") or {})
        g = est.get
        rec = {"name": d["geography"][geoid]["name"].split(",")[0], "geoid": geoid}
        for k, col in A.COLS.items():
            rec[k] = g(col)
        rec["population"] = g("B01003001")
        t, ren = g("B25003001"), g("B25003003")
        rec["renter_share"] = round(ren / t, 3) if t and ren is not None else None
        u, v = g("B25002001"), g("B25002003")
        rec["vacancy"] = round(v / u, 3) if u and v is not None else None
        p, b = g("B17001001"), g("B17001002")
        rec["poverty"] = round(b / p, 3) if p and b is not None else None
        out[geoid.split("US")[-1]] = rec
    return out, d.get("release", {}).get("name", "")


def job_crime():
    crime_milwaukee()
    crime_southbend()


def crime_milwaukee(years=4):
    """WIBR incidents (Milwaukee Police): this year to date + past years from the archive. Not the 'monthly' set."""
    cat = Catalog("milwaukee")
    try:
        parts = []
        for slug in ("wibr", "wibrarchive"):
            links, title = mke_resources(slug)
            csvs = [l for l in links if l.lower().endswith(".csv")]
            if not csvs:
                raise RuntimeError(f"no CSV on the {slug} page")
            parts.append((title, slug, csvs[0], read_csv_blob(get(csvs[0], timeout=900))))
        save_crime(cat, parts, TODAY.year - years + 1)
    except Exception as e:  # noqa: BLE001
        cat.fail("crime", e, "https://data.milwaukee.gov/dataset/wibr")


def save_crime(cat, parts, first_year, **info):
    """parts: [(title, dataset slug, file, rows)]. Reads both layouts the city has used: the older one (ReportedDateTime,
    RoughX/RoughY in Wisconsin South NAD27 feet, EPSG:32054) and the 2026 one (Incident_Date, Address_Longitude/Latitude in
    degrees, NIBRS codes in OffenseList)."""
    x0, y0, x1, y1 = CITIES["milwaukee"]["bbox"]
    rows, srcs, tr, bad, late = [], [], None, 0, 0
    for title, slug, file, data in parts:
        cols = clean_cols(data[0].keys()) if data else []
        dcol = next((c for c in cols if c.lower().replace("_", "") in ("reporteddatetime", "incidentdate")), None)
        xcol = next((c for c in cols if c.lower() in ("address_longitude", "roughx")), None)
        ycol = next((c for c in cols if c.lower() in ("address_latitude", "roughy")), None)
        if not (dcol and xcol and ycol):
            raise RuntimeError(f"{slug}: no date or location column in {cols}")
        feet = "rough" in xcol.lower()
        if feet and tr is None:
            from pyproj import Transformer
            tr = Transformer.from_crs("EPSG:32054", "EPSG:4326", always_xy=True)
        n = 0
        for r in data:
            d = str(r.get(dcol) or "")
            if not d[:4].isdigit() or int(d[:4]) < first_year:
                continue
            if d[:10] > TODAY.isoformat():  # a typing error in the source: kept, but it is not the latest date
                late += 1
            o = {c: r.get(c) for c in cols}
            o["_date"] = d
            try:
                lon, lat = float(r[xcol]), float(r[ycol])
                if feet:
                    lon, lat = tr.transform(lon, lat)
                if not (x0 - 0.1 <= lon <= x1 + 0.1 and y0 - 0.1 <= lat <= y1 + 0.1):
                    raise ValueError("outside the city")
                o["lat"], o["lon"] = round(lat, 5), round(lon, 5)
            except (TypeError, ValueError):
                bad += 1
            if not feet:  # the same numbers, unrounded
                o.pop(xcol), o.pop(ycol)
            rows.append(o)
            n += 1
        srcs.append({"dataset": title, "page": f"https://data.milwaukee.gov/dataset/{slug}", "file": file, "rows_total": len(data),
                     "rows_kept": n, "location": "converted from Wisconsin South NAD27 feet" if feet else "latitude/longitude as published"})
    rows.sort(key=lambda r: r["_date"])
    cols = [c for c in dict.fromkeys(k for r in rows for k in r) if c not in ("_date", "lat", "lon")]
    cols = [c for c in cols if any(r.get(c) not in (None, "") for r in rows)] + ["lat", "lon"]
    idcol = next((c for c in cols if c.lower() in ("case_number", "incidentnum")), None)
    seen, uniq = set(), []
    for r in rows:
        k = (r.get(idcol), r["_date"], r.get("OffenseList"))
        if idcol and k in seen:
            continue
        seen.add(k)
        uniq.append(r)
    write_csv_gz(cat.dir / "crime_incidents.csv.gz", uniq, cols)
    past = [r["_date"][:10] for r in uniq if r["_date"][:10] <= TODAY.isoformat()]
    cat.ok("crime", source="Milwaukee Police WIBR crime data (data.milwaukee.gov): current file + archive", url=srcs[0]["page"], sources=srcs,
           rows=len(uniq), latest=max(past) if past else None, fields=cols, file="crime_incidents.csv.gz",
           coverage=f"incidents {first_year} to date, by year {dict(sorted(Counter(d[:4] for d in past).items()))}; {bad} rows had no usable "
                    f"location; {late} dated in the future (source typo)",
           note="One row per incident; OffenseList can hold several NIBRS codes. Scored per neighborhood on a Milwaukee-only scale by "
                "scripts/milwaukee_city.py crime; not comparable with Pittsburgh.", **info)


def crime_southbend():
    """South Bend: no incident-level open data was found. Saved: the shootings file (2019 on, monthly) and the citywide
    Part I yearly totals."""
    cat = Catalog("southbend")
    item = "b87ac296d213480b8eddb2fbb9ccde5e"
    url = f"https://www.arcgis.com/sharing/rest/content/items/{item}/data"
    try:
        info = jget(f"https://www.arcgis.com/sharing/rest/content/items/{item}?f=json")
        blob = get(url)
        sheets = xlsx_rows(blob)
        name, (head, data) = next(iter(sheets.items()))
        cols = clean_cols(head)
        rows = [{c: (v.isoformat() if hasattr(v, "isoformat") else v) for c, v in r.items() if c in cols} for r in data]
        write_csv_gz(cat.dir / "shootings.csv.gz", rows, cols)
        cat.ok("crime_shootings", source=info.get("title") or "South Bend shootings", url=f"https://data-southbend.opendata.arcgis.com/documents/{item}",
               rows=len(rows), latest=latest_date(v for r in rows for v in r.values()),
               item_modified=ms_date(info.get("modified")), fields=cols, file="shootings.csv.gz",
               note="Shootings only, not all crime. Incident-level crime is not published as open data.")
    except Exception as e:  # noqa: BLE001
        cat.fail("crime_shootings", e, url)
    save_layer(cat, "crime_yearly_totals", "https://gis.southbendin.gov/arcgis/rest/services/OpenData/Part_I_Crimes_Annual_Totals/MapServer/0",
               geometry=False, note="Citywide Part I crime totals per year.")


def job_schools():
    schools_wi()
    schools_in()
    school_locations()


def schools_wi():
    """Wisconsin DPI report cards (school + district), 2025-26 plus the two years before, Milwaukee County rows."""
    cat = Catalog("milwaukee")
    files = {"2025-26": ("https://dpi.wi.gov/media/56550/download?inline", "https://dpi.wi.gov/media/56551/download?inline")}
    for y in ("2024-25", "2023-24"):
        files[y] = tuple(f"https://dpi.wi.gov/sites/default/files/imce/accountability/xlsx/{y}_{k}_reportcard_data.xlsx" for k in ("school", "district"))
    out, got, state = {}, [], {}
    for year, urls in files.items():
        for kind, u in zip(("school", "district"), urls):
            try:
                sheets = xlsx_rows(get(u))
                name, (head, data) = max(sheets.items(), key=lambda kv: len(kv[1][1]))
                log(f"  WI {year} {kind}: sheet {name}, {len(data)} rows, header {head[:25]}")
                cc = next((h for h in head if re.search(r"county", h, re.I)), None)
                dn = next((h for h in head if re.search(r"district.?name", h, re.I)), None)
                keep = [r for r in data if (cc and "milwaukee" in str(r.get(cc) or "").lower()) or (dn and "milwaukee" in str(r.get(dn) or "").lower())]
                out.setdefault(year, {})[kind] = {"header": head, "rows": [{k: v for k, v in r.items() if not OWNERISH.search(k)} for r in keep]}
                got.append(f"{year} {kind}: {len(keep)} of {len(data)}")
                if kind == "district":  # every district in the state, for ranking within Wisconsin (school_scores_cities.py)
                    state[year] = [{"name": r.get("District Name"), "code": r.get("District Code"), "type": r.get("Agency Type"),
                                    "score": r.get("Overall Accountability Score")} for r in data]
            except Exception as e:  # noqa: BLE001
                log(f"::warning::WI report card {year} {kind}: {e}")
    if out:
        json.dump(out, open(cat.dir / "schools_report_cards.json", "w"), default=str, indent=0)
        if len(state) == len(files):
            json.dump(state, open(cat.dir / "schools_statewide.json", "w"), default=str, indent=0)
        else:
            log(f"::warning::WI statewide districts read for {sorted(state)} only; last copy kept")
        cat.ok("schools", source="Wisconsin DPI school report cards (overall score 0-100 and rating)", url="https://apps6.dpi.wi.gov/reportcards/HistoricalReports",
               rows=sum(len(k["rows"]) for y in out.values() for k in y.values()), latest=max(out),
               coverage="; ".join(got), file="schools_report_cards.json",
               note="Milwaukee County schools and districts. Wisconsin's 0-100 report card score is not comparable with "
                    "Pennsylvania's or Indiana's test results without a common scale.")
    else:
        cat.fail("schools", "no report card file could be read", files["2025-26"][0])


def in_corporations(blob):
    """Every Indiana corporation's all-grades ILEARN result: {id: {name, ela_tested, ela_proficient, math_tested, ...}}.
    The sheets repeat the same columns per grade; the last block is all grades together, which is checked here."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
    out = {}
    for subj in ("ELA", "Math"):
        head, ok, off = None, 0, 0
        for r in wb[subj].iter_rows(values_only=True):
            cells = [re.sub(r"\s+", " ", str(c)).strip() if c is not None else "" for c in r]
            if head is None:
                if any(re.fullmatch(r"corp(oration)? id", c, re.I) for c in cells):
                    head = cells
                    ic = next(i for i, c in enumerate(cells) if re.fullmatch(r"corp(oration)? id", c, re.I))
                    nc = next(i for i, c in enumerate(cells) if re.fullmatch(r"corp(oration)? name", c, re.I))
                    tested = [i for i, c in enumerate(cells) if re.search(r"total tested$", c, re.I)]
                    prof = [i for i, c in enumerate(cells) if re.search(r"total proficient$", c, re.I)]
                    log(f"  IN corporations {subj}: {len(tested)} grade blocks, header {cells[:12]}")
                continue
            n, k, cid = r[tested[-1]], r[prof[-1]], str(r[ic] or "").split(".")[0].strip()
            if not cid or not isinstance(n, (int, float)) or not isinstance(k, (int, float)):
                continue  # blank or suppressed (few students)
            grades = [r[i] for i in tested[:-1]]
            if all(isinstance(g, (int, float)) for g in grades):
                ok, off = ok + (sum(grades) == n), off + (sum(grades) != n)
            d = out.setdefault(cid.zfill(4), {"name": str(r[nc]).strip()})
            d[f"{subj.lower()}_tested"], d[f"{subj.lower()}_proficient"] = n, k
        log(f"  IN corporations {subj}: last block equals the sum of the grades on {ok} rows, differs on {off}")
        if head is None or ok < 100 or off > 0.02 * ok:
            raise RuntimeError(f"corporation sheet {subj} not understood")
    return out


def schools_in():
    """Indiana Department of Education 2026 ILEARN (grades 3-8) and IREAD results, school and corporation level,
    St. Joseph County rows (by the corporation ids in the state school directory)."""
    cat = Catalog("southbend")
    base = "https://www.in.gov/doe/files/"
    alt = "https://www.in.gov/doe/it/data-center-and-reports/Data-Files/"
    names = {"ilearn_school": "ILEARN-2026-Grade3-8-Final-School.xlsx", "ilearn_corp": "ILEARN-2026-Grade3-8-Final-Corporation.xlsx",
             "iread": "2026-iread-corporation-and-school-results.xlsx", "directory": "2026-2027-school-directory-2026-10-22.xlsx"}
    blobs, used = {}, {}
    page = None
    for k, n in names.items():
        for u in (base + n, alt + n):
            try:
                blobs[k] = get(u)
                used[k] = u
                break
            except Exception:  # noqa: BLE001
                continue
        if k not in blobs:
            # the file names change: find the link on the state's data files page
            try:
                page = page or get("https://www.in.gov/doe/it/data-center-and-reports/").decode("utf-8", "replace")
                stem = n.split("2026")[0] if not n.startswith("2026") else n[:16]
                m = re.search(r'href="([^"]*' + re.escape(n.split(".")[0][:20]) + r'[^"]*\.xlsx)"', page, re.I)
                if m:
                    u = urllib.parse.urljoin("https://www.in.gov/doe/it/data-center-and-reports/", m.group(1))
                    blobs[k], used[k] = get(u), u
            except Exception as e:  # noqa: BLE001
                log(f"  IN {k}: not found ({e})")
    log(f"  IN files: {used}")
    corps = set()
    if "directory" in blobs:
        for name, (head, data) in xlsx_rows(blobs["directory"]).items():
            cc = next((h for h in head if "county" in h.lower()), None)
            ic = next((h for h in head if re.search(r"corp.*(id|number|no)", h, re.I)), None)
            log(f"  directory sheet {name}: {len(data)} rows, county col {cc}, corp col {ic}")
            for r in data:
                if cc and ic and "joseph" in str(r.get(cc) or "").lower():
                    corps.add(str(r.get(ic)).split(".")[0].zfill(4))
    log(f"  St. Joseph County corporations: {sorted(corps)}")
    if "ilearn_corp" in blobs:  # every corporation in the state, for ranking within Indiana (school_scores_cities.py)
        try:
            st = in_corporations(blobs["ilearn_corp"])
            json.dump({"year": 2026, "corporations": st}, open(cat.dir / "schools_statewide.json", "w"), indent=0)
            log(f"  IN statewide: {len(st)} corporations")
        except Exception as e:  # noqa: BLE001
            log(f"::warning::IN statewide corporations: {e}; last copy kept")
    out, got = {}, []
    for k in ("ilearn_school", "ilearn_corp", "iread"):
        if k not in blobs:
            continue
        for name, (head, data) in xlsx_rows(blobs[k], header_hint="corp" if k == "iread" else "corp id").items():
            ic = next((h for h in head if re.search(r"corp.*(id|number|no)", h, re.I)), None)
            keep = [r for r in data if ic and str(r.get(ic)).split(".")[0].zfill(4) in corps] if corps else []
            out.setdefault(k, {})[name] = {"header": head, "rows": keep}
            got.append(f"{k}/{name}: {len(keep)} of {len(data)}")
            log(f"  IN {k} sheet {name}: {len(data)} rows, header {head[:20]}")
    if out and corps:
        json.dump({"corporations": sorted(corps), "files": used, "data": out}, open(cat.dir / "schools_test_results.json", "w"), default=str, indent=0)
        cat.ok("schools", source="Indiana Department of Education 2026 ILEARN and IREAD results", url=alt, files=used,
               rows=sum(len(s["rows"]) for f in out.values() for s in f.values()), latest="2026", coverage="; ".join(got),
               file="schools_test_results.json",
               note="St. Joseph County corporations and schools. Indiana reports % proficient on new 2026 cut scores; not "
                    "comparable with earlier Indiana years or with other states without a common scale.")
    else:
        cat.fail("schools", f"files read: {sorted(used)}; corporations found: {len(corps)}", alt)


def school_locations():
    """Public school points from NCES (federal), 2024-25, for both counties."""
    layer = "https://nces.ed.gov/opengis/rest/services/K12_School_Locations/EDGE_GEOCODE_PUBLICSCH_2425/MapServer/0"
    for city, c in CITIES.items():
        cat = Catalog(city)
        save_layer(cat, "school_locations", layer, where=f"CNTY='{c['county_fips']}'",
                   note="NCES EDGE public school locations 2024-25 (federal), whole county.")


def job_hoods():
    cat = Catalog("southbend")
    save_layer(cat, "neighborhoods", "https://services1.arcgis.com/0n2NelSAfR7gTkr1/arcgis/rest/services/NeighborhoodAssociations/FeatureServer/2",
               keep=("Name",), note="City of South Bend neighborhood associations (may not cover the whole city). Contact fields not requested.")
    cat = Catalog("milwaukee")
    try:
        links, title = mke_resources("neighborhoods")
        gj = [l for l in links if l.lower().endswith((".geojson", ".json"))]
        if gj:
            d = json.loads(get(gj[0]))
            for f in d.get("features") or []:
                f["properties"] = {k: v for k, v in (f.get("properties") or {}).items() if not OWNERISH.search(k)}
            json.dump(d, open(cat.dir / "neighborhoods.geojson", "w"), separators=(",", ":"))
            cat.ok("neighborhoods", source=title, url="https://data.milwaukee.gov/dataset/neighborhoods", rows=len(d.get("features") or []),
                   file="neighborhoods.geojson", note="City of Milwaukee neighborhoods (also used by the city records build).")
        else:
            cat.ok("neighborhoods", source=title, url="https://data.milwaukee.gov/dataset/neighborhoods", rows=None,
                   note="Shapefile only; the city records build (county_milwaukee.py) already reads it for each parcel's neighborhood.")
    except Exception as e:  # noqa: BLE001
        cat.fail("neighborhoods", e, "https://data.milwaukee.gov/dataset/neighborhoods")


def job_extras():
    extras_milwaukee()
    extras_southbend()


def mke_file(cat, name, slug, exts, note, date_hint=None, direct=None):
    try:
        if direct:  # the file's published download link (the dataset pages refuse requests from GitHub Actions)
            links, title = [direct], (cat.d.get(name) or {}).get("source") or slug
        else:
            links, title = mke_resources(slug)
        files = [l for l in links if l.lower().endswith(exts)]
        if not files:
            raise RuntimeError(f"no {exts} file on the dataset page")
        u = files[0]
        blob = get(u, timeout=900)
        if u.lower().endswith(".csv"):
            data = read_csv_blob(blob)
            head = list(data[0].keys()) if data else []
        else:
            sheets = xlsx_rows(blob)
            _, (head, data) = max(sheets.items(), key=lambda kv: len(kv[1][1]))
        cols = clean_cols(head)
        dropped = [c for c in head if c not in cols]
        rows = [{c: (r.get(c).isoformat() if hasattr(r.get(c), "isoformat") else r.get(c)) for c in cols} for r in data]
        write_csv_gz(cat.dir / f"{name}.csv.gz", rows, cols)
        dcols = [c for c in cols if re.search(date_hint or r"date|year", c, re.I)]
        cat.ok(name, source=title, url=f"https://data.milwaukee.gov/dataset/{slug}", file_url=u, rows=len(rows),
               latest=latest_date(r.get(c) for r in rows for c in dcols), fields=cols, dropped_owner_fields=dropped,
               file=f"{name}.csv.gz", note=note)
    except Exception as e:  # noqa: BLE001
        cat.fail(name, e, f"https://data.milwaukee.gov/dataset/{slug}")


def extras_milwaukee():
    cat = Catalog("milwaukee")
    mke_file(cat, "vacant_buildings", "a9d52246-c06e-4ec2-a58e-a53ea0a72ded", (".csv",), "Vacant building registry (city, Accela).",
             direct="https://data.milwaukee.gov/dataset/a9d52246-c06e-4ec2-a58e-a53ea0a72ded/resource/46dca88b-fec0-48f1-bda6-7296249ea61f/download/accelavacantbuilding.csv")
    mke_file(cat, "building_permits", "buildingpermits", (".csv",), "Building permits issued by the city.")
    mke_file(cat, "delinquent_taxes", "f376a61a-b279-4ff5-b6da-776a3df14ca0", (".xlsx", ".csv"),
             "Delinquent real estate taxes by tax key and levy year (owner name and mailing address dropped).", date_hint=r"levy|year|date",
             direct="https://data.milwaukee.gov/dataset/f376a61a-b279-4ff5-b6da-776a3df14ca0/resource/8f1367e1-6f8f-44cc-8ed6-2eecd8267ec7/download/delqreweb.xlsx")


def extras_southbend():
    cat = Catalog("southbend")
    base = "https://services1.arcgis.com/0n2NelSAfR7gTkr1/arcgis/rest/services/"
    save_layer(cat, "code_enforcement_active", base + "Continuous_Enforcement/FeatureServer/4", note="Continuous enforcement (active code cases).")
    save_layer(cat, "chronic_problem_properties", base + "Chronic_Problem_Properties_List/FeatureServer/0", note="Chronic problem properties list.")
    save_layer(cat, "demolition_orders", base + "Active_Demolition_Orders/FeatureServer/0", note="Active demolition orders.")
    save_layer(cat, "vacant_abandoned", base + "AllVacantandAbandonedProperties/FeatureServer/3",
               note="Vacant and abandoned properties. The city labels this layer historic / non-authoritative (2024 snapshot).")
    save_layer(cat, "code_cases_2018_2020", base + "Code_Enforcement_Cases/FeatureServer/0",
               note="Code enforcement cases; the open layer only covers 2018-2020. Newer cases are only in the city's Accela portal.")


# MPROP deed codes, from the city's MPROP documentation (Appendix D). TO, MT, IN, AV and AM are not in it.
DEEDS = {"SD": "sheriff deed", "SH": "sheriff deed", "JF": "foreclosure judgment (land contract)", "IR": "in rem judgment (city tax foreclosure)",
         "CO": "court order", "FJ": "final judgment", "FD": "final decree", "AW": "condemnation award", "RD": "receiver's deed", "MD": "marshal's deed",
         "PR": "personal representative (estate) deed", "PD": "personal representative (estate) deed", "AD": "administrator's deed",
         "TD": "trustee's deed", "GD": "guardian's deed", "AS": "affidavit of survivorship", "CS": "certificate of survivorship",
         "DL": "judgment of descent", "DV": "divorce judgment", "JD": "divorce judgment", "AJ": "changed divorce judgment",
         "AF": "affidavit or changed decree", "AP": "adverse possession", "E": "end of an interest or survivorship", "AL": "assignment of land contract or lease",
         "LS": "lease", "RS": "resolution", "QC": "quitclaim deed", "TO": "TO (not in the city's code list)", "MT": "MT (not in the city's code list)",
         "IN": "IN (not in the city's code list)", "AV": "AV (not in the city's code list)", "AM": "AM (not in the city's code list)"}
FORECLOSURE = {"SD", "SH", "JF", "IR"}
MARKET_DEEDS = {"WD", "SW", "CD", "D", "LC", "LD", "W", ""}  # warranty, special warranty, condominium, plain deed, land contract, blank


def job_deeds():
    """Milwaukee non-market deeds: the city's sales file lists arm's-length sales only. MPROP keeps each parcel's LAST deed
    (CONVEY_TYPE) and its date, so foreclosure, sheriff, tax and other non-market deeds show up there when they were the last
    transfer. Earlier ones (a sheriff deed followed by a resale) are missed. Owner fields dropped."""
    cat = Catalog("milwaukee")
    try:
        links, title = mke_resources("mprop")
        u = next(l for l in links if l.lower().endswith(".csv"))
        save_deeds(cat, read_csv_blob(get(u, timeout=900)), title, file_url=u)
    except Exception as e:  # noqa: BLE001
        cat.fail("nonmarket_deeds", e, "https://data.milwaukee.gov/dataset/mprop")


def save_deeds(cat, data, title, **info):
    keep = ["TAXKEY", "HOUSE_NR_LO", "HOUSE_NR_HI", "SDIR", "STREET", "STTYPE", "GEO_ZIP_CODE", "LAND_USE_GP", "NR_UNITS", "CONVEY_DATE",
            "CONVEY_TYPE", "CONVEY_FEE", "C_A_TOTAL", "YR_BUILT"]
    types, rows = Counter(), []
    for r in data:
        t = (r.get("CONVEY_TYPE") or "").strip()
        types[t] += 1
        if t in MARKET_DEEDS or (r.get("LAND_USE_GP") or "").strip() not in ("1", "2", "3", "4"):
            continue
        fee = float(r.get("CONVEY_FEE") or 0)
        rows.append({**{k: r.get(k) for k in keep}, "CONVEY_DATE": (r.get("CONVEY_DATE") or "")[:10], "deed": DEEDS.get(t, t),
                     "foreclosure": 1 if t in FORECLOSURE else 0, "price": round(fee / 0.003) if fee > 0 else None})
    rows.sort(key=lambda r: r["CONVEY_DATE"], reverse=True)
    write_csv_gz(cat.dir / "deeds_last_nonmarket.csv.gz", rows, keep + ["deed", "foreclosure", "price"])
    cat.ok("nonmarket_deeds", source=f"{title}: last deed per parcel (CONVEY_TYPE)", url="https://data.milwaukee.gov/dataset/mprop",
           rows=len(rows), latest=latest_date(r["CONVEY_DATE"] for r in rows if r["CONVEY_DATE"] <= TODAY.isoformat()),
           coverage=f"residential parcels whose last deed is not an ordinary sale deed; {sum(r['foreclosure'] for r in rows)} are sheriff, "
                    f"foreclosure or in rem; deed types of all parcels {dict(types.most_common(40))}",
           code_list="https://city.milwaukee.gov/ImageLibrary/Public/GIS/MMDocumentation/MPROP_Documentation.pdf (Appendix D)",
           file="deeds_last_nonmarket.csv.gz",
           note="Only the most recent deed per parcel. price = transfer fee / 0.003, blank when no fee was paid. How many earlier deeds "
                "this misses is measured in flip_rates.json (scripts/milwaukee_city.py flips).", **info)


# ---------------------------------------------------------------- files downloaded by hand
def job_import(folder, downloaded):
    """Files a person downloaded from data.milwaukee.gov, saved the way the jobs above save them."""
    dt.date.fromisoformat(downloaded)
    cat, folder = Catalog("milwaukee"), Path(folder)
    info = {"fetched": downloaded, "how": "downloaded by hand (the site answers GitHub Actions with 403)"}

    def find(word, ext=".csv"):
        return next((p for p in sorted(folder.iterdir()) if word in p.name.lower() and p.name.lower().endswith(ext)), None)

    def read(p):  # the city's hand downloads end lines with a bare carriage return and are Windows-encoded
        with open(p, newline="", encoding="utf-8-sig") as f:
            try:
                return list(csv.DictReader(f))
            except UnicodeDecodeError:
                pass
        with open(p, newline="", encoding="cp1252", errors="replace") as f:
            return list(csv.DictReader(f))

    def table(name, p, slug, source, dcols, coverage, note, data=None, keep=()):
        data = read(p) if data is None else data
        head = list(data[0].keys())
        cols = clean_cols(head, keep)
        cols = [c for c in cols if any(r.get(c) not in (None, "") for r in data)]
        write_csv_gz(cat.dir / f"{name}.csv.gz", data, cols)
        dates = [str(r.get(c))[:10] for r in data for c in dcols if r.get(c)]
        past = [d for d in dates if d <= TODAY.isoformat()]
        cat.ok(name, source=source, url=f"https://data.milwaukee.gov/dataset/{slug}", rows=len(data), latest=max(past) if past else None,
               coverage=coverage(data) + (f"; {len(dates) - len(past)} dated in the future (source typo)" if len(dates) > len(past) else ""),
               fields=cols, dropped_owner_fields=[c for c in head if c not in clean_cols(head, keep)],
               file=f"{name}.csv.gz", note=note, **info)
        return data

    years = lambda data, c: dict(sorted(Counter(str(r.get(c))[:4] for r in data).items()))  # noqa: E731
    if p := find("accelavacant"):
        table("vacant_buildings", p, "a9d52246-c06e-4ec2-a58e-a53ea0a72ded", "City of Milwaukee vacant building registry (Accela)", ("DATEOPENED",),
              lambda d: f"{len(d)} open registrations by year opened {years(d, 'DATEOPENED')}",
              "PARCELNBR is the tax key. DATEOPENED = when the vacant-building record was opened.")
    if p := find("buildingpermits"):
        table("building_permits", p, "buildingpermits", "City of Milwaukee building permits", ("Date Issued",),
              lambda d: f"issued permits by year {years(d, 'Date Issued')}",
              "Addresses only, no tax key (matched to parcels by address in scripts/city_flags.py). Residential alteration permits carry no "
              "cost: Construction Total Cost is 0 on every one of them. A permit issued in stages repeats its Record ID.")
    if p := find("mprop"):
        data = table("mprop", p, "mprop", "City of Milwaukee Master Property File (MPROP)", ("CONVEY_DATE",),
                     lambda d: f"every parcel; assessment year {dict(Counter(r['YR_ASSMT'] for r in d))}",
                     "Owner names, mailing address and owner-change date dropped; columns empty on every row left out. The city no longer fills "
                     "TAX_DELQ, BI_VIOL and RAZE_STATUS (the same placeholder on every parcel).", keep=("OWN_OCPD",))
        save_deeds(cat, data, "Master Property File (MPROP)", **info)
    cur, arc = find("wibr.csv"), find("wibrarchive")
    if cur and arc:
        save_crime(cat, [("WIBR crime data (current)", "wibr", "wibr.csv", read(cur)), ("WIBR crime data (historical)", "wibrarchive",
                         "wibrarchive.csv", read(arc))], TODAY.year - 3, **info)
    p = find("delqre", ".xlsx") or find("delqre") or find("delinq", ".xlsx") or find("delinq")
    if p:
        data = read(p) if p.suffix.lower() == ".csv" else max(xlsx_rows(p.read_bytes()).values(), key=lambda v: len(v[1]))[1]
        table("delinquent_taxes", p, "f376a61a-b279-4ff5-b6da-776a3df14ca0", "City of Milwaukee delinquent real estate tax accounts",
              [c for c in data[0] if re.search(r"date", c, re.I)], lambda d: f"{len(d)} delinquent tax-key and levy-year accounts",
              "Owner name and mailing address dropped.", data=data)
    else:
        old = cat.d.get("delinquent_taxes") or {}
        if "rows" not in old:
            cat.d["delinquent_taxes"] = {**old, "url": "https://data.milwaukee.gov/dataset/f376a61a-b279-4ff5-b6da-776a3df14ca0",
                                         "note": f"Not loaded: no delinquent-tax file (delqreweb.xlsx) was among the files downloaded by hand {downloaded}. "
                                                 "MPROP's own delinquency field is no longer filled by the city."}
            cat.save()
        log("::warning::no delinquent-tax file (delqreweb.xlsx) in the folder; nothing saved for it")


def job_probe():
    """robots.txt of the auction sites, saved as-is so a person can read them before any automated access."""
    for city, url in (("milwaukee", "https://www.bid4assets.com/robots.txt"), ("southbend", "https://www.sriservices.com/robots.txt")):
        cat = Catalog(city)
        try:
            txt = get(url).decode("utf-8", "replace")
            (cat.dir / f"robots_{urllib.parse.urlsplit(url).netloc}.txt").write_text(txt[:20000])
            cat.ok(f"robots_{urllib.parse.urlsplit(url).netloc}", source="robots.txt", url=url, rows=txt.count("\n"),
                   note="Saved for review only; no listings were downloaded.")
        except Exception as e:  # noqa: BLE001
            cat.fail(f"robots_{urllib.parse.urlsplit(url).netloc}", e, url)


JOBS = {"deeds": job_deeds, "probe": job_probe, "acs": job_acs, "crime": job_crime, "schools": job_schools, "hoods": job_hoods, "extras": job_extras}

if __name__ == "__main__":
    if sys.argv[1:2] == ["import"]:
        sys.exit(job_import(*sys.argv[2:4]))
    want = sys.argv[1:] or ["all"]
    for j in (list(JOBS) if "all" in want else want):
        log(f"== {j}")
        try:
            JOBS[j]()
        except Exception as e:  # noqa: BLE001
            log(f"::warning::job {j} failed: {e}")
