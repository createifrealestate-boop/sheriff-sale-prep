"""One-off probe (Dec 23): can a GitHub runner reach the county's BPAAR hearing lists and its Document Portal
(where appeal evidence such as appraisals may be published)? Prints what it finds; saves nothing but probe output."""
import io, json, re, sys, time, urllib.request, urllib.error, urllib.parse, zipfile
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
OUT = "analysis/appeals/probe"
import os; os.makedirs(OUT, exist_ok=True)
def get(url, data=None, headers=None, pause=1.5):
    time.sleep(pause)
    h = {"User-Agent": BR, "Accept": "*/*"}; h.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()[:2000]
    except Exception as e:
        return type(e).__name__ + ":" + str(e)[:200], "", b""
BP = "https://www.alleghenycounty.us/Services/Property-Assessment-and-Real-Estate/Appeals/Board-of-Property-Assessments-and-Appeals-Review-BPAAR"
st, ct, b = get(BP)
html = b.decode("utf-8", "replace")
print("BPAAR page:", st, len(b))
open(f"{OUT}/bpaar.html", "w").write(html)
links = sorted(set(re.findall(r'href="([^"]+\.xlsx[^"]*)"', html, re.I)))
print("XLSX links:", json.dumps(links, indent=1))
for l in links:
    u = urllib.parse.urljoin(BP, l)
    st, ct, x = get(u)
    print("XLSX", u, st, ct, len(x))
    if st == 200:
        open(f"{OUT}/" + u.rsplit("/", 1)[-1], "wb").write(x)
        try:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(x), read_only=True)
            for ws in wb:
                rows = list(ws.iter_rows(values_only=True))
                print("  sheet", ws.title, len(rows))
                for r in rows[:6]: print("   ", r)
        except Exception as e:
            print("  parse error", e)
# Document Portal (Hyland OnBase Public Access)
D = "https://documents.alleghenycounty.us/PAVClient/PublicAccess/"
st, ct, b = get(D + "index.html")
idx = b.decode("utf-8", "replace")
print("Portal index:", st, len(b)); print(idx[:3000])
open(f"{OUT}/portal_index.html", "w").write(idx)
for s in sorted(set(re.findall(r'(?:src|href)="([^"]+)"', idx))):
    u = urllib.parse.urljoin(D, s)
    st, ct, js = get(u, pause=0.5)
    t = js.decode("utf-8", "replace")
    print("ASSET", u, st, len(js))
    name = re.sub(r"[^A-Za-z0-9._-]", "_", s)[-80:]
    open(f"{OUT}/asset_{name}", "w").write(t)
    for m in sorted(set(re.findall(r'["\'`](/?(?:api|PAVClient|PublicAccess|Services?|Handlers?)[^"\'`\s]{2,120})["\'`]', t, re.I)))[:80]:
        print("   path:", m)
    for m in sorted(set(re.findall(r'["\'`]([A-Za-z]*(?:Search|Query|Document|Keyword|Config)[A-Za-z]*\.(?:ashx|aspx|svc|json)[^"\'`]*)["\'`]', t)))[:40]:
        print("   endpoint:", m)
for p in ["config.json", "api/config", "../api/config", "../PublicAccessProvider/", "app.config.json", "assets/config.json"]:
    st, ct, b = get(urllib.parse.urljoin(D, p), pause=0.5)
    print("TRY", p, st, ct, b[:600])
