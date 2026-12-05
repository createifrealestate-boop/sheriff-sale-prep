"""One-off probe 3 (Dec 5): robots.txt groups for RE/MAX and Estately; does RE/MAX keep sold detail pages + photos."""
import re, time, urllib.request, urllib.error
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
for base in ("https://www.remax.com", "https://www.estately.com"):
    _, _, t = get(base + "/robots.txt")
    print("=====", base, "robots.txt (user-agent + disallow lines):")
    for l in t.splitlines():
        if re.match(r"\s*(user-agent|disallow|allow|crawl-delay)", l, re.I): print("  ", l.strip())
# sold MLS numbers from our sweep (184 Superior Ave 1685415; 608 Evans Ave 1696847; 2218 Shady Ave 1698121; 3437 Sipe St 1780672)
tests = [("184-superior-ave-pittsburgh-pa-15202", "pittsburgh", "1685415"), ("3437-sipe-st-pittsburgh-pa-15212", "pittsburgh", "1780672"),
         ("608-evans-ave-mckeesport-pa-15132", "mckeesport", "1696847")]
for slug, city, mls in tests:
    for idpart in ("0", "1"):
        st, final, h = get(f"https://www.remax.com/pa/{city}/home-details/{slug}/{idpart}/M00000549/{mls}")
        imgs = sorted(set(re.findall(r'https://photos\.prod\.cirrussystem\.net/[^"\'\s\\]+\.jpe?g', h)))
        status = re.findall(r'"(?:listingStatus|status|propertyStatus)"\s*:\s*"([^"]+)"', h)[:3]
        print(f"remax {mls} id={idpart}: {st} -> {final[-80:]} imgs={len(imgs)} status={status} sold-words={len(re.findall(r'Sold on|Sold for|SOLD', h))} title={(re.search(r'<title[^>]*>([^<]{0,90})', h) or [0,''])[1]!r}")
        if st == 200: break
for slug in ("184-superior-ave-pittsburgh-pa-15202", "3437-sipe-st-pittsburgh-pa-15212"):
    st, final, h = get(f"https://www.estately.com/listings/info/{slug}")
    imgs = sorted(set(re.findall(r'https://images\.estately\.net/[^"\'\s]+?\.jpg', h)))
    print(f"estately {slug}: {st} {final[-70:]} imgs={len(imgs)} sold-words={len(re.findall(r'Sold', h))} title={(re.search(r'<title[^>]*>([^<]{0,90})', h) or [0,''])[1]!r}")
