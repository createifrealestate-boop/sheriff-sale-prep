"""Year built, beds, baths and neighborhood for South Bend's On-Market listings. St. Joseph County's records have none of them.

File: state/onmarket_southbend/house_details.json, {zpid: {field: {value, source, date}}}. onmarket_update.py refreshes it
every run and uses a value only where the county record (and, for beds and baths, the Zillow listing) has none.

Order per field:
  year_built, beds, baths  1. the listing's own page in the broker sweep (state/broker_sweep_southbend/listings.jsonl, detail.facts)
                           2. what is already in the file from Zillow. Years come from the daily Claude session: the connector's
                              property details refuse houses that are for sale, so the year is read by searching with yearBuilt
                              min = max (SOUTHBEND_RUN.md; "years" in raw/*.json). house_todo.json lists the houses to look up:
                              active, no year yet, first seen in the last TODO_DAYS days.
                           3. beds and baths: the Zillow listing itself (state/onmarket_southbend/listings.json)
  neighborhood             the neighborhood association around the house (state/citydata/southbend/neighborhoods.geojson); outside
                           them the township or city. The county parcel's location is used first: some Zillow points are miles off.
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from broker_cb import match, _meters  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MARKET = "southbend"
FILE = ROOT / "state" / "onmarket_southbend" / "house_details.json"
SWEEP = ROOT / "state" / "broker_sweep_southbend" / "listings.jsonl"
HOODS = ROOT / "state" / "citydata" / "southbend" / "neighborhoods.geojson"
RAW = FILE.parent / "raw"
TODO = FILE.parent / "house_todo.json"
TODO_DAYS = 7
S_YEAR = "Zillow (connector search by year built)"
S_SWEEP, S_LISTING = "Coldwell Banker listing page", "Zillow listing"


def load():
    return json.load(open(FILE)) if FILE.exists() else {}


def _in_ring(lat, lng, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i][:2], ring[j][:2]
        if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
        j = i
    return inside


def neighborhood_at(lat, lng, features):
    """Name of the association area around the point; the smallest one where they overlap."""
    if lat is None or lng is None:
        return None
    hit = []
    for f in features:
        g = f.get("geometry") or {}
        polys = [g["coordinates"]] if g.get("type") == "Polygon" else g.get("coordinates") or []
        if any(_in_ring(lat, lng, p[0]) and not any(_in_ring(lat, lng, h) for h in p[1:]) for p in polys):
            hit.append((f["properties"].get("Shape__Area") or 9e18, f["properties"]["Name"]))
    return min(hit)[1] if hit else None


def sweep_facts(r, items):
    """House details off the same house's page in the sweep: (facts, date read)."""
    m = match(r, items)
    if not m or ((m.get("zip") or "")[:5] != str(r.get("zip") or "")[:5]
                 and _meters(r.get("lat"), r.get("lng"), m.get("lat"), m.get("lng")) > 150):
        return {}, None
    f = (m.get("detail") or {}).get("facts") or {}
    out = {"year_built": f.get("yr"), "beds": f.get("beds"),
           "baths": f["fb"] + 0.5 * (f.get("hb") or 0) if f.get("fb") is not None else None}
    return {k: v for k, v in out.items() if v}, m.get("detail_checked")


def zillow_years():
    """Years read by the daily session's Zillow searches, newest last: {zpid: {year, date}}."""
    out = {}
    for f in sorted(RAW.glob("*.json")):
        out.update(json.load(open(f)).get("years") or {})
    return out


def refresh(L, C, today):
    """Update the file for every active listing and return it. L: listings by zpid. C: county records, or None."""
    D = load()
    items = [json.loads(x) for x in open(SWEEP)] if SWEEP.exists() else []
    hoods = json.load(open(HOODS))["features"] if HOODS.exists() else []
    years, todo = zillow_years(), []
    for z, r in L.items():
        if r.get("status") != "active":
            continue
        d = D.setdefault(z, {})

        def put(k, value, source, date):
            if (d.get(k) or {}).get("value") != value or d[k].get("source") != source:
                d[k] = {"value": value, "source": source, "date": date}
        facts, read = sweep_facts(r, items)
        for k, v in facts.items():
            put(k, v, S_SWEEP, read)
        if z in years and (d.get("year_built") or {}).get("source") != S_SWEEP:
            put("year_built", years[z]["year"], S_YEAR, years[z]["date"])
        if not d.get("year_built") and (dt.date.fromisoformat(today) - dt.date.fromisoformat(r["first_seen"])).days <= TODO_DAYS:
            todo.append({"zpid": z, "line1": r.get("line1"), "price": r.get("price")})
        for k in ("beds", "baths"):
            if k not in facts and r.get(k):
                if (d.get(k) or {}).get("source") in (None, S_LISTING):
                    put(k, r[k], S_LISTING, r.get("last_seen"))
        pid = (r.get("parid") or C.match(r.get("line1"), r.get("zip"))) if C else None
        p = C.P.get(pid) if pid else None
        xy = (getattr(C, "XY", None) or {}).get(pid) if pid else None
        if C is None and "neighborhood" in d:
            continue  # without the county's locations, keep what is there
        name = neighborhood_at(*(xy or (r.get("lat"), r.get("lng"))), hoods)
        where = "county parcel location" if xy else "Zillow location"
        if name:
            put("neighborhood", name, f"South Bend neighborhood associations ({where})", today)
        elif p or r.get("municipality") or r.get("city"):
            put("neighborhood", (p or {}).get("muni") or r.get("municipality") or r["city"],
                f"township or city: outside the neighborhood associations ({where})", today)
    json.dump(D, open(FILE, "w"), indent=1, sort_keys=True)
    json.dump(todo, open(TODO, "w"), indent=0)
    return D
