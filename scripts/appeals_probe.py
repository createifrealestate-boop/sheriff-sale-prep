"""One-off probe (Dec 23), round 6: portal search by case number; WPRDC appeals dataset."""
import json, re, time, urllib.request, urllib.error, urllib.parse, os
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
API = "https://documents.alleghenycounty.us/PAVNextGen/api"
def req(url, data=None, pause=1.0, accept="application/json, text/plain, */*"):
    time.sleep(pause)
    h = {"User-Agent": BR, "Accept": accept}
    if data is not None: data = json.dumps(data).encode(); h["Content-Type"] = "application/json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=90) as r:
            return r.status, r.headers.get("Content-Type", ""), dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), dict(e.headers), e.read()[:1500]
    except Exception as e:
        return type(e).__name__ + ":" + str(e)[:200], "", {}, b""
st, ct, _, b = req("https://documents.alleghenycounty.us/PAVClient/obpa/obpa_app.js"); t = b.decode("utf-8", "replace")
for pat in [r"keywordResponses", r"KeywordID|KeywordId", r"toRequest\(|toJSON"]:
    for m in list(re.finditer(pat, t))[:4]:
        print(f"[{pat}]", t[max(0, m.start()-300):m.end()+300].replace("\n", " ")); print("---")
def show(label, body):
    st, ct, _, b = req(API + "/CustomQuery/KeywordSearch", body)
    print(label, st, len(b), b[:200] if st != 200 else "")
    if st == 200:
        d = json.loads(b); cols = [c.get("Heading") or c.get("Name") for c in d.get("DisplayColumns") or []]
        print("  columns:", json.dumps(d.get("DisplayColumns"))[:800]); print("  n:", len(d.get("Data", [])), "trunc", d.get("Truncated"))
        for x in d.get("Data", [])[:8]:
            vals = [v.get("Value") if isinstance(v, dict) else v for v in (x.get("DisplayColumnValues") or [])]
            print("   ", x.get("ID"), "|", x.get("Name"), "|", x.get("DisplayType"), "|", vals)
        return d
for fmt in [lambda v: [{"ID": "2298", "Value": v}], lambda v: [{"KeywordID": 2298, "Value": v}],
            lambda v: [{"ID": 2298, "Value": v, "Operator": 0}]]:
    d = show("case 282938 fmt", {"QueryID": 139, "Keywords": fmt("282938"), "QueryLimit": 0})
    if d and d.get("Data"): break
show("case padded", {"QueryID": 139, "Keywords": [{"ID": "2298", "Value": "0000282938"}], "QueryLimit": 0})
show("case wildcard 28293*", {"QueryID": 139, "Keywords": [{"ID": "2298", "Value": "28293*"}], "QueryLimit": 0})
show("case range >=283800", {"QueryID": 139, "Keywords": [{"ID": "2298", "Value": "283800", "Operator": 3}], "QueryLimit": 0})
# WPRDC
st, ct, _, b = req("https://data.wprdc.org/api/3/action/package_search?q=assessment%20appeals&rows=5")
if st == 200:
    for p in json.loads(b)["result"]["results"]:
        print("WPRDC", p["title"], p["name"], p["metadata_modified"][:10])
        for r in p["resources"]:
            print("   ", r["name"][:70], r["id"], r.get("datastore_active"), r.get("last_modified"), r.get("format"))
            if r.get("datastore_active"):
                st2, _, _, b2 = req(f"https://data.wprdc.org/api/3/action/datastore_search?resource_id={r['id']}&limit=3&sort=_id%20desc")
                if st2 == 200:
                    res = json.loads(b2)["result"]; print("     fields:", [f["id"] for f in res["fields"]]); print("     total:", res.get("total"))
                    for rec in res["records"]: print("     ", {k: v for k, v in rec.items() if not re.search("name|owner", k, re.I)})
                st3, _, _, b3 = req(f"https://data.wprdc.org/api/3/action/datastore_search?resource_id={r['id']}&q=282938&limit=3")
                print("     q=282938:", b3[:600] if st3 == 200 else st3)
else:
    print("WPRDC", st, b[:300])
