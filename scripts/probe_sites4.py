"""One-off probe 4 (Dec 5): (a) Internet Archive snapshots of our sold Coldwell Banker pages taken while for sale;
(b) Estately sold pages. Polite: 2-4 s between requests."""
import json, re, time, urllib.request, urllib.error, urllib.parse
UA = "create-if-research/1.0 (+https://github.com/createifrealestate-boop)"
BR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def get(url, ua=UA, pause=2):
    time.sleep(pause)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua}), timeout=40) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return type(e).__name__, ""
S = json.load(open("analysis/probe/sold_sample.json"))
hit = gal = 0
for s in S:
    st, t = get("https://archive.org/wayback/available?url=" + urllib.parse.quote(s["url"], safe=""))
    snap = (json.loads(t or "{}").get("archived_snapshots") or {}).get("closest") if st == 200 else None
    n = 0
    if snap:
        hit += 1
        st2, h = get(snap["url"], pause=3)
        n = len(set(re.findall(r'cbhomes\.com/p/\d+/\d+/[A-Za-z0-9]+/', h)))
        gal += n >= 5
    print(f"wayback {s['line1']}, {s['zip']}: {'snapshot ' + snap['timestamp'] if snap else 'none'} photos={n}")
print(f"WAYBACK: {hit} of {len(S)} sold pages archived; {gal} with 5+ photos")
for s in S[:6]:
    base = re.sub(r"[^a-z0-9]+", "-", f"{s['line1']} {s['city']} pa {s['zip']}".lower()).strip("-")
    st, h = get(f"https://www.estately.com/listings/info/{base}", ua=BR, pause=4)
    imgs = len(set(re.findall(r'images\.estately\.net/[^"\'\s]+?\.jpg', h)))
    print(f"estately {base}: {st} imgs={imgs} sold-words={len(re.findall(r'Sold', h))}")
