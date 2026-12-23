"""Map layers for the comps page: things near a house that can pull its value down (or up), per city.

Sources (all free and public, no key):
  OpenStreetMap (Geofabrik state extract; (c) OpenStreetMap contributors, ODbL): rail lines and yards, highways, busy roads,
    power lines, substations, industrial land, landfills, scrap yards, quarries, sewage plants, airports, prisons, gas
    stations, cemeteries; schools, hospitals, places of worship, parks, pools, golf / country clubs, supermarkets, transit
  FEMA National Flood Hazard Layer: 1% (100-year) flood zone and floodway, 0.2% (500-year) zone
  EPA Facility Registry Service: Superfund National Priorities List sites, Toxics Release Inventory facilities
  Allegheny only: landslide ground (the county's Pomeroy study + the city's map), old coal mines (PA DEP digitized mine maps + the city's)

Places of worship are one neutral layer: no religion or denomination is stored (fair housing). Shelters, group homes, public
housing and other people-related places are left out on purpose. Private back-yard pools are left out.

Output: state/map_layers/<market>/<cell>.json, one file per 0.05-degree cell, read by the page through src/lib/mapLayers.js:
  {"o": [lat0, lon0], "f": [[kind, geometry "p"|"l"|"a", name, sub, coords], ...]}
  coords are whole numbers in 1/100,000 degree from the cell's corner, x then y: a point is [x, y]; a line is one flat list per
  part; an area is a list of polygons, each a list of flat rings (outer ring first, then holes).
and state/map_layers/<market>/index.json (cells, counts, dates). A source that fails or comes back thin stops the city: the
last good files stay.

Run by .github/workflows/map-layers.yml. Usage: python3 scripts/map_layers.py <work dir> [market ...]
"""
import datetime as dt, json, math, re, shutil, subprocess, sys, time, urllib.parse, urllib.request
from collections import Counter
from pathlib import Path

from shapely import make_valid
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box, shape
from shapely.ops import linemerge, unary_union
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "state" / "map_layers"
STEP = 0.05
K = 100000
MARKETS = {  # bbox: west, south, east, north (with a margin, so a house at the edge still sees what is next to it)
    "pittsburgh": {"osm": "pennsylvania", "bbox": (-80.40, 40.17, -79.66, 40.70)},
    "milwaukee": {"osm": "wisconsin", "bbox": (-88.10, 42.89, -87.83, 43.22)},
    "southbend": {"osm": "indiana", "bbox": (-86.56, 41.41, -86.03, 41.78)},
}
# fewest features we accept per layer; below it something is wrong with the source
FLOOR = {"rail": 20, "highway": 20, "busy": 50, "school": 20, "hospital": 2, "worship": 50, "park": 20, "power": 5, "industrial": 10, "flood": 5, "tri": 3}
FLOOR_PGH = {"landslide": 5, "mine": 5}


def get(url, tries=4, timeout=180):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (create-if map layers)"}), timeout=timeout) as r:
                d = json.load(r)
            if isinstance(d, dict) and d.get("error"):
                raise OSError(str(d["error"])[:300])
            return d
        except (OSError, ValueError) as e:
            print(f"    retry {i + 1}: {str(e)[:200]}") if i else None
            time.sleep(8 * (i + 1))
    raise SystemExit(f"::error::source failed: {url[:180]}")


def arcgis(url, bbox, fields="*", where="1=1", page=500, cells=1, offset=None, oid="OBJECTID", tries=4):
    """Every feature of an ArcGIS layer inside bbox as (attributes, shapely geometry); split in cells x cells requests."""
    seen, out = set(), []
    w, s, e, n = bbox
    for i in range(cells):
        for j in range(cells):
            b = (w + (e - w) * i / cells, s + (n - s) * j / cells, w + (e - w) * (i + 1) / cells, s + (n - s) * (j + 1) / cells)
            start = 0
            while True:
                q = {"where": where, "geometry": ",".join(f"{x:.5f}" for x in b), "geometryType": "esriGeometryEnvelope", "inSR": 4326, "outSR": 4326,
                     "spatialRel": "esriSpatialRelIntersects", "outFields": fields, "returnGeometry": "true", "geometryPrecision": 6,
                     "resultOffset": start, "resultRecordCount": page, "orderByFields": oid, "f": "json"}
                if offset:
                    q["maxAllowableOffset"] = offset
                d = get(f"{url}/query?{urllib.parse.urlencode(q)}", tries)
                fs = d.get("features") or []
                for f in fs:
                    a, g = f["attributes"], f.get("geometry")
                    if a.get(oid) in seen or not g:
                        continue
                    seen.add(a.get(oid))
                    if "x" in g:
                        geo = Point(g["x"], g["y"])
                    elif "rings" in g:
                        geo = rings(g["rings"])
                    else:
                        continue
                    if geo and not geo.is_empty:
                        out.append((a, geo))
                start += len(fs)
                if not fs or not (d.get("exceededTransferLimit") or len(fs) == page):
                    break
    return out


