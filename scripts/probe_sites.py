"""One-off probe (Dec 5): which listing sites answer an automated reader, what their robots.txt allows, and whether a
sold-listings page carries photo links. Polite: one request every 4 s, no retries, nothing stored but this log."""
import re, time, urllib.request, urllib.error, urllib.robotparser
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
SITES = {
    "realtor": ["https://www.realtor.com", "/realestateandhomes-search/15202/show-recently-sold"],
    "redfin": ["https://www.redfin.com", "/zipcode/15202/recently-sold"],
    "homes.com": ["https://www.homes.com", "/pittsburgh-pa/15202/sold/"],
    "trulia": ["https://www.trulia.com", "/sold/15202_zip/"],
    "zillow": ["https://www.zillow.com", "/pittsburgh-pa-15202/sold/"],
    "movoto": ["https://www.movoto.com", "/pittsburgh-pa/15202/sold/"],
    "estately": ["https://www.estately.com", "/PA/Pittsburgh/15202"],
    "remax": ["https://www.remax.com", "/homes-for-sale/pa/pittsburgh/zip/15202"],
    "bhhs": ["https://www.bhhs.com", "/pa/pittsburgh/15202"],
    "compass": ["https://www.compass.com", "/homes-for-sale/pittsburgh-pa-15202/"],
    "century21": ["https://www.century21.com", "/real-estate/pittsburgh-pa-15202/LZ15202/"],
    "kw": ["https://www.kw.com", "/search/location/15202"],
    "northwood": ["https://www.northwood.com", "/"],
    "piatt": ["https://www.piattsothebysrealty.com", "/"],
    "ziprealty/remine": ["https://www.coldwellbanker.com", "/pa/pittsburgh/15202/sold"],
}


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "en-US"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return type(e).__name__, ""


for name, (base, path) in SITES.items():
    rp = urllib.robotparser.RobotFileParser()
    st, robots = get(base + "/robots.txt")
    time.sleep(4)
    rp.parse(robots.splitlines())
    allowed = rp.can_fetch("*", base + path) if robots else None
    code, h = get(base + path) if allowed is not False else ("skipped (robots)", "")
    imgs = len(set(re.findall(r'https?://[^"\'\s>]+\.(?:jpg|jpeg|webp|png)', h, re.I)))
    title = (re.search(r"<title[^>]*>([^<]{0,90})", h, re.I) or [None, ""])[1].strip()
    print(f"{name:16s} robots={st} allows={allowed} page={code} bytes={len(h)} image_links={imgs} title={title!r}")
    time.sleep(4)
