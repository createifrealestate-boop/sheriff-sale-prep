"""One-off probe (Dec 23), round 7: the portal's normal search (case number and parcel, both required, as its own
form asks) for one known appeal, and how a listed document downloads."""
import json, time, urllib.request, urllib.error, urllib.parse
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
API = "https://documents.alleghenycounty.us/PAVNextGen/api"
ASSESS = "9a1c60bd-f9f7-4aba-aeb7-af8c3aaa44e5"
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
sql = (f"SELECT \"PARID\",\"MUNIDESC\" FROM \"{ASSESS}\" WHERE \"PROPERTYHOUSENUM\"='76' "
       f"AND \"PROPERTYADDRESS\" LIKE '%SELDOM SEEN%'")
st, _, _, b = req("https://data.wprdc.org/api/3/action/datastore_search_sql?sql=" + urllib.parse.quote(sql))
recs = json.loads(b)["result"]["records"] if st == 200 else []
print("parcel lookup", st, recs[:5])
for r in recs[:3]:
    pid = r["PARID"]
    st, ct, _, b = req(API + "/CustomQuery/KeywordSearch", {"QueryID": 139, "QueryLimit": 0,
                       "Keywords": [{"ID": 2298, "Value": "282938"}, {"ID": 191, "Value": pid}]})
    print("search", pid, st, b[:300] if st != 200 else "")
    if st != 200: continue
    d = json.loads(b)
    print("  columns:", json.dumps(d.get("DisplayColumns"))[:600], "n:", len(d.get("Data", [])))
    for x in d.get("Data", [])[:10]:
        print("   ", x.get("ID"), "|", x.get("Name"), "|", x.get("DisplayType"), "|",
              [v.get("Value") if isinstance(v, dict) else v for v in (x.get("DisplayColumnValues") or [])])
    if d.get("Data"):
        did = d["Data"][0]["ID"]
        st, ct, hd, b = req(f"{API}/Document/{urllib.parse.quote(str(did), safe='')}/", {}, accept="*/*")
        print("DOC POST", st, ct, len(b), b[:300])
        st, ct, hd, b = req(f"{API}/Document/{urllib.parse.quote(str(did), safe='')}/", None, accept="*/*")
        print("DOC GET", st, ct, len(b), b[:80])
        break