def rings(rs):
    """Esri rings (outer clockwise, holes counter-clockwise) -> a valid polygon."""
    outer, holes = [], []
    for r in rs:
        if len(r) < 4:
            continue
        a = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(r, r[1:]))
        (outer if a < 0 else holes).append(make_valid(Polygon(r)))
    if not outer:
        return None
    g = unary_union(outer)
    return g.difference(unary_union(holes)) if holes else g


def areas(g):
    if g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    return [p for x in getattr(g, "geoms", []) for p in areas(x)]


def lines(g):
    if g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    return [p for x in getattr(g, "geoms", []) for p in lines(x)]


# ------------------------------------------------------------------ OpenStreetMap
TAGS = ["w/railway=rail", "wr/landuse=railway,industrial,landfill,quarry,cemetery", "wr/amenity=grave_yard,prison,school,hospital,place_of_worship,fuel",
        "n/amenity=prison,school,hospital,place_of_worship,fuel", "w/highway=motorway,trunk,primary,secondary", "w/power=line", "wr/power=substation,plant",
        "nwr/man_made=wastewater_plant", "wr/aeroway=aerodrome", "nwr/leisure=park,nature_reserve,golf_course,swimming_pool,water_park,sports_centre,playground",
        "nwr/club", "nwr/shop=supermarket", "n/railway=station,tram_stop,halt", "nwr/industrial=scrap_yard"]


def osm(state, bbox, work):
    pbf = work / f"{state}.osm.pbf"
    if not pbf.exists():
        subprocess.run(["curl", "-sSfL", "--retry", "8", "--retry-all-errors", "--retry-delay", "20", "-o", str(pbf), f"https://download.geofabrik.de/north-america/us/{state}-latest.osm.pbf"], check=True)
    a, b, c = work / "a.pbf", work / "b.pbf", work / "c.geojsonseq"
    run = lambda *x: subprocess.run(["osmium", *map(str, x)], check=True)
    run("extract", "--overwrite", "-s", "smart", "-b", ",".join(map(str, bbox)), pbf, "-o", a)
    run("tags-filter", "--overwrite", a, *TAGS, "-o", b)
    run("export", "--overwrite", b, "-f", "geojsonseq", "-x", "print_record_separator=false", "-o", c)
    when = subprocess.run(["osmium", "fileinfo", "-g", "header.option.timestamp", str(pbf)], capture_output=True, text=True).stdout.strip()[:10]
    out = []
    for ln in open(c):
        f = json.loads(ln)
        t = f["properties"]
        try:
            g = shape(f["geometry"])
        except Exception:
            continue
        out += [(k, n, sub, g) for k, n, sub in classify(t, g) if not wrong(k, n)]
    return out, when


def wrong(kind, name):
    """Mislabelled entries: drinking-water and mine-water plants tagged as sewage plants, re-entry houses tagged as prisons,
    nursing homes and stray names tagged as hospitals."""
    if kind == "sewage":
        return bool(re.search(r"\bmine\b|(?<!waste)\bwater treatment", name, re.I))
    if kind == "prison":
        return bool(re.search(r"re-?entry", name, re.I))
    if kind == "hospital":
        return not re.search(r"hospital|medic|health|upmc|center|sewickley|mon valley|rosie place|ascension|aurora", name, re.I)
    return False


