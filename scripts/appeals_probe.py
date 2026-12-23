"""One-off probe (Dec 23), round 2: hearing-list XLSX files directly, and the Document Portal's API."""
import io, json, re, time, urllib.request, urllib.error, urllib.parse, os
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
OUT = "analysis/appeals/probe"; os.makedirs(OUT, exist_ok=True)
def get(url, data=None, headers=None, pause=1.5):
    time.sleep(pause)
    h = {"User-Agent": BR, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9"}; h.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=60) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type", ""), e.read()[:3000]
    except Exception as e:
        return type(e).__name__ + ":" + str(e)[:200], "", b""
A = "https://www.alleghenycounty.us/files/assets/county/v/"
for u in [A + "2/government/property-assessments-and-real-estate/documents/bpaar/2026/week-of-dec142026-hearing-list.xlsx",
          A + "1/government/property-assessments-and-real-estate/documents/bpaar/2027/week-of-jan112027-hearing-list.xlsx",
          "https://www.alleghenycounty.us/Services/Property-Assessment-and-Real-Estate/Appeals/Board-of-Property-Assessments-and-Appeals-Review-BPAAR"]:
    st, ct, x = get(u)
    print("GET", u, st, ct, len(x))
    if st != 200: print("  body:", x[:600])
    elif u.endswith(".xlsx"):
        open(f"{OUT}/" + u.rsplit("/", 1)[-1], "wb").write(x)
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(x), read_only=True)
        for ws in wb:
            rows = list(ws.iter_rows(values_only=True)); print("  sheet", ws.title, len(rows))
            for r in rows[:8]: print("   ", r)
D = "https://documents.alleghenycounty.us/PAVClient/"
st, ct, b = get(D + "obpa/obpa_app.js"); t = b.decode("utf-8", "replace")
for pat in [r"api\.url", r"queryLimit", r"\$\.ajax", r"ajax\(", r"\.post\(", r"getJSON", r"url\s*:", r"\.json", r"Config"]:
    for m in list(re.finditer(pat, t))[:6]:
        print(f"[{pat}]", t[max(0, m.start()-250):m.end()+250].replace("\n", " "))
        print("---")
for p in ["obpa/config.json", "config/config.json", "obpa/obpa_config.js", "PublicAccess/config.json", "config.js", "obpa/config.js", "../PublicAccessProvider/api/Config", "Config"]:
    st, ct, b = get(urllib.parse.urljoin(D, p), pause=0.5)
    print("TRY", p, st, ct, b[:800] if st == 200 else "")
