# Milwaukee part of the On-Market run

Do this after the Pittsburgh run in `scripts/ONMARKET_RUN.md` is finished and pushed, in the same session. If anything
here fails, say so in the report; it never affects Pittsburgh. The rules (never push an empty sweep, don't ask
questions) are the same. State: `state/onmarket_milwaukee/`. Workflow: "Milwaukee update" (`milwaukee.yml`).

- Kind of run: the same rule as Pittsburgh (Monday / Thursday New York time, or last sweep 4+ days old), read from
  `state/onmarket_milwaukee/listings.json` `meta.last_sweep`. `TM=$(date -u +%Y-%m-%dT%H:%M:%SZ)` before the first search.
- Searches: the same requests as Pittsburgh with region `{"name": "Milwaukee, WI", "regionDisplayName": "Milwaukee"}`
  (the name must be exactly "Milwaukee, WI": the extract sorts searches by it). Nearly every listing in the buy box is
  inside the city, so the suburbs are left out (the city's records don't cover them).
  - **Daily:** new listings `{"max": 2}`, price 0-200000 (one search); every listing word with `{"max": 2}`, 0-200000;
    recently sold `{"max": 7}`, 0-250000.
  - **Sweep:** the six days-on-Zillow bands with price bands 0-120000 and 120001-200000 (12 searches; split any capped
    one), plus recently sold. **Word catch-up:** if `meta.words_backfill` is missing, also run every listing word over
    the whole box (no `daysOnZillow`, price 0-200000; split if capped).
- Save: `python3 -I scripts/onmarket_extract.py --since "$TM" --kind daily|sweep --market milwaukee`, then commit
  `state/onmarket_milwaukee/raw` ("Milwaukee pull <date> (<kind>)") and push.
- Rents: look up **every** entry in the city's `rent_todo.json` (up to 250; HUD has no ZIP rents here, so all scored houses
  need one). Otherwise as in section 3 of the Pittsburgh run, with workflow `milwaukee.yml`, `state/onmarket_milwaukee/rent_todo.json`
  and `--market milwaukee` on the extract.
- Report in one line: listings found, active, scored, rents added.
