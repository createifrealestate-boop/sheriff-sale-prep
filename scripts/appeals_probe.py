"""One-off probe (Dec 23), round 3: the Document Portal's API (Hyland OnBase Public Access)."""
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
D = "https://documents.alleghenycounty.us/PAVClient/"
st, ct, b = get(D + "obpa/obpa_app.js"); t = b.decode("utf-8", "replace")
for m in sorted(set(re.findall(r'this\.URI\+"([^"]+)"', t))): print("API path:", m)
for pat in [r'\.json"', r"config\.get\(", r"loadConfig|ConfigService|APP_INITIALIZER", r'"\.\./[^"]+"', r'"assets/[^"]+"']:
    for m in list(re.finditer(pat, t))[:5]:
        print(f"[{pat}]", t[max(0, m.start()-200):m.end()+200].replace("\n", " ")); print("---")
roots = ["https://documents.alleghenycounty.us/api", "https://documents.alleghenycounty.us/PAVClient/api",
         "https://documents.alleghenycounty.us/PublicAccessProvider/api", "https://documents.alleghenycounty.us/PAVAPI/api"]
found = None
for r0 in roots:
    for p in ["/CustomQuery", "/CustomQueries", "/DocumentTypes", "/Config"]:
        st, ct, b = get(r0 + p, pause=0.5)
        print("TRY", r0 + p, st, ct, b[:400])
        if st == 200 and "json" in ct and not found: found = r0
if found:
    st, ct, b = get(found + "/CustomQuery")
    open(f"{OUT}/custom_queries.json", "wb").write(b)
    try:
        q = json.loads(b); print(json.dumps(q, indent=1)[:6000])
    except Exception as e: print("parse", e, b[:500])
