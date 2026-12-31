set -x
ls -la cache cache_milwaukee cache_southbend
cat cache/county.built
N=$PWD; rm -rf /tmp/old /tmp/new
git worktree add /tmp/old origin/main -f; cp -r . /tmp/new
for d in cache cache_milwaukee cache_southbend; do [ -d $d ] && { cp -r $d /tmp/old/; cp -r $d /tmp/new/; }; done
for w in old new; do cd /tmp/$w
  cp state/crm.json /tmp/crm_$w.json
  [ $w = new ] && python3 -c "
import json,sys; sys.path.insert(0,'scripts'); from classify import portal_parcel
d=json.load(open('state/crm.json'))
for p in d['properties']: p['portal_parcel']=portal_parcel(p.get('parcels'))
json.dump(d,open('state/crm.json','w'))" && python3 scripts/fetch_assessed.py && cp state/crm.json /tmp/crm_new.json
  python3 scripts/county.py sheriff /tmp/crm_$w.json
  python3 -I scripts/score.py --rescore /tmp/crm_$w.json
  python3 scripts/wholesale.py --no-crm
  python3 scripts/onmarket_update.py
  MARKET=milwaukee COUNTY_CACHE=$PWD/cache_milwaukee/county.pkl.gz python3 scripts/onmarket_update.py
  MARKET=southbend COUNTY_CACHE=$PWD/cache_southbend/county.pkl.gz python3 scripts/onmarket_update.py
done
cd $N; python3 scripts/test_nine.py
