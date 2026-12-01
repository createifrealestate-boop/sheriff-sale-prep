"""One-off: save a few Coldwell Banker pages (search + detail) to analysis/broker_samples/ so the parser in
scripts/broker_cb.py can be written against the real HTML. Runs in GitHub Actions (the Claude workspace can't reach it)."""
import re, time, urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "analysis" / "broker_samples"
OUT.mkdir(parents=True, exist_ok=True)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
BASE = "https://www.coldwellbankerhomes.com"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.status, r.read().decode("utf-8", "replace")


pages = [f"{BASE}/pa/15212/?sortId=1", f"{BASE}/pa/15212/p_2/?sortId=1", f"{BASE}/pa/15132/?sortId=1"]
links = []
for i, u in enumerate(pages):
    s, h = get(u)
    (OUT / f"search_{i}.html").write_text(h)
    print(u, s, len(h))
    links += re.findall(r'href="([^"]*/pid_\d+/)"', h)
    time.sleep(3)
seen = []
for l in links:
    if l not in seen:
        seen.append(l)
for i, l in enumerate(seen[:6]):
    u = l if l.startswith("http") else BASE + l
    s, h = get(u)
    (OUT / f"detail_{i}.html").write_text(h)
    print(u, s, len(h))
    time.sleep(3)
