"""Market test: parcel centroids (retry), and the Gateway download form for St. Joseph County real property."""
import gzip, html, json, re, site, subprocess, sys, zipfile
from pathlib import Path
H = Path(__file__).parent; o = open(H / "probe4.txt", "w"); W = Path("/tmp/mt"); W.mkdir(exist_ok=True)
def p(*a): print(*a); print(*a, file=o, flush=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--break-system-packages", "--target", "/tmp/mt/lib", "pyshp", "pyproj"], check=True)
sys.path.insert(0, "/tmp/mt/lib")
try:
    import shapefile, pyproj
    u = "https://data.milwaukee.gov/dataset/3e238aee-5a21-4e2f-8ae7-803440c5d88a/resource/83503103-1049-4bc6-851f-2597d9cf580e/download/parcelpolygontax.zip"
    subprocess.run(["curl", "-sSL", "-f", "-m", "600", "-o", str(W / "par.zip"), u], check=True)
    zipfile.ZipFile(W / "par.zip").extractall(W / "par"); shp = next((W / "par").rglob("*.shp"))
    t = pyproj.Transformer.from_crs(pyproj.CRS.from_wkt(shp.with_suffix(".prj").read_text()), 4326, always_xy=True); sf = shapefile.Reader(str(shp)); names = [q[0] for q in sf.fields[1:]]; p("shp fields", names[:40])
    k = next(i for i, n in enumerate(names) if "TAXKEY" in n.upper() or n.upper() == "TAX_KEY"); XY = {}
    for sr in sf.iterShapeRecords():
        if not sr.shape.points: continue
        b = sr.shape.bbox; lon, lat = t.transform((b[0] + b[2]) / 2, (b[1] + b[3]) / 2); XY[str(sr.record[k])] = (round(lat, 6), round(lon, 6))
    p("centroids", len(XY), list(XY.items())[:2]); json.dump(XY, gzip.open(H / "mke_xy.json.gz", "wt"))
except Exception as e: p("centroids failed", repr(e))
r = subprocess.run(["curl", "-sSL", "-m", "90", "-A", "Mozilla/5.0", "https://gateway.ifionline.org/public/download.aspx"], capture_output=True, text=True).stdout
for s in re.findall(r"<(?:input|select|form|a)\b[^>]*>", r): 
    if "VIEWSTATE" not in s: p(s[:260])
for s in re.findall(r"<select.*?</select>", r, re.S): p([html.unescape(x) for x in re.findall(r'value="([^"]*)"[^>]*>([^<]*)', s)][:110] if False else re.findall(r'value="([^"]*)"[^>]*>([^<]*)', s)[:110])
o.close()
