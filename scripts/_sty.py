import json,csv,subprocess,collections as c
g=lambda u: subprocess.run(["curl","-sSLf","-A","Mozilla/5.0","-m","300",u],capture_output=True,check=True).stdout.decode("utf-8-sig","replace")
R=lambda ds: json.loads(g("https://data.milwaukee.gov/api/3/action/package_show?id="+ds))["result"]["resources"]
mp={m["TAXKEY"].zfill(10):m for m in csv.DictReader(g(next(r["url"] for r in R("mprop") if r["format"]=="CSV")).splitlines())}
S=[]
for r in R("property-sales-data"):
    if (r["name"] or "").strip() in("2024","2025"): S+=list(csv.DictReader(g(r["url"]).splitlines()))
print("COLS",list(S[0])); k=next(x for x in S[0] if x.lower()=="style"); m=c.defaultdict(c.Counter)
for x in S:
    p=mp.get(x["taxkey"].zfill(10))
    if p and x["PropType"]=="Residential": m[p["BLDG_TYPE"]][x.get(k)]+=1
print("STYLES",json.dumps({a:b.most_common(3) for a,b in sorted(m.items())}))
print("BSMT",c.Counter(p["BASEMENT"] for p in mp.values()).most_common(8),"PARK",c.Counter(p["PARKING_TYPE"] for p in mp.values()).most_common(8),c.Counter(p["PARKING_SPACES"] for p in mp.values()).most_common(5))
