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
- Rents: look up **every** entry in the city's `rent_todo.json` (up to 250; HUD has no ZIP rents here, so all scored houses
  need one). Otherwise as in section 3 of the Pittsburgh run, with workflow `southbend.yml`, `state/onmarket_southbend/rent_todo.json`
  and `--market southbend` on the extract.
- Report in one line: listings found, active, scored, rents added.
