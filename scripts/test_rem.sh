set -x
rm -rf /tmp/old /tmp/new; git worktree add /tmp/old origin/main -f; cp -r . /tmp/new
for w in old new; do cp -r cache cache_milwaukee /tmp/$w/; cd /tmp/$w; python3 scripts/onmarket_update.py; MARKET=milwaukee COUNTY_CACHE=$PWD/cache_milwaukee/county.pkl.gz python3 scripts/onmarket_update.py; cd -; done
cp /tmp/new/state/onmarket/crm.json /tmp/first.json; (cd /tmp/new; python3 scripts/onmarket_update.py --rescore)
python3 - <<'P'
import json, sys
sys.path.insert(0, "/tmp/new/scripts"); import deal_watch as W
j = lambda p: json.load(open(p))
f, s = j("/tmp/first.json"), j("/tmp/new/state/onmarket/crm.json")
print("second pass same:", f["listings"] == s["listings"], f["run"]["new_today"], s["run"]["new_today"])
from collections import Counter
print(Counter(k for x, y in zip(f["listings"], s["listings"]) for k in set(x) | set(y) if x.get(k) != y.get(k)))
for m in ("onmarket", "onmarket_milwaukee"):
    a, b = ({x["zpid"]: x for x in j(f"/tmp/{w}/state/{m}/crm.json")["listings"]} for w in ("old", "new"))
    d = [{"address": y["address"], "price": y.get("list_price"), "arv": y.get("arv"), "level": [a[z].get("rehab_level"), y.get("rehab_level")], "max": [W.max_offer(a[z]), W.max_offer(y)],
          "deal": [W.outstanding(a[z]), W.outstanding(y)], "why": y.get("rehab_level_why"), "conf": y.get("county_arv_conf")} for z, y in b.items() if a[z].get("rehab_level") != y.get("rehab_level") or W.max_offer(a[z]) != W.max_offer(y) or W.outstanding(a[z]) != W.outstanding(y)]
    json.dump(d, open(f"/tmp/{m}.json", "w"), indent=0); print(m, len(b), "changed", len(d), "deals", sum(W.outstanding(x) for x in a.values()), sum(W.outstanding(x) for x in b.values()))
P
cp /tmp/onmarket.json test_out/
