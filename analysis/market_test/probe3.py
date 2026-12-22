"""Market test: Milwaukee parcel centroids, and St. Joseph County rows in Indiana's sales disclosures (files are UTF-16 or UTF-8)."""
import csv, collections, gzip, io, json, re, subprocess, sys, zipfile
from pathlib import Path
csv.field_size_limit(10**9)
H = Path(__file__).parent; o = open(H / "probe3.txt", "w"); W = Path("/tmp/mt"); W.mkdir(exist_ok=True)
def p(*a): print(*a); print(*a, file=o, flush=True)
def dl(u, n):
    subprocess.run(["curl", "-sSL", "-f", "--retry", "2", "-m", "900", "-A", "Mozilla/5.0", "-o", str(W / n), u], check=True); return W / n
try:
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "pyshp", "pyproj"], check=True)
    import shapefile, pyproj
    z = dl("https://data.milwaukee.gov/dataset/3e238aee-5a21-4e2f-8ae7-803440c5d88a/resource/83503103-1049-4bc6-851f-2597d9cf580e/download/parcelpolygontax.zip", "par.zip")
    zipfile.ZipFile(z).extractall(W / "par"); shp = next((W / "par").rglob("*.shp"))
    t = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(shp.with_suffix(".prj").read_text()), 4326, always_xy=True); sf = shapefile.Reader(str(shp)); names = [q[0] for q in sf.fields[1:]]; p("shp fields", names[:40])
    k = next(i for i, n in enumerate(names) if "TAXKEY" in n.upper() or n.upper() == "TAX_KEY"); XY = {}
    for sr in sf.iterShapeRecords():
        if not sr.shape.points: continue
        b = sr.shape.bbox; lon, lat = t.transform((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); XY[str(sr.record[k])] = (round(lat, 6), round(lon, 6))
    p("centroids", len(XY), list(XY.items())[:2]); json.dump(XY, gzip.open(H / "mke_xy.json.gz", "wt"))
except Exception as e: p("centroids failed", repr(e))
KEEP = ["SDF_ID", "County_ID", "County_Name", "B1_Valuable_Consider", "C1_Sheriff_Sale", "C2_Short_Sale", "C3_Quitclaim", "C7_Conveyance_Date", "C9_Num_Parcels"]
def rows(z, n):
    with z.open(n) as fh:
        enc = "utf-16" if fh.read(2) in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    with z.open(n) as fh: yield from csv.DictReader(io.TextIOWrapper(fh, encoding=enc, errors="replace"), delimiter="\t")
out = []
for y in (2023, 2024, 2025, 2026):
    try:
        z = zipfile.ZipFile(dl(f"https://www.stats.indiana.edu/sdfdata/SDF_{y}.zip", f"sdf{y}.zip"))
        D, cnt, cols = {}, collections.Counter(), None
        for x in rows(z, "SALEDISC.txt"):
            cols = cols or list(x); cnt[x.get("County_Name")] += 1
            if re.search(r"jos", x.get("County_Name") or "", re.I) or str(x.get("County_ID")).strip().lstrip("0") == "71":
                D[x["SDF_ID"]] = {h: x[h] for h in x if h in KEEP or (h and re.search("price|valid|trend|condition", h, re.I))}
        p("==", y, "statewide", sum(cnt.values()), "counties", len(cnt), "St Joseph", len(D)); p("  cols", cols)
        months = collections.Counter(str(v.get("C7_Conveyance_Date"))[:10] for v in D.values()); p("  sample", next(iter(D.values()), None)); p("  latest dates", sorted(months)[-5:])
        for x in rows(z, "SALEPARCEL.txt"):
            d = D.get(x["SDF_ID"])
            if d: out.append({"_y": y, **d, **{h: x[h] for h in ("A1_Parcel_Number", "A5_Street1", "A5_City", "A5_ZipCode", "A4_Improvement", "P2_5_Total_AV", "P2_6_Prop_Class_Code", "P2_7_Neighborhood_Code")}})
        p("  parcels", len(out))
    except Exception as e: p("sdf", y, repr(e))
json.dump(out, gzip.open(H / "sjc_sdf.json.gz", "wt")); o.close()