def classify(t, g):
    """[(kind, name, sub)] for one OpenStreetMap object. Kinds are explained in src/lib/mapLayers.js."""
    name = (t.get("name") or "").strip()[:60]
    line, area, pt = g.geom_type.endswith("LineString"), g.geom_type.endswith("Polygon"), g.geom_type == "Point"
    if any(t.get(x) in ("yes", "true") for x in ("disused", "abandoned", "demolished", "razed")):
        return []
    private = t.get("access") in ("private", "no", "customers", "residents")
    under = t.get("tunnel") not in (None, "no") or t.get("covered") == "yes"
    if line:
        if t.get("railway") == "rail" and not under and t.get("service") not in ("spur", "siding", "crossover") and t.get("usage") not in ("tourism",):
            return [("railyard" if t.get("service") == "yard" else "rail", name, "")]
        h = t.get("highway")
        if h in ("motorway", "trunk") and not under:
            return [("highway", " / ".join(x for x in (t.get("ref"), name) if x)[:60], "")]
        if h in ("primary", "secondary") and not under:
            return [("busy", name or t.get("ref") or "", "")]
        if t.get("power") == "line" and t.get("location") not in ("underground", "underwater"):
            return [("power", "", (t.get("voltage") or "").split(";")[0])]
        return []
    out = []
    am, le, lu = t.get("amenity"), t.get("leisure"), t.get("landuse")
    if area:
        if lu == "railway":
            out.append(("railyard", name, ""))
        if t.get("industrial") == "scrap_yard":
            out.append(("scrap", name, ""))
        elif lu == "industrial":
            out.append(("industrial", name, ""))
        if lu in ("landfill", "quarry"):
            out.append((lu, name, ""))
        if lu == "cemetery" or am == "grave_yard":
            out.append(("cemetery", name, ""))
        if t.get("power") == "substation" and t.get("substation") != "minor_distribution":
            out.append(("substation", name, ""))
        if t.get("power") == "plant" and t.get("plant:source") not in ("solar", "wind", "battery"):
            out.append(("industrial", name or "Power plant", ""))
        if t.get("aeroway") == "aerodrome" and (t.get("iata") or t.get("icao")) and t.get("aerodrome:type") != "private":
            out.append(("airport", name, ""))
        if le in ("park", "nature_reserve") and not private and name:
            out.append(("park", name, ""))
        if le == "golf_course":
            out.append(("golf", name or "Golf course", ""))
    if pt or area:
        if t.get("man_made") == "wastewater_plant" and g.area > 5e-7:  # about an acre and up: not the tiny package plants
            out.append(("sewage", name, ""))
        if am == "prison":
            out.append(("prison", name, ""))
        if am == "fuel" and not private:
            out.append(("gas", name or t.get("brand") or "", ""))
        if am == "school" and name:
            out.append(("school", name, ""))
        if am == "hospital" and name:
            out.append(("hospital", name, ""))
        if am == "place_of_worship":
            out.append(("worship", name or "Place of worship", ""))  # religion / denomination tags are not kept
        if le == "water_park" or (not private and (name or t.get("access") in ("yes", "public", "permissive")) and le == "swimming_pool") or (
            le == "sports_centre" and "swimming" in (t.get("sport") or "")):
            out.append(("pool", name or "Public pool", ""))
        if (t.get("club") or le == "sports_centre") and re.search(r"country club|swim|racquet|tennis club", name, re.I) and le != "golf_course":
            out.append(("pool" if re.search("swim", name, re.I) else "golf", name, ""))
        if le == "playground" and not private:
            out.append(("playground", name or "Playground", ""))
        if t.get("shop") == "supermarket":
            out.append(("grocery", name or t.get("brand") or "Supermarket", ""))
    if pt and t.get("railway") in ("station", "tram_stop", "halt") and t.get("station") != "miniature" and t.get("usage") != "tourism" and name:
        out.append(("transit", name, ""))
    return out


# ------------------------------------------------------------------ hazards from government sources
NFHL = "https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28"
FRS = "https://geodata.epa.gov/arcgis/rest/services/OEI/FRS_INTERESTS/MapServer"
DEP = "https://gis.dep.pa.gov/depgisprd/rest/services/DigitizedMinedArea/MapServer/0"
POMEROY = "https://services1.arcgis.com/vdNDkVykv9vEWFX4/arcgis/rest/services/Landslide_Pomeroy/FeatureServer/0"


def flood(bbox):
    fs = arcgis(NFHL, bbox, "OBJECTID,FLD_ZONE,ZONE_SUBTY,SFHA_TF", "SFHA_TF='T' OR ZONE_SUBTY LIKE '0.2 PCT%'", page=100, cells=9, offset=0.00002, tries=9)  # FEMA's server often drops connections
    g = {"way": [], "100": [], "500": []}
    for a, geo in fs:
        sub = a.get("ZONE_SUBTY") or ""
        g["way" if "FLOODWAY" in sub.upper() and a.get("SFHA_TF") == "T" else "100" if a.get("SFHA_TF") == "T" else "500"].append(geo)
    print(f"  flood: {len(fs)} polygons", {k: len(v) for k, v in g.items()})
    return [("flood", "", k, unary_union(v)) for k, v in g.items() if v]


