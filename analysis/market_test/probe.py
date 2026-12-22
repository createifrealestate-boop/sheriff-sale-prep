"""Market test (Dec 22 2026): what do Milwaukee's and Indiana's public property files hold? Writes probe.txt."""
import csv, io, json, re, subprocess, sys
from pathlib import Path
OUT = Path(__file__).parent / "probe.txt"; o = open(OUT, "w")
def p(*a): print(*a); print(*a, file=o)
def get(u, m=120):
    r = subprocess.run(["curl", "-sSL", "-m", str(m), "-A", "Mozilla/5.0", "-w", "\n%{http_code}", u], capture_output=True)
    b = r.stdout.rsplit(b"\n", 1); return (b[1].decode() if len(b) > 1 else "err"), b[0], r.stderr.decode()[:200]
for ds in ["property-sales-data", "mprop", "parcel-outlines", "wibr", "neighborhoods"]:
    c, b, e = get(f"https://data.milwaukee.gov/api/3/action/package_show?id={ds}")
    p("==", ds, c, len(b), e)
    try:
        r = json.loads(b)["result"]
        p(r["title"], "| modified", r.get("metadata_modified"), "| license", r.get("license_title"))
        for x in r["resources"]:
            p("  ", x.get("name"), x.get("format"), x.get("last_modified") or x.get("created"), x.get("size"), x["url"])
    except Exception as ex: p("  parse", ex, b[:200])
c, b, e = get("https://data.milwaukee.gov/api/3/action/package_search?q=parcel&rows=20")
try:
    for r in json.loads(b)["result"]["results"]: p("search:", r["name"], [(x["format"], x["url"]) for x in r["resources"]][:3])
except Exception as ex: p("search", ex)
for u in ["https://www.stats.indiana.edu/topic/sdf.asp", "https://gateway.ifionline.org/public/download.aspx"]:
    c, b, e = get(u); t = b.decode("utf-8", "replace")
    p("==", u, c, len(t), e)
    for h in sorted(set(re.findall(r'(?:href|action|value)="([^"]+)"', t))):
        if re.search(r"sdf|zip|txt|joseph|real|download|sale", h, re.I) and len(h) < 250: p("  ", h)
o.close()
