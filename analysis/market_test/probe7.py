"""South Bend: how well does the city GIS 'Total_Fini' (finished sqft) cover houses?"""
import json, subprocess, urllib.parse as U
from pathlib import Path
o = open(Path(__file__).parent / "probe7.txt", "w")
def p(*a): print(*a); print(*a, file=o, flush=True)
def j(u):
    r = subprocess.run(["curl", "-sSL", "-m", "90", "-A", "Mozilla/5.0", u], capture_output=True, text=True)
    try: return json.loads(r.stdout)
    except ValueError: return {"bad": r.stdout[:200] + r.stderr[:200]}
S = "https://gis.southbendin.gov/arcgis/rest/services/LandRecords/"
for u in (S + "Parcels/MapServer/0", S + "Parcels/MapServer/1", S + "Parcels_County/MapServer/0"):
    d = j(u + "?f=json"); p("==", u, d.get("name"), [(f["name"], f["type"][13:], f.get("alias")) for f in d.get("fields", []) if f["name"] in ("Total_Fini", "CLASSCODE", "SALESPRICE", "PARCELSTAT")], "max", d.get("maxRecordCount"), "copyright", d.get("copyrightText"))
    q = lambda w, x="": j(f"{u}/query?where={U.quote(w)}&f=json{x}")
    p("  all", q("1=1", "&returnCountOnly=true")); ty = next((f["type"] for f in d.get("fields", []) if f["name"] == "Total_Fini"), "")
    big = "Total_Fini > 300" if "String" not in ty else "Total_Fini IS NOT NULL AND Total_Fini NOT IN ('','0',' ')"
    for w in (big, "CLASSCODE LIKE '51%'", f"CLASSCODE LIKE '51%' AND {big}"): p("  ", w, q(w, "&returnCountOnly=true"))
    p("  sample", [x["attributes"] for x in q(big, "&resultRecordCount=6&returnGeometry=false&outFields=PARCELID,PARCELSTAT,PROP_ADDR,PROP_ZIP,CLASSCODE,Total_Fini,SALESDATE,SALESPRICE,last_edited_date").get("features", [])])
o.close()