def epa(bbox):
    out = []
    for lid, kind in ((22, "superfund"), (23, "tri")):
        meta = get(f"{FRS}/{lid}?f=json")
        names = [f["name"] for f in meta["fields"]]
        oid = next(f["name"] for f in meta["fields"] if f["type"] == "esriFieldTypeOID")
        fs = arcgis(f"{FRS}/{lid}", bbox, "*", oid=oid)
        if fs:
            print(f"  epa {kind}: {len(fs)}", {k: v for k, v in fs[0][0].items() if v}, names[:3])
        act = Counter(str(a.get("ACTIVE_STATUS")) for a, _ in fs)
        print("   status", dict(act))
        for a, g in fs:
            st = str(a.get("ACTIVE_STATUS") or "")
            if (kind == "tri" and st not in ("ACTIVE", "OPEN")) or (kind == "superfund" and "DELETED" in st):  # closed, or cleaned up
                continue
            out.append((kind, str(a.get("PRIMARY_NAME") or "").title()[:60], "", g))
    return out


def wprdc(pkg):
    """Every polygon of a city dataset on the county's open data portal."""
    res = [r["url"] for r in get(f"https://data.wprdc.org/api/3/action/package_show?id={pkg}")["result"]["resources"] if r["format"] == "GeoJSON"]
    return unary_union([make_valid(shape(f["geometry"])) for f in get(res[0])["features"] if f.get("geometry")])


def pittsburgh_ground(bbox):
    out = []
    sq = lambda g: round(g.area * 69 * 52.6, 1)
    # county-wide study (Pomeroy, USGS) kept by the county: old and recent slides, creeping slopes, "red bed" slopes, fill
    M = arcgis(POMEROY, bbox, "OBJECTID,Pomeroy", cells=3, page=1000)
    by = {}
    for a, g in M:
        by.setdefault(str(a.get("Pomeroy") or "").strip(), []).append(g)
    by = {k: unary_union(v) for k, v in by.items()}
    print("  landslide study, sq mi:", {k: sq(g) for k, g in by.items()})
    slid = unary_union([g for k, g in by.items() if "Landslide" in k])
    fill = unary_union([g for k, g in by.items() if "Fill" in k])
    prone = unary_union([g for k, g in by.items() if re.search("Red Bed|Creep|Rockfall", k)] + [wprdc("landslide-prone-areas")])
    if slid.is_empty or prone.is_empty:
        raise SystemExit("::error::the landslide study's categories changed")
    prone = prone.difference(slid)
    fill = fill.difference(unary_union([slid, prone]))
    print("  landslide used, sq mi: slid", sq(slid), "prone", sq(prone), "fill", sq(fill))
    out += [("landslide", "", "slid", slid), ("landslide", "", "", prone), ("landslide", "", "fill", fill)]
    D = arcgis(DEP, bbox, "OBJECTID,COAL_SEAM,OPERATION", cells=3, page=200, offset=0.00002)
    du = unary_union([g for _, g in D])
    print("  DEP mined areas:", len(D), "area sq mi", round(du.area * 69 * 52.6, 1), Counter(a.get("COAL_SEAM") for a, _ in D).most_common(6))
    cu = wprdc("undermined-areas")
    print("  city undermined, sq mi", sq(cu), "covered by DEP:", round(cu.intersection(du).area / cu.area, 2))
    out.append(("mine", "", "", unary_union([du, cu])))
    return out


# ------------------------------------------------------------------ cells
LINE = {"rail", "highway", "busy", "power"}
POINT = {"school", "hospital", "worship", "gas", "grocery", "transit", "pool", "playground", "tri", "superfund", "prison"}
TOL = {"flood": 0.00003, "landslide": 0.00004, "mine": 0.00005, "park": 0.00004, "industrial": 0.00004, "golf": 0.00005}


