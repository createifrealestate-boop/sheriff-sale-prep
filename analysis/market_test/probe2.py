"""Market test: columns, sample rows and freshness; saves a compact house-only extract (no owner names)."""
import csv, collections, gzip, io, json, re, subprocess, zipfile
from pathlib import Path
H = Path(__file__).parent; o = open(H / "probe2.txt", "w"); W = Path("/tmp/mt"); W.mkdir(exist_ok=True)
def p(*a): print(*a); print(*a, file=o, flush=True)
def dl(u, n):
    subprocess.run(["curl", "-sSL", "-f", "-m", "600", "-A", "Mozilla/5.0", "-o", str(W / n), u], check=True); return W / n
D = "https://data.milwaukee.gov/dataset/7a8b81f6-d750-4f62-aee8-30ffce1c64ce/resource/"
S = {2026: "f4b2cf5c-8a7d-4299-bc3b-b2d976c80fc5/download/armslengthsales_2026_valid_20261202.csv", 2025: "1f2dbf65-3ff9-49a2-a9ef-eb0b6c503017/download/armslengthsales_2025_valid_20261204.csv",
     2024: "01651dab-2be7-40c6-a9d6-31254fe02e29/download/armslengthsales_2024_valid_20250917.csv", 2023: "26d0ca6e-0a70-41fc-8e60-8c1a32343877/download/armslengthsales_2023_valid.csv"}
rows = []
for y, u in S.items():
    f = dl(D + u, f"s{y}.csv"); r = list(csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")))
    p("==", y, len(r), list(r[0])); p(r[0]); p(r[-1])
    for k in r[0]:
        if re.search("type|date|style", k, re.I): p("  ", k, collections.Counter((x[k] or "")[:12] for x in r).most_common(12))
    for x in r: rows.append({**x, "_y": y})
json.dump(rows, gzip.open(H / "mke_sales.json.gz", "wt"))
f = dl("https://data.milwaukee.gov/dataset/562ab824-48a5-42cd-b714-87e205e489ba/resource/0a2c7f31-cd15-4151-8222-09dd57d5f16d/download/mprop.csv", "mprop.csv")
rd = csv.DictReader(open(f, encoding="utf-8-sig", errors="replace")); p("== mprop", rd.fieldnames)
keep = [c for c in rd.fieldnames if not re.search("OWNER_NAME|OWNER_MAIL|OWNER_CITY|OWNER_ZIP", c, re.I)]
M = []
for x in rd:
    try: u = int(float(x.get("NR_UNITS") or 0))
    except ValueError: u = 0
    if 1 <= u <= 4 and (x.get("BLDG_AREA") or "0") not in ("0", ""): M.append({k: x[k] for k in keep if x[k] not in ("", None)})
p("houses 1-4 units", len(M)); p(M[0]); p(M[len(M) // 2])
with gzip.open(H / "mke_mprop.json.gz", "wt") as g: json.dump(M, g)
# parcel centroids
try:
    subprocess.run(["pip", "install", "-q", "pyshp", "pyproj"], check=True)
    import shapefile, pyproj
    z = dl("https://data.milwaukee.gov/dataset/3e238aee-5a21-4e2f-8ae7-803440c5d88a/resource/83503103-1049-4bc6-851f-2597d9cf580e/download/parcelpolygontax.zip", "par.zip")
    zipfile.ZipFile(z).extractall(W / "par"); shp = next((W / "par").rglob("*.shp")); prj = shp.with_suffix(".prj").read_text()
    t = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(prj), 4326, always_xy=True); sf = shapefile.Reader(str(shp)); names = [q[0] for q in sf.fields[1:]]; p("shp fields", names[:40])
    k = next(i for i, n in enumerate(names) if n.upper() in ("TAXKEY", "TAX_KEY", "TAXKEY_NUM")); XY = {}
    for sr in sf.iterShapeRecords():
        b = sr.shape.bbox; lon, lat = t.transform((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); XY[str(sr.record[k])] = (round(lat, 6), round(lon, 6))
    p("centroids", len(XY), list(XY.items())[:2]); json.dump(XY, gzip.open(H / "mke_xy.json.gz", "wt"))
except Exception as e: p("centroids failed", repr(e))
# Indiana sales disclosures
out = []
for y in (2024, 2025, 2026):
    try:
        z = zipfile.ZipFile(dl(f"https://www.stats.indiana.edu/sdfdata/SDF_{y}.zip", f"sdf{y}.zip"))
        for n in z.namelist():
            p("==", y, n, z.getinfo(n).file_size)
            if n.lower().endswith((".xlsx", ".xls")): continue
            with z.open(n) as fh:
                rd = csv.DictReader(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), delimiter="\t"); c = 0; dates = collections.Counter(); first = None
                ck = next((h for h in rd.fieldnames if re.search("county.*(id|no|code|name)|^county", h, re.I)), None); p("  cols", len(rd.fieldnames), rd.fieldnames[:140], "county col", ck)
                for x in rd:
                    if (ck and re.fullmatch(r"0*71|st\.? joseph|saint joseph", str(x[ck]).strip(), re.I)):
                        c += 1; first = first or x
                        for h in x:
                            if h and re.search("conveyance.*date|^sale.*date", h, re.I): dates[h + ":" + str(x[h])[:7]] += 1
                        out.append({"_y": y, "_f": n, **{h: v for h, v in x.items() if h and v and not re.search("buyer|seller|grant|prepar|contact|phone|mail|name", h, re.I)}})
                p("  St Joseph rows", c, sorted(dates.items())[-14:])
                if first: p("  ", {h: v for h, v in first.items() if v and not re.search("buyer|seller|grant|prepar|contact|phone|mail|name", h or "", re.I)})
    except Exception as e: p("sdf", y, repr(e))
json.dump(out, gzip.open(H / "sjc_sdf.json.gz", "wt")); o.close()
