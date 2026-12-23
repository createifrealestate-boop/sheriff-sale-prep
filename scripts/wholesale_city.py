"""Score wholesale deals that are in Milwaukee or South Bend with that city's own records (called by scripts/wholesale.py).

The On-Market scoring code reads its market at import time (MARKET, COUNTY_CACHE), so each city is scored in its own
process: python3 scripts/wholesale_city.py in.json out.json, with MARKET and COUNTY_CACHE set. in.json: [[key, listing], ...]
out.json: {key: score fields}.
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from onmarket_update import score_listing, risky_penalty  # noqa: E402
from county import County  # noqa: E402

C = County()
out = {}
for k, lr in json.load(open(sys.argv[1])):
    sc = score_listing(lr, C, {}, offer_pct=1.0)
    lr.update(sc)
    sc.update(risky_penalty({**lr, "price": lr["price"]}))
    out[k] = sc
json.dump(out, open(sys.argv[2], "w"), default=str)
print(f"scored {len(out)} wholesale deals with city records from {C.built}")
