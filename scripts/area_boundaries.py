"""Boundary files for the area model and the CRM's Area map (run once; boundaries rarely change).
Downloads WPRDC's Pittsburgh neighborhoods and Allegheny County municipal boundaries, converts the municipalities
from PA South state plane feet to lon/lat, simplifies both (about 3 m), and writes:
  reference/pgh_neighborhoods.geojson   {hood}                          (used by scripts/area_lookup.py)
  reference/allegheny_munis.geojson     {name, label, type, school}     (used by scripts/area_insights.py)
Needs shapely + pyproj. Usage: python3 scripts/area_boundaries.py"""
import json, urllib.request
from pathlib import Path
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from pyproj import Transformer

ROOT = Path(__file__).resolve().parent.parent
NB_URL = "https://data.wprdc.org/dataset/e672f13d-71c4-4a66-8f38-710e75ed80a4/resource/4af8e160-57e9-4ebf-a501-76ca1b42fc99/download/neighborhoods.geojson"
MU_URL = "https://data.wprdc.org/dataset/2fa577d6-1a6b-46a8-8165-27fecac1dee5/resource/b0cb0249-d1ba-45b7-9918-dc86fa8af04c/download/data.geojson"
TOL = 0.00003  # degrees, ~3 m


def get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.load(r)


def rnd(geom):
    g = mapping(geom)

    def r(c):
        return [r(x) for x in c] if isinstance(c[0], (list, tuple)) else [round(c[0], 5), round(c[1], 5)]
    g["coordinates"] = r(g["coordinates"])
    return g


def main():
    nb = get(NB_URL)
    by = {}
    for f in nb["features"]:
        by.setdefault(f["properties"]["hood"], []).append(shape(f["geometry"]))
    feats = [{"type": "Feature", "properties": {"hood": h}, "geometry": rnd(unary_union(ps).simplify(TOL))} for h, ps in sorted(by.items())]
    json.dump({"type": "FeatureCollection", "features": feats}, open(ROOT / "reference/pgh_neighborhoods.geojson", "w"), separators=(",", ":"))
    mu = get(MU_URL)
    to_ll = Transformer.from_crs("EPSG:2272", "EPSG:4326", always_xy=True).transform
    feats = []
    for f in mu["features"]:
        p = f["properties"]
        g = shape(f["geometry"])
        if abs(g.bounds[0]) > 360:  # state plane feet
            g = transform(to_ll, g)
        feats.append({"type": "Feature", "properties": {"name": p["NAME"], "label": p.get("LABEL"), "type": p.get("TYPE"),
                                                       "school": p.get("SCHOOLD")}, "geometry": rnd(g.simplify(TOL))})
    json.dump({"type": "FeatureCollection", "features": feats}, open(ROOT / "reference/allegheny_munis.geojson", "w"), separators=(",", ":"))
    print(len(by), "neighborhoods,", len(feats), "municipalities")


if __name__ == "__main__":
    main()
