"""One-off probe (Dec 23), round 4: Document Portal config, queries and a test search by appeal case number."""
import json, re, time, urllib.request, urllib.error, urllib.parse, os
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
OUT = "analysis/appeals/probe"; os.makedirs(OUT, exist_ok=True)
def get(url, data=None, headers=None, pause=1.0):
    time.sleep(pause)
    h = {"User-Agent": BR, "Accept": "application/json, text/plain, */*"}; h.update(headers or {})
    if data is not None and not isinstance(data, bytes): data = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()[:1500]
    except Exception as e:
        return type(e).__name__ + ":" + str(e)[:200], "", b""
P = "https://documents.alleghenycounty.us/PAVClient/PublicAccess/"
st, ct, b = get(P + "obpa-config.json"); print("CONFIG", st, ct); print(b.decode("utf-8", "replace")[:5000])
open(f"{OUT}/obpa-config.json", "wb").write(b)
cfg = json.loads(b.decode("utf-8-sig")) if st == 200 else {}
api = (cfg.get("api") or {}).get("url") or "/api"
API = urllib.parse.urljoin(P, api); print("API root", API)
st, ct, b = get(P + "../obpa/obpa_app.js"); t = b.decode("utf-8", "replace")
for pat in [r'"/CustomQuery/KeywordSearch"', r'"/Document/"', r"parseKeyword=", r"parseDocumentList=", r"toRequest|KeywordResponse", r'"/Keywords"']:
    for m in list(re.finditer(pat, t))[:3]:
        print(f"[{pat}]", t[max(0, m.start()-400):m.end()+600].replace("\n", " ")); print("---")
for p in ["/CustomQuery", "/DocumentType"]:
    st, ct, b = get(API.rstrip("/") + p); print("GET", p, st, ct); print(b.decode("utf-8", "replace")[:4000])
    open(f"{OUT}/api{p.replace('/', '_')}.json", "wb").write(b)
