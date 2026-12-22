import sys,os,json,glob,statistics as st,datetime as dt,collections,re
os.environ['COUNTY_CACHE']='/tmp/mke.pkl.gz'
sys.path.insert(0,'/home/claude/repo/scripts'); import county, deal, rehab_level
county.MI_LON=50.5
C=county.County(); print('size exp',C.size_exp,'xy',len(C.XY))
# backtest on flip resales since 2025
E=[]
for f in C.flips:
    if f['sale_d']>=dt.date(2025,1,1) and C.P[f['pid']]['sqft'] and C.P[f['pid']]['fmv']:
        r=C.arv(f['pid'],when=f['sale_d'],method='v2')
        if r.get('county_arv'):
            k={'high':1,'medium':.92,'low':.85}[r['county_arv_conf']]
            E.append((r['county_arv']*k/f['sale']-1,r['county_arv_conf'],r['county_arv_parts'][0]/f['sale']-1))
def s(x): a=[abs(v) for v in x]; return dict(n=len(x),miss=round(st.median(a),3),bias=round(st.median(x),3),over10=round(sum(v>.1 for v in x)/len(x),3),over20=round(sum(v>.2 for v in x)/len(x),3))
print('BACKTEST as scored',s([e[0] for e in E])); print(' size-only part, raw',s([e[2] for e in E]))
for c in ('high','medium','low'):
    q=[e[0] for e in E if e[1]==c]
    if q: print(' ',c,s(q))
L={}
for f in glob.glob('/tmp/claude-tool-results/*/*.json'):
    d=json.load(open(f))
    if not (isinstance(d,list) and len(d)>1): continue
    try: rs=json.loads(d[1]['text'])['results']
    except Exception: continue
    for x in rs:
        x=x['result']; a=x['formattedAddress']
        if a['stateOrProvince']=='WI': L[re.search(r'/(\d+)_zpid',x['homeDetailsPageUrl'])[1]]=x
W=json.load(open('/tmp/words.json'));print('listings',len(L)); T=float(os.environ.get('TAX','0.0225')); rents=json.load(open('/tmp/rents.json')) if os.path.exists('/tmp/rents.json') else {}
out=[];un=[]
for z,x in L.items():
    a=x['formattedAddress']; price=x['price']['filteredPrice']; pid=C.match(a['line1'],a['postalCode'])
    if not pid: un.append(a['line1']+' '+a['city']); continue
    p=C.P[pid]; sq=x.get('livingAreaSquareFeet') or p['sqft']; r=C.arv(pid,sqft=sq,list_price=price,method='v2')
    v=r.get('county_arv'); o=dict(z=z,addr=a['line1'],zip=a['postalCode'],price=price,sqft=sq,csqft=p['sqft'],units=p['units'],beds=x.get('bedroomCount'),yr=p['yr'],fmv=p['fmv'],conf=r.get('county_arv_conf'),raw=v,method=r.get('county_arv_method'),check=r.get('county_arv_check'),note=r.get('county_arv_note'),top=r.get('county_arv_top'),last=(p['last_sale'],round(p['last_price'])),pid=pid)
    if v:
        arv=v*{'high':1,'medium':.92,'low':.85}[o['conf']]; lv,_,why=rehab_level.level('',W.get(z,[]),price,v,p['yr'],p['last_sale'],p['last_price'] or None,dt.date(2026,12,22))
        costs=dict(closing=2500,tt_pct=0,tt_rate=0); tax=p['fmv']*T
        for name,l in (('guess',lv),('cos','Cosmetic')):
            u=deal.underwrite(price*.9,arv,sq,rents.get(z),p['fmv'],None,tax,'x',costs,l)
            mx=max(u['mao_flip_30k'],u.get('mao_brrrr_0k') or -1e9)
            o[name]=dict(level=l,rehab=u['rehab_est'],flip=u['flip_profit'],mao=mx,pct=round(mx/price,3),cash=u['brrrr_cash_left'],cf=u['refi_cash_flow'])
        o['arv']=round(arv)
    out.append(o)
json.dump(out,open('/tmp/scored.json','w'),default=str)
S=[o for o in out if o.get('arv')]
print('matched',len(out),'unmatched',len(un),un[:8]); print('valued',len(S),collections.Counter(o['conf'] for o in S),collections.Counter(o['method'] for o in S),'check',sum(bool(o['check']) for o in S))
print('levels',collections.Counter(o['guess']['level'] for o in S)); print('median arv/list',st.median(o['arv']/o['price'] for o in S))
for n in('guess','cos'):
    print(n,{t:sum(o[n]['pct']>=t for o in S) for t in(.6,.7,.8,.9,1)},'hi/med conf',{t:sum(o[n]['pct']>=t and o['conf']!='low' for o in S) for t in(.6,.7,.8,.9,1)})
for o in sorted(S,key=lambda o:-o['guess']['pct'])[:32]: print(o['z'],o['addr'],o['zip'],'$',o['price'],o['sqft'],o['csqft'],'u',o['units'],o['yr'],'av',o['fmv'],'arv',o['arv'],o['conf'],'chk' if o['check'] else '',o['guess'],'cos%',o['cos']['pct'],o['last'])
