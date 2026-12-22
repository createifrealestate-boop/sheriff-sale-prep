import sys,json,gzip,pickle,re,datetime as dt,collections
sys.path.insert(0,'/home/claude/repo/scripts'); import county as c
H='/home/claude/repo/analysis/market_test/'
num=c._num
S0=json.load(gzip.open(H+'mke_sales.json.gz')); M=json.load(gzip.open(H+'mke_mprop.json.gz')); XY0=json.load(gzip.open(H+'mke_xy.json.gz'))
def d(s):
    s=s.split()[0]; return dt.date.fromisoformat(s) if '-' in s else dt.datetime.strptime(s,'%m/%d/%Y').date()
P={};ADDR=collections.defaultdict(list)
for m in M:
    if m.get('LAND_USE_GP') not in ('1','2','3','4') : continue
    u=int(float(m['NR_UNITS'])); k=m['TAXKEY']; z=(m.get('GEO_ZIP_CODE')or'')[:5]
    street=c.norm_street(' '.join(x for x in (m.get('SDIR'),m.get('STREET'),m.get('STTYPE')) if x))
    P[k]=dict(units=u,nb=m.get('NEIGHBORHOOD'),nbname='',muni=m.get('NEIGHBORHOOD'),school='MPS',zip=z,sqft=num(m['BLDG_AREA']),beds=num(m.get('BEDROOMS')),baths=(num(m.get('BATHS'))or 0)+.5*(num(m.get('POWDER_ROOMS'))or 0),yr=num(m.get('YR_BUILT')),cond='',fmv=num(m.get('C_A_TOTAL')),addr=f"{m['HOUSE_NR_LO']} {street}",last_sale=(m.get('CONVEY_DATE')or'')[:10],last_price=(num(m.get('CONVEY_FEE'))or 0)/.003,own=m.get('OWN_OCPD'),delq=m.get('TAX_DELQ'))
    lo,hi=int(m['HOUSE_NR_LO']),int(m.get('HOUSE_NR_HI')or m['HOUSE_NR_LO'])
    for h in range(lo,min(hi,lo+20)+1): ADDR[f"{h}|{street}|{z}"].append(k); ADDR[f"{h}|{street}"].append(k)
S=set()
for s in S0:
    k=s['taxkey'].zfill(10)
    if s['PropType']=='Residential' and k in P: S.add((k,d(s['Sale_date']),float(s['Sale_price']),'VALID SALE'))
S=sorted(S); by=collections.defaultdict(list)
for s in S: by[s[0]].append(s)
F=[]
for k,v in by.items():
    for i,b in enumerate(v):
        for r in v[i+1:]:
            n=(r[1]-b[1]).days
            if n<60: continue
            if n<=548 and r[2]>=1.4*b[2] and r[2]-b[2]>=25000 and r[2]>=50000: F.append(dict(pid=k,buy_d=b[1],buy=b[2],buy_type=b[3],sale_d=r[1],sale=r[2],days=n))
            break
pickle.dump(dict(built='2026-12-22',v=2,P=P,ADDR=dict(ADDR),S=S,flips=F),gzip.open('/tmp/mke.pkl.gz','wb')); pickle.dump({k:tuple(v) for k,v in XY0.items()},gzip.open('/tmp/county_xy.pkl.gz','wb'))
print(len(P),len(S),len(F),'xy',sum(k in XY0 for k in P)/len(P))
r=[s[2]/P[s[0]]['fmv'] for s in S if s[1].year==2026 and P[s[0]]['fmv']]; r.sort(); print('price/assessed 2026',r[len(r)//4],r[len(r)//2],r[3*len(r)//4])
