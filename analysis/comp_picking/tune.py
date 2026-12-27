import sys,json,statistics as st
S=json.load(open(sys.argv[1]+'/subs.json'));V=json.load(open(sys.argv[1]+'/values.json'))
D=[(s,v) for s,v in zip(S,V) if s['when']<'2026']
print(len(D),'2025 houses')
def e(s,v,k): 
    x=s['om'] if k=='a' else (v.get(k) or [None])[0]
    return None if not x else x/s['sale']-1
names=['a','b']+[k for k in V[0] if '|' in k]
print(f"{'':22s} cover | own houses: miss lean over10 | vs a, same houses: a miss -> this miss")
for k in names:
    E=[(e(s,v,'a'),e(s,v,k)) for s,v in D]; o=[y for x,y in E if y is not None]; B=[(x,y) for x,y in E if x is not None and y is not None]
    m=lambda z: st.median(abs(q) for q in z)
    print(f"{k:22s} {len(o)/len(D):4.0%} | {m(o):.1%} {st.median(o):+.1%} {sum(q>.1 for q in o)/len(o):4.0%} | {m([x for x,_ in B]):.1%} -> {m([y for _,y in B]):.1%}  n {len(B)}")