def dedupe_points(fs):
    """One dot per place: OpenStreetMap often has a building, its grounds and a node for the same school or church."""
    keep = []
    for k in sorted({f[0] for f in fs}):
        mine = sorted((f for f in fs if f[0] == k), key=lambda f: -f[3].area)
        done = []
        for f in mine:
            c = f[3].representative_point() if f[3].area else f[3].centroid
            n = re.sub(r"[^a-z0-9]", "", f[1].lower())
            if any((n == n2 and c.distance(c2) < 0.003) or (k in ("hospital", "school", "pool") and a2.area and a2.contains(c)) for n2, c2, a2 in done):
                continue
            done.append((n, c, f[3]))
            keep.append((k, f[1], f[2], c))
    return keep


def cells(feats, bbox, folder, meta):
    pts = dedupe_points([f for f in feats if f[0] in POINT])
    lin, ar = [], []
    groups = {}
    for k, n, sub, g in feats:
        if k in LINE or (k == "railyard" and lines(g)):
            groups.setdefault((k, n, sub), []).extend(lines(g))
        elif k not in POINT:
            tol = TOL.get(k, 0.00003)
            ar += [(k, n, sub, make_valid(p.simplify(tol))) for p in areas(g) if p.area > 2e-8]
    for (k, n, sub), ls in groups.items():
        m = linemerge(ls) if len(ls) > 1 else ls[0]
        lin += [(k, n, sub, x.simplify(0.00002)) for x in lines(m)]
    allf = pts + lin + ar
    counts = Counter(f[0] for f in allf)
    tree = STRtree([f[3] for f in allf])
    w, s, e, n_ = bbox
    tmp = folder.with_name(folder.name + ".new")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    names, size = [], 0
    for i in range(math.floor(w / STEP + 1e-9), math.ceil(e / STEP - 1e-9)):
        for j in range(math.floor(s / STEP + 1e-9), math.ceil(n_ / STEP - 1e-9)):
            x0, y0 = i * STEP, j * STEP
            b = box(x0, y0, x0 + STEP, y0 + STEP)
            enc = lambda cs: [v for x, y in cs for v in (round((x - x0) * K), round((y - y0) * K))]
            fs = []
            for ix in sorted(tree.query(b)):
                k, n, sub, g = allf[ix]
                if g.geom_type == "Point":
                    if x0 <= g.x < x0 + STEP and y0 <= g.y < y0 + STEP:
                        fs.append([k, "p", n, sub, enc([(g.x, g.y)])])
                    continue
                c = g.intersection(b)
                if g.geom_type == "LineString":
                    parts = [enc(l.coords) for l in lines(c)]
                    if parts:
                        fs.append([k, "l", n, sub, parts])
                else:
                    parts = [[enc(r.coords) for r in (p.exterior, *p.interiors)] for p in areas(c) if p.area > 1e-9]
                    if parts:
                        fs.append([k, "a", n, sub, parts])
            if fs:
                nm = f"{i}_{j}"
                t = json.dumps({"o": [round(y0, 5), round(x0, 5)], "f": fs}, separators=(",", ":"), ensure_ascii=False)
                (tmp / f"{nm}.json").write_text(t)
                names.append(nm)
                size += len(t)
    meta.update(cells=sorted(names), counts=dict(sorted(counts.items())), bytes=size, step=STEP)
    (tmp / "index.json").write_text(json.dumps(meta, indent=1))
    shutil.rmtree(folder, ignore_errors=True)
    tmp.rename(folder)
    big = sorted(((p.stat().st_size, p.name) for p in folder.glob("*_*.json")), reverse=True)[:3]
    print(f"  {len(names)} cells, {size / 1e6:.1f} MB, biggest {big}")
    print("  counts", meta["counts"])


def main():
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    for m in sys.argv[2:] or list(MARKETS):
        cfg = MARKETS[m]
        print(f"== {m}", flush=True)
        feats, when = osm(cfg["osm"], cfg["bbox"], work)
        print("  osm", when, len(feats), flush=True)
        if m == "pittsburgh":
            feats += pittsburgh_ground(cfg["bbox"])
        feats += epa(cfg["bbox"]) + flood(cfg["bbox"])
        n = Counter()
        for k, _, _, g in feats:
            n[k] += len(areas(g)) or 1
        low = {k: n[k] for k, v in {**FLOOR, **(FLOOR_PGH if m == "pittsburgh" else {})}.items() if n[k] < v}
        if low:
            raise SystemExit(f"::error::{m}: too few features, keeping the last files: {low}")
        cells(feats, cfg["bbox"], OUT / m, {"market": m, "built": dt.date.today().isoformat(), "osm_date": when, "bbox": cfg["bbox"]})


if __name__ == "__main__":
    main()
