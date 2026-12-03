"""Which market area a parcel or listing is in: Pittsburgh neighborhood (by its point, WPRDC neighborhood map) or
municipality (by the county's municipality name). Pure Python, no shapely. Used by scripts/area_insights.py (the
monthly area model) and scripts/onmarket_update.py (each On Market listing's `area_name`).
Area keys: "Pittsburgh: <hood>" or the municipality name, e.g. "Mount Oliver", "Baldwin Twp"."""
import json, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_NB = None


def _load():
    global _NB
    if _NB is None:
        _NB = []
        g = json.load(open(ROOT / "reference/pgh_neighborhoods.geojson"))
        for f in g["features"]:
            geom = f["geometry"]
            polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            xs = [p[0] for poly in polys for p in poly[0]]
            ys = [p[1] for poly in polys for p in poly[0]]
            _NB.append((f["properties"]["hood"], (min(xs), min(ys), max(xs), max(ys)), polys))
    return _NB


def _in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def hood_at(lat, lng):
    """Pittsburgh neighborhood containing the point, or None."""
    if lat is None or lng is None:
        return None
    for hood, (x0, y0, x1, y1), polys in _load():
        if x0 <= lng <= x1 and y0 <= lat <= y1:
            for poly in polys:
                if _in_ring(lng, lat, poly[0]) and not any(_in_ring(lng, lat, h) for h in poly[1:]):
                    return hood
    return None


def muni_name(m):
    """County municipality text ('5th Ward - PITTSBURGH', 'MCCANDLESS', "O'HARA") -> display name."""
    x = re.search(r"ward\s*-\s*(.+)$", m or "", re.I)
    base = (x.group(1) if x else m or "").strip().replace("''", "'")
    return base.title().replace("Mckeesport", "McKeesport").replace("Mckees", "McKees").replace("O'Hara", "O'Hara")


def is_pittsburgh(muni):
    return "PITTSBURGH" in (muni or "").upper()


def area_of(muni, lat=None, lng=None):
    """(area key, kind). kind = 'Pittsburgh neighborhood' or 'Municipality'."""
    if is_pittsburgh(muni):
        h = hood_at(lat, lng)
        return ("Pittsburgh: " + h if h else "Pittsburgh: (unplaced)"), "Pittsburgh neighborhood"
    return muni_name(muni), "Municipality"
