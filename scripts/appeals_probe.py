"""One-off probe (Dec 23), round 5: list the Document Portal's "BPAAR Appeals Evidence" documents (query 139)."""
import json, re, time, urllib.request, urllib.error, os, collections
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
API = "https://documents.alleghenycounty.us/PAVNextGen/api"
def req(path, data=None, pause=1.0, accept="application/json, text/plain, */*"):
    time.sleep(pause)
    h = {"User-Agent": BR, "Accept": accept}
    if data is not None: data = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, data=data, headers=h), timeout=90) as r:
            return r.status, r.headers.get("Content-Type", ""), dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), dict(e.headers), e.read()[:1500]
    except Exception as e:
        return type(e).__name__ + ":" + str(e)[:200], "", {}, b""
def mask(col, v):
    return (str(v)[:2] + "…") if re.search(r"name|owner|appellant|party|petitioner", col, re.I) else v
st, ct, _, b = req("/Keywords", {"QueryID": 139}); print("KEYWORDS", st, b[:3000])
st, ct, _, b = req("/CustomQuery/KeywordSearch", {"QueryID": 139, "Keywords": [], "QueryLimit": 0})
print("SEARCH", st, ct, len(b))
d = json.loads(b) if st == 200 else {}
cols = [c.get("Heading") or c.get("Name") or str(c) for c in d.get("DisplayColumns", [])]
print("DisplayColumns raw:", json.dumps(d.get("DisplayColumns"))[:1500])
print("Truncated:", d.get("Truncated"), "count:", len(d.get("Data", [])))
docs = d.get("Data", [])
print("first doc raw keys:", list(docs[0].keys()) if docs else None)
for x in docs[:12]:
    vals = [v.get("Value") if isinstance(v, dict) else v for v in (x.get("DisplayColumnValues") or [])]
    print(" ", x.get("ID"), "|", mask("name", x.get("Name")), "|", x.get("DisplayType"), "|", [mask(c, v) for c, v in zip(cols, vals)])
names = collections.Counter(re.sub(r"[0-9]", "#", str(x.get("Name")))[:30] for x in docs)
print("name shapes:", names.most_common(15))
for x in docs:
    if any("0000282938" in json.dumps(x) or "0000275349" in json.dumps(x) for _ in [0]):
        print("KNOWN CASE HIT:", x.get("ID"), [v.get("Value") if isinstance(v, dict) else v for v in (x.get("DisplayColumnValues") or [])][:6])
if docs:
    did = docs[0]["ID"]
    st, ct, hd, b = req(f"/Document/{did}/", {}, accept="*/*"); print("DOC POST", st, ct, len(b), b[:300])
    st, ct, hd, b = req(f"/Document/{did}/", None, accept="*/*"); print("DOC GET", st, ct, len(b), b[:120], {k: v for k, v in hd.items() if k.lower() in ("content-disposition", "content-length")})
os.makedirs("analysis/appeals/probe", exist_ok=True)
json.dump({"columns": cols, "count": len(docs), "truncated": d.get("Truncated"),
           "ids": [x.get("ID") for x in docs]}, open("analysis/appeals/probe/evidence_ids.json", "w"))
