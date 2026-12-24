# South Bend part of the On-Market run

Do this after Pittsburgh (`scripts/ONMARKET_RUN.md`) and Milwaukee (`scripts/MILWAUKEE_RUN.md`), in the same session. If
anything here fails, say so in the report; it never affects the other cities. The rules (never push an empty sweep, don't
ask questions) are the same. State: `state/onmarket_southbend/`. Workflow: "South Bend update" (`southbend.yml`).

- Kind of run: the same rule as Pittsburgh (Monday / Thursday New York time, or last sweep 4+ days old, or no sweep yet),
  read from `state/onmarket_southbend/listings.json` `meta.last_sweep`. `TS=$(date -u +%Y-%m-%dT%H:%M:%SZ)` before the first search.
- Searches: the same requests as Pittsburgh with region `{"name": "South Bend, IN", "regionDisplayName": "South Bend"}`
  (the name must be exactly "South Bend, IN": the extract sorts searches by it). **Price tops out at $125,000 here**
  (`max_price` in `reference/markets.json`), about 65 listings, so one price band is enough.
  - **Daily:** new listings `{"max": 2}`, price 0-125000 (one search); every listing word with `{"max": 2}`, 0-125000;
    recently sold `{"max": 7}`, 0-160000.
  - **Sweep:** the six days-on-Zillow bands at price 0-125000 (6 searches), plus recently sold. **Word catch-up:** if
    `meta.words_backfill` is missing, also run every listing word over the whole box (no `daysOnZillow`, price 0-125000).
- Save: `python3 -I scripts/onmarket_extract.py --since "$TS" --kind daily|sweep --market southbend`, then commit
  `state/onmarket_southbend/raw` ("South Bend pull <date> (<kind>)") and push.
- Rents: look up **every** entry in the city's `rent_todo.json` (up to 250; the user wants a rent on every scored
  house). Otherwise as in section 3 of the Pittsburgh run, with workflow `southbend.yml`, `state/onmarket_southbend/rent_todo.json`
  and `--market southbend` on the extract.
- Year built (new listings only; the county has none): after the same workflow run and `git pull` as for the rents, look up
  every entry in `state/onmarket_southbend/house_todo.json` (often empty: then skip this). Don't use the property-details
  tool, it refuses houses that are for sale. Search instead, one house at a time, by its exact price, and halve the years:
  ```json
  {"propertySearchRegionFiltersRequest": {"propertySearchRegions": [{"name": "South Bend, IN", "regionDisplayName": "South Bend"}]},
   "propertyFiltersRequest": {"salePrice": {"min": PRICE, "max": PRICE}, "homeTypes": ["singleFamily", "multiFamily"],
     "homeStatuses": ["fsba", "fsbo"], "forSaleListingStatuses": ["active"], "yearBuilt": {"min": Y1, "max": Y2}}}
  ```
  Start with 1890-1953. If the house (match its zpid) is there, search the lower half of the range; found = keep that half,
  not found = the upper half; go on until it is found with `min` = `max`. Only that last search counts, so always do it,
  also when just one year is left. Not in 1890-1953: try 1954-2030, then 1800-1889; in none of them = Zillow has no
  year, go on to the next house. **About 8 searches per house, 10 at most**; then leave it (it stays on the list for 7
  days). Houses at the same price share searches. Save together with the rents: one extract, one commit, one workflow run
  (run it for the years alone if there are no rents). Beds, baths and neighborhood need no lookup.
- Report in one line: listings found, active, scored, rents added, years added.
