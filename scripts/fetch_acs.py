"""Census ACS 5-year figures for Allegheny County, by municipality (county subdivision) and census tract.

Used by the area cash-flow analysis. Runs in GitHub Actions (the Claude workspace cannot reach Census sites).
api.census.gov). No API key needed at this volume. Writes reference/acs_allegheny.json.

Variables: median gross rent (all, 1/2/3 bedrooms), median home value, renter share, median household income,
vacancy, poverty rate, housing units.
Usage: python3 scripts/fetch_acs.py
"""
import datetime as dt, json, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLES = "B25064,B25031,B25077,B25003,B19013,B25002,B17001"
# Census Reporter column ids (table + 3-digit column)
COLS = {"rent_median": "B25064001", "rent_1br": "B25031003", "rent_2br": "B25031004", "rent_3br": "B25031005",
        "value_median": "B25077001", "income_median": "B19013001", "units": "B25002001"}


def get(level):
    """level: '060' municipalities (county subdivisions) or '140' tracts, within Allegheny County (05000US42003).
    Census Reporter (api.censusreporter.org) serves the Census ACS tables without a key; api.census.gov now needs one."""
    url = f"https://api.censusreporter.org/1.0/data/show/latest?table_ids={TABLES}&geo_ids={level}|05000US42003"
    req = urllib.request.Request(url, headers={"User-Agent": "create-if-analysis/1.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        d = json.loads(body)
    except ValueError:
        raise RuntimeError(f"not JSON from {url}: {body[:300]!r}")
    out = {}
    for geoid, tabs in d["data"].items():
        est = {}
        for t in tabs.values():
            est.update(t.get("estimate") or {})
        g = lambda c: est.get(c)
        rec = {"name": d["geography"][geoid]["name"].split(",")[0], "geoid": geoid}
        for k, c in COLS.items():
            rec[k] = g(c)
        t, ren = g("B25003001"), g("B25003003")
        rec["renter_share"] = round(ren / t, 3) if t and ren is not None else None
        u, v = g("B25002001"), g("B25002003")
        rec["vacancy"] = round(v / u, 3) if u and v is not None else None
        p, b = g("B17001001"), g("B17001002")
        rec["poverty"] = round(b / p, 3) if p and b is not None else None
        out[geoid.split("US")[-1]] = rec
    return out, d.get("release", {}).get("name", "")


def main():
    munis, rel = get("060")
    tracts, _ = get("140")
    year = rel
    p = ROOT / "reference" / "acs_allegheny.json"
    old = json.load(open(p)) if p.exists() else {}
    if rel and f"US Census {rel} " in old.get("source", ""):
        return print(f"No new release: still {rel}")
    if not rel or len(munis) < 120 or len(tracts) < 350:
        raise SystemExit(f"Census answer looks incomplete ({rel!r}, {len(munis)} municipalities, {len(tracts)} tracts); nothing changed")
    # a release that lost whole columns (or came as 1-year data for big places only) must not replace a good file
    for k in ("rent_median", "value_median", "income_median", "poverty"):
        a, b = (sum(r.get(k) is not None for r in d.values()) for d in (old.get("munis", {}), munis))
        if b < 0.9 * a:
            raise SystemExit(f"Census {rel}: {k} filled for {b} municipalities, was {a}; nothing changed")
    out = {"source": f"US Census {rel} via Census Reporter (api.censusreporter.org)", "built": dt.date.today().isoformat(),
           "note": "Gross rent includes utilities; all renters, not only recent movers, so it runs below asking rents.",
           "munis": munis, "tracts": tracts}
    json.dump(out, open(p, "w"), indent=0)
    print(f"ACS {year}: {len(munis)} municipalities, {len(tracts)} tracts -> {p}")


if __name__ == "__main__":
    main()
