# Comp picking test (Dec 27, 2026). Nothing here is used live.

Question: does picking comps the way appraisers do make our Pittsburgh ARV more accurate? Result and decision: project doc
claude/comp-picking-test.md.

1. `python3 scripts/county.py build /tmp/county`; label caches from branch arv-labels-test: `analysis/arv_labels/build.py /tmp/county <labels>`
2. `step1.py <Cleveland workbook>` (what gets picked) and `scarce.py` (what gives when comps are scarce)
3. `step2.py` (picked vs skipped, pick score, price lean; Pittsburgh only, Cuyahoga sales were not reachable)
4. `export.py <labels> <bt>`, then `node value.mjs <live> <bt>`: <live> holds the CRM's comps.js + districts.js, historic.json
   (src/data/historic_districts.json) and a package.json with "type": "module"
5. `tune.py <bt>` (2025 houses only, where settings were chosen), `judge.py <bt>` (2026 houses), `verify.py <bt>` (independent re-pick)
