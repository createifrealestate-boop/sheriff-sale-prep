"""One-off probe 2 (Dec 5): RE/MAX and Estately sold pages and photos. Polite, 4 s between requests."""
import re, time, urllib.request, urllib.error, urllib.robotparser, html as H
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
def get(url):
    time.sleep(4)
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.geturl(), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception as e:
        return type(e).__name__, url, ""
def robots(base):
    rp = urllib.robotparser.RobotFileParser(); _, _, t = get(base + "/robots.txt"); rp.parse(t.splitlines()); return rp, t
def show(label, url, rp):
    if rp and not rp.can_fetch("*", url):
        print(f"{label}: robots disallows {url}"); return ""
    st, final, h = get(url)
    imgs = sorted(set(re.findall(r'https?://[^"\'\s>\\]+\.(?:jpg|jpeg|webp)', h, re.I)))
    sold = len(re.findall(r'\bsold\b', h, re.I))
    print(f"{label}: {st} {final} bytes={len(h)} imgs={len(imgs)} 'sold' x{sold} title={(re.search(r'<title[^>]*>([^<]{0,100})', h) or [0,''])[1]!r}")
    for i in imgs[:3]: print("   img", i[:140])
    return h
rp, rt = robots("https://www.remax.com")
print("remax robots disallow lines:", [l for l in rt.splitlines() if l.lower().startswith("disallow")][:25])
h = show("remax zip", "https://www.remax.com/homes-for-sale/pa/pittsburgh/zip/15202", rp)
links = sorted(set(re.findall(r'href="(/[^"]*home-details/[^"]+)"', h)))[:3]
print("remax detail links:", links)
print("remax links with sold:", sorted(set(re.findall(r'href="(/[^"]*sold[^"]*)"', h, re.I)))[:10])
for g in ["/homes-for-sale/pa/pittsburgh/zip/15202?filters=%7B%22status%22%3A%5B%22Sold%22%5D%7D", "/sold-homes/pa/pittsburgh/zip/15202", "/homes-for-sale/pa/pittsburgh/zip/15202/sold"]:
    show("remax sold guess", "https://www.remax.com" + g, rp)
if links:
    d = show("remax detail", "https://www.remax.com" + links[0], rp)
rp2, rt2 = robots("https://www.estately.com")
print("estately robots disallow:", [l for l in rt2.splitlines() if l.lower().startswith("disallow")][:25])
e = show("estately pgh", "https://www.estately.com/PA/Pittsburgh", rp2)
print("estately listing links:", sorted(set(re.findall(r'href="(/listings/info/[^"]+)"', e)))[:3], sorted(set(re.findall(r'href="(/[^"]*sold[^"]*)"', e, re.I)))[:8])
