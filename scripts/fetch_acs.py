"""Census ACS 5-year figures for Allegheny County, by municipality (county subdivision) and census tract.

Used by the area cash-flow analysis (analysis/areas/). Runs in GitHub Actions (the Claude workspace can't reach
api.census.gov). No API key needed at this volume. Writes reference/acs_allegheny.json.

Variables: median gross rent (all, 1/2/3 bedrooms), median home value, renter share, median household income,
vacancy, poverty rate, housing units.
Usage: python3 scripts/fetch_acs.py
"""
import datetime as dt, json, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARS = {
    "B25064_001E": "rent_median", "B25031_003E": "rent_1br", "B25031_004E": "rent_2br", "B25031_005E": "rent_3br",
    "B25077_001E": "value_median", "B25003_001E": "tenure_total", "B25003_003E": "renters", "B19013_001E": "income_median",
    "B25002_001E": "units", "B25002_003E": "vacant", "B17001_001E": "pov_total", "B17001_002E": "pov_below",
}


def get(year, geo):
    url = (f"https://api.census.gov/data/{year}/acs/acs5?get=NAME,{','.join(VARS)}"
           f"&for={geo}&in=state:42%20county:003")
    req = urllib.request.Request(url, headers={"User-Agent": "create-if-analysis/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read().decode("utf-8", "replace")
    try:
        rows = json.loads(body)
    except ValueError:
        raise RuntimeError(f"not JSON from {url}: {body[:300]!r}")
    head, out = rows[0], {}
    for row in rows[1:]:
        d = dict(zip(head, row))
        key = d.get("tract") or d.get("county subdivision")
        rec = {"name": d["NAME"].split(",")[0]}
        for v, k in VARS.items():
            try:
                x = float(d[v])
                rec[k] = x if x >= 0 else None  # negative = Census "no data" codes
            except (TypeError, ValueError):
                rec[k] = None
        t, ren = rec.pop("tenure_total"), rec.pop("renters")
        rec["renter_share"] = round(ren / t, 3) if t and ren is not None else None
        u, v = rec.get("units"), rec.pop("vacant")
        rec["vacancy"] = round(v / u, 3) if u and v is not None else None
        p, b = rec.pop("pov_total"), rec.pop("pov_below")
        rec["poverty"] = round(b / p, 3) if p and b is not None else None
        out[key] = rec
    return out


def main():
    for year in (2024, 2023):
        try:
            munis, tracts = get(year, "county%20subdivision:*"), get(year, "tract:*")
            break
        except Exception as e:  # newest year not out yet
            print(f"ACS {year}: {e}")
    else:
        raise SystemExit("no ACS year worked")
    out = {"source": f"US Census ACS 5-year {year} (api.census.gov)", "built": dt.date.today().isoformat(),
           "note": "Gross rent includes utilities; all renters, not only recent movers, so it runs below asking rents.",
           "munis": munis, "tracts": tracts}
    p = ROOT / "reference" / "acs_allegheny.json"
    json.dump(out, open(p, "w"), indent=0)
    print(f"ACS {year}: {len(munis)} municipalities, {len(tracts)} tracts -> {p}")


if __name__ == "__main__":
    main()
