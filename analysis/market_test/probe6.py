"""South Bend: which public GIS layers carry house size?"""
import json, re, subprocess
from pathlib import Path
o = open(Path(__file__).parent / "probe6.txt", "w")
def p(*a): print(*a); print(*a, file=o, flush=True)
def j(u):
    r = subprocess.run(["curl", "-sSL", "-m", "60", "-A", "Mozilla/5.0", u], capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except ValueError: p("  bad answer", u, r.stdout[:120], r.stderr[:120]); return {}
def layer(u):
    d = j(u + "?f=json"); F = [f["name"] for f in d.get("fields") or []]
    p("LAYER", u, d.get("name"), len(F), F[:120])
    hit = [f for f in F if re.search("sq|area|bed|bath|room|living|finish|year", f, re.I)]
    if hit:
        q = j(u + "/query?where=1%3D1&outFields=" + ",".join(hit[:12]) + "&resultRecordCount=3&returnGeometry=false&f=json")
        p("   sample", [x["attributes"] for x in q.get("features", [])])
def root(b, depth=0):
    d = j(b + "?f=json"); p("ROOT", b, d.get("folders"), [s["name"] for s in d.get("services", [])][:60]); return d
S = "https://gis.southbendin.gov/arcgis/rest/services"
for i in (0, 1): layer(f"{S}/LandRecords/Parcels/MapServer/{i}")
d = root(S)
for f in d.get("folders", []): root(f"{S}/{f}")
for u in ("https://gisdata.in.gov/server/rest/services/Hosted/Parcel_Boundaries_of_Indiana_2025/FeatureServer/0", "https://gisdata.in.gov/server/rest/services/Hosted/Parcel_Boundaries_of_Indiana_2024/FeatureServer/0"): layer(u)
d = j("https://gisdata.in.gov/server/rest/services/Hosted?f=json"); p("IN hosted", [s["name"] for s in d.get("services", []) if re.search("parcel|dlgf|propert|dwell|improve|real", s["name"], re.I)])
for q in ("dlgf real property indiana", "indiana dwelling DLGF", "St. Joseph County Indiana property"):
    d = j("https://www.arcgis.com/sharing/rest/search?f=json&num=12&q=" + q.replace(" ", "+"))
    for r in d.get("results", []): p("AGOL", r["title"], "|", r["type"], r.get("url"), r.get("owner"))
o.close()
