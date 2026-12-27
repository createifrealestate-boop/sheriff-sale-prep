# Comp weights test (Dec 27, 2026). Nothing here is used live.

Question: can the points that rank comps on the Comps page be measured from county sales instead of set by hand? Results and decision:
project doc claude/comp-weights-test.md. Folders below are scratch folders, not committed. House-level output with our own comp sets stays out of this public repo.

1. `python3 scripts/county.py build /tmp/county`; `analysis/arv_labels/build.py /tmp/county /tmp/labels` (branch arv-labels-test);
   `python3 analysis/comp_picking/export.py /tmp/labels /tmp/bt` (all sale rows + the flips to value)
2. /tmp/live = the CRM's src/lib/comps.js + districts.js, src/data/historic_districts.json as historic.json, and a package.json with "type": "module"
3. `node analysis/comp_weights/pairs.mjs /tmp/live /tmp/bt /tmp/cw` (pairs, sales through 2025; END and START set the dates)
4. `points.py /tmp/cw /tmp/bt /tmp/cw/points.json` (the points), `report.py` (ranges, counts, other ways of measuring), `holdout.py` (picks on late-2025 sales, and whether to split city / price)
5. `people.py /tmp/cw/points.json out.json` (appraisers' picks); `value.mjs` then `judge.py` (2026 flips); `KEYS=1 value.mjs` then `verify.py` (separate re-pick)
6. `houses.mjs` (old and new top 5; needs the CompSet and CompTag rows from the CRM)

Design choices were made on flips resold Jul-Dec 2025 with points fitted on sales to June 2025 (`points.py --until 2025-06-30`, `value.mjs ... 2025-07-01 2025-12-31`,
judge_late2025.json). Then the points were refitted on everything through 2025 and judged once on 2026.

With photo ratings: add the rating to each row in export.py, give `condition()` in fit.py one column per level instead of flip label / county rating / price against assessed,
and rerun 3 to 5 with END moved forward and a later year kept aside for judging.
