
import json,sys,time
sys.path.insert(0,"scripts")
import broker_cb as b
F=b.Fetcher(time.time()+300)
for z in ("46628","46613","46619"):
    n=1
    while n<8:
        it,more=F.search_page(z,n)
        print(z,n,len(it),more,[(i["line1"],i["zip"],i["price"]) for i in it][:24])
        if not more: break
        n+=1
