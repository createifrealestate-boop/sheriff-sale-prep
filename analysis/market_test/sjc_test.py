import sys,os,gzip,glob,json,collections,datetime as dt,statistics as st,re
sys.path.insert(0,'/home/claude/repo/scripts'); import county,deal,rehab_level
P={};A=collections.defaultdict(list)
for l in gzip.open(glob.glob('/tmp/sj/*')[0],'rt',encoding='latin-1'):
    cl=l[193:196].strip()
    if not re.match(r'5[1-4]\d$|5[1-4]\d',cl): continue
    k=l[:25].strip(); av=float(l[492:504].strip() or 0); hn,s=county.split_line1(l[93:153].strip()); z=l[183:188]
    P[k]=dict(cl=cl,nb=l[196:208].strip(),av=av,city=l[153:183].strip(),addr=l[93:153].strip(),zip=z)
    if hn: A[hn,s,z].append(k); A[hn,s].append(k)
print('residential parcels',len(P),collections.Counter(p['cl'] for p in P.values()).most_common(8))
S=[]
for x in json.load(gzip.open('/home/claude/repo/analysis/market_test/sjc_sdf.json.gz')):
    k=re.sub(r'\D','',x['A1_Parcel_Number']); 
    pr=float(x['E1_Sales_Price'])/100
    if x['C9_Num_Parcels']!='1' or pr<3000: continue
    S.append((k,dt.date.fromisoformat(x['C7_Conveyance_Date'][:10]),pr,x.get('P2_16_Valid_Trending')=='Y',x['C1_Sheriff_Sale'],x['C3_Quitclaim']))
S=sorted(set(S)); print('single-parcel sales',len(S),'on residential parcels',sum(s[0] in P for s in S))
S=[s for s in S if s[0] in P]; by=collections.defaultdict(list)
print('valid',sum(s[3] for s in S),'by yr',collections.Counter((s[1].year,s[3]) for s in S)); v26=[s[2] for s in S if s[1].year==2026 and s[3]]; print('median 2026 valid',st.median(v26) if v26 else None)
for s in S: by[s[0]].append(s)
F=[]
for k,v in by.items():
    for i,b in enumerate(v):
        if b[5]=='Y': continue
        for r in v[i+1:]:
            n=(r[1]-b[1]).days
            if n<60: continue
            if n<=548 and r[2]>=1.4*b[2] and r[2]-b[2]>=25000 and r[2]>=50000 and r[5]!='Y': F.append((k,r[1],r[2],b[2]))
            break
print('flips',len(F),collections.Counter(f[1].year for f in F))
byn=collections.defaultdict(list); byc=collections.defaultdict(list)
for f in F:
    p=P[f[0]]
    if p['av']>10000: byn[p['nb']].append((f[1],f[2]/p['av'],f[0])); byc[p['city']].append((f[1],f[2]/p['av'],f[0]))
def arv(k,when):
    p=P[k]; lo=when-dt.timedelta(days=732)
    for pool,c in((byn[p['nb']],1),(byc[p['city']],.85)):
        q=[r for d,r,j in pool if lo<=d<when and j!=k]
        if len(q)>=3: return st.median(q)*p['av']*c,('nbhd' if c==1 else 'city'),len(q)
    return None,None,0
E=[]
for f in F:
    if f[1].year>=2025 and P[f[0]]['av']>10000:
        a,w,n=arv(f[0],f[1])
        if a: E.append((a/f[2]-1,w))
for w in('nbhd','city'):
    q=[e for e,x in E if x==w]
    if q: print('backtest',w,len(q),'miss',round(st.median(map(abs,q)),3),'bias',round(st.median(q),3),'over20',round(sum(e>.2 for e in q)/len(q),3))
L={}
for f in glob.glob('/tmp/claude-tool-results/*/*.json'):
    d=json.load(open(f))
    try: rs=json.loads(d[1]['text'])['results']
    except Exception: continue
    for x in rs:
        x=x['result']
        if x['formattedAddress']['stateOrProvince']=='IN': L[x['homeDetailsPageUrl']]=x
o=[]
for x in L.values():
    a=x['formattedAddress']; h,s=county.split_line1(a['line1']); ks=set(A.get((h,s,a['postalCode'])) or A.get((h,s)) or [])
    if len(ks)!=1: continue
    k=ks.pop(); v,w,n=arv(k,dt.date(2026,12,22)); sq=x.get('livingAreaSquareFeet'); pr=x['price']['filteredPrice']
    if not v or not sq: continue
    r={}
    for l in('Medium','Cosmetic'):
        u=deal.underwrite(pr*.9,v,sq,None,None,None,None,'x',dict(closing=2500,tt_pct=0,tt_rate=0),l); r[l]=(round(u['mao_flip_30k']/pr,2),u['flip_profit'])
    o.append((r['Medium'][0],r['Cosmetic'][0],a['line1'],a['city'],pr,sq,round(v),w,n,P[k]['av'],r))
print('listings',len(L),'valued',len(o),{t:sum(q[0]>=t for q in o) for t in(.6,.7,.8,.9)},'cos',{t:sum(q[1]>=t for q in o) for t in(.6,.7,.8,.9)},'median arv/list',st.median(q[6]/q[4] for q in o))
for q in sorted(o,reverse=True)[:12]: print(q)
