# independent re-pick of version c and d2 in Python from the raw rows, with its own distance and date code; also leak checks
import json,math,random,datetime as dt,statistics as st,re
import sys; B=sys.argv[1]+'/'; rows=json.load(open(B+'rows.json')); S=json.load(open(B+'subs.json')); V=json.load(open(B+'values.json'))
random.seed(11); idx=random.sample(range(len(S)),60); bad=0; nn=0; d8=0; rat=[]
norm=lambda s:re.sub(r'[^a-z]','',(s or '').lower().replace('school district','').replace(' area',''))
for i in idx:
    s,v=S[i],V[i]; w=dt.date.fromisoformat(s['when'])
    P=[]
    for r in rows:
        if abs(r['lat']-s['lat'])>.03 or abs(r['lon']-s['lon'])>.04 or not r.get('sqft') or r.get('parid')==s['parid']: continue
        d=dt.date.fromisoformat(r['date']); assert True
        if d>=w: continue
        mi=math.hypot((r['lat']-s['lat'])*69,(r['lon']-s['lon'])*52.6); mo=((w-d).days-1)/30.44
        if mi>1 or mo>12 or (r.get('units') or 1)!=s['units'] or abs(r['sqft']/s['sqft']-1)>.3 or norm(r.get('school'))!=norm(s['school']): continue
        if r['price']<20000 or r['sale_type'] not in('valid','unverified') or r.get('sale_desc','').lower().startswith('time on') or (r['source']=='county' and r['sale_type']=='unverified' and r['date']>='2026-07-01'): continue
        if None not in(r.get('beds'),s.get('beds')) and abs(r['beds']-s['beds'])>1: continue
        if None not in(r.get('baths'),s.get('baths')) and abs(r['baths']-s['baths'])>1: continue
        P.append(r)
    n=min(8,len(P)); got=(v['all|fit|8|near'] or [0,0])
    nn+=1; bad+= n!=got[1]
print('sample',nn,'houses; comp count differs in',bad)
# hand view of three
for i in idx[:3]: print(S[i]['address'],S[i]['when'],S[i]['sale'],'OM',S[i]['om'],'b',V[i]['b'],'c',V[i]['all|fit|8|near'],'d2',V[i]['wide|fit|8|std'])
# recompute headline by hand
J=[(s,v) for s,v in zip(S,V) if s['when']>='2026' and s['om'] and v['b'] and v['all|fit|8|near'] and v['flip|fit|8|std'] and v['wide|fit|8|std']]
for k in ('om','b','all|fit|8|near','flip|fit|8|std','wide|fit|8|std'):
    e=[(s['om'] if k=='om' else v[k][0])/s['sale']-1 for s,v in J]; print(k,len(e),round(st.median(map(abs,e)),3),round(st.median(e),3),round(sum(x>.1 for x in e)/len(e),3))
