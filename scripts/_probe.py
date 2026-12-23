import sys,time,re,json
sys.path.insert(0,"scripts")
import broker_cb as b
F=b.Fetcher(time.time()+900)
L=[json.loads(l) for l in open("state/broker_sweep_southbend/listings.jsonl")]
S=[r for r in L if r["log"][-1]["s"]=="Sold" and r["sold_price"]<200000][:3]+[r for r in L if r["log"][-1]["s"]=="Active" and (r["price"] or 0)<150000][:2]
for r in S:
    _,d=F.get(r["url"]); print("\nHOUSE",r["line1"],r.get("beds"),r.get("baths"))
    for ld in b._lds(d):
        for g in ld.get("@graph") or []:
            for o in (g,g.get("mainEntity") or {},g.get("itemOffered") or {}):
                if isinstance(o,dict) and ("floorSize" in o or "amenityFeature" in o or "yearBuilt" in o):
                    print("LD",{k:o.get(k) for k in("floorSize","yearBuilt","numberOfBedrooms","numberOfBathroomsTotal","numberOfFullBathrooms","numberOfRooms")}, [(x.get("name"),x.get("value")) for x in (o.get("amenityFeature") or []) if isinstance(x,dict)][:60])
    t=re.sub(r"<[^>]+>"," ",re.sub(r"(?s)<script.*?</script>","",d)); t=re.sub(r"\s+"," ",t)
    print("TXT",[t[max(0,m.start()-50):m.end()+40] for m in re.finditer(r"(?i)bedroom|sq\.? ?ft|garage",t)][:14])
