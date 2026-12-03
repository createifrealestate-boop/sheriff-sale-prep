# Area cash-flow deep dive (Dec 3 2026)

Where single-family BRRRR cash-flows in Allegheny County, at what buy price, and how far below asking sellers go.
Report: Claude doc "Where the cash flow is: Allegheny County buy-side deep dive"; sheet and dashboard linked from it.

Run order (workspace; needs the county cache from `scripts/county.py build`, `reference/acs_allegheny.json`,
the Pittsburgh neighborhoods and 2020 tract GeoJSON from WPRDC in the working folder, shapely + pyproj):
1. `join.py`     broker sweep listings -> county parcels (listings.pkl)
2. `areas.py`    area stats: county sales/flips, rents (HUD SAFMR x Zillow calibration), tax, ACS, crime/school, BRRRR via scripts/deal.py
3. `grade.py`    investor class A-D (weighted percentiles) + verdict
4. `supply.py`   sales and active listings at or under the BRRRR max
5. `offers.py`   sale-to-asking patterns (price, days, cuts, condition, assessed, class, month)
Extra columns (30-yr-fixed-only max buy, rent -15%) were added in the session; see areas.csv.

Key results: refi works in 31 of 181 areas on a 30-year fixed (24 D), 46 with the 5-yr interest-only option;
dividing line ARV ~$250k and rent >= ~0.8% of ARV; tax/rent median 9% city vs 22% suburbs;
under $100k asking, typical sale 89-93% of asking, 4 in 10 at <= 90%.
