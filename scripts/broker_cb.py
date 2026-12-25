"""Broker listing history from Coldwell Banker (coldwellbankerhomes.com, West Penn MLS) for On-Market listings.

Zillow (our listing source) shows only today's price. The broker page shows the MLS history: when it was listed and
at what price, every price cut, and whether it went pending. Runs in GitHub Actions after scripts/onmarket_update.py
(this workspace can't reach the site). Polite: one request every ~3 seconds, stops at the first 403/429, and every
page result is kept in state/onmarket/broker.json so nothing is fetched twice without a reason.

Which listings get a fetch, in this order:
  1. never looked up (new listings; the backfill works through the old ones within the time budget), and
     listings that left the market in the last 60 days before we ever looked them up
  2. gone since the last look (read once more: pending, sold or withdrawn)
  3. list price changed on Zillow since the last look
  4. active and read before 2026-12-02 (page description not kept yet; one-time re-read), then
     active and last looked at 30+ days ago
Finding the page: the ZIP's search pages sorted by price, low first (/pa/<zip>/p_<n>/?sortId=1, 24 a page), are read
until the prices pass the listing's; the result whose house number and street (or house number and spot on the
map) match is the one. Search pages are kept for the run, so listings in one ZIP share them.

State: state/onmarket/broker.json {zpid: {...}} (see parse_detail and fields()). After fetching, the broker fields
are written into state/onmarket/listings.json and crm.json so this run's CRM push carries them.

Usage: python3 scripts/broker_cb.py [--minutes 15] [--only-new]
"""
import datetime as dt, html as H, json, math, random, re, sys, time, urllib.error, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from county import split_line1, _SUFX  # noqa: E402
import market  # noqa: E402
import motivation  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ST = market.STATE_DIR
FILE = ST / "broker.json"
BASE = "https://www.coldwellbankerhomes.com"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
PAUSE = 3.0
REFRESH_DAYS = 30
NOT_FOUND_RETRY_DAYS = 14
GONE_LOOKUP_DAYS = 60
MAX_PAGES = 15


def load():
    return json.load(open(FILE)) if FILE.exists() else {}


# ------------------------------------------------------------------ parsing (pure, tested on analysis/broker_samples)
def _lds(h):
    out = []
    for m in re.finditer(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', h, re.S):
        try:
            out.append(json.loads(m.group(1)))
        except ValueError:
            pass
    return out


def parse_search(h):
    """Search page -> [{pid, url, line1, city, zip, price, lat, lng}], and whether there is a next page."""
    items = []
    for ld in _lds(h):
        for g in ld.get("@graph") or []:
            for it in ((g.get("mainEntity") or {}).get("itemListElement") or []):
                me = it.get("mainEntity") or {}
                a, geo = me.get("address") or {}, me.get("geo") or {}
                items.append({"pid": str(it.get("@id") or ""), "url": it.get("url"), "line1": a.get("streetAddress"),
                              "city": a.get("addressLocality"), "zip": str(a.get("postalCode") or "")[:5],
                              "price": (it.get("offers") or {}).get("price"), "lat": geo.get("latitude"), "lng": geo.get("longitude")})
    return items, bool(re.search(r'<link rel="next"', h))


def _date(s):
    m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{4})", s or "")
    return dt.date(int(m.group(3)), int(m.group(1)), int(m.group(2))).isoformat() if m else None


def _money(s):
    s = re.sub(r"[^\d.]", "", s or "")
    return float(s) if s else None


def parse_detail(h):
    """Detail page -> MLS #, status, listed date and price for this listing run, every MLS event, photos."""
    out = {"mls": None, "status": None, "list_price": None, "date_posted": None, "photos": 0, "photo_urls": [], "history": [],
           "description": None}
    for ld in _lds(h):
        for g in ld.get("@graph") or []:
            t = g.get("@type")
            if isinstance(t, list) and "RealEstateListing" in t:
                imgs = g.get("image") or []
                out.update(photos=len(imgs), photo_urls=imgs[:60], date_posted=(g.get("datePosted") or "")[:10] or None,
                           list_price=(g.get("offers") or {}).get("price"))
                desc = H.unescape(g.get("description") or "")
                desc = re.sub(r"^Discover the property .*? for sale\.\s*", "", desc).strip()  # site boilerplate
                out["description"] = desc[:4000] or None
    m = re.search(r"MLS ID:\s*(?:<[^>]+>\s*)*(\d+)", h) or re.search(r"MLS#\s*(\d+)", h)
    out["mls"] = m.group(1) if m else None
    m = re.search(r'property-status-indicator-text">([^<]*)<', h)
    out["status"] = H.unescape(m.group(1)).replace("\xa0", " ").strip() if m else "Active"
    rows = re.findall(r'price-history-data-date">([^<]*)</div>\s*<div class="price-history-data price-history-data-details">([^<]*)</div>\s*'
                      r'<div class="price-history-data price-history-data-price">([^<]*)</div>\s*'
                      r'<div class="price-history-data price-history-data-change">([^<]*)</div>\s*'
                      r'<div class="price-history-data price-history-data-source">([^<]*)</div>', h)
    hist = [{"date": _date(d), "event": H.unescape(e).strip(), "price": _money(p), "source": H.unescape(s).strip()} for d, e, p, _c, s in rows]
    hist = sorted([x for x in hist if x["date"]], key=lambda x: x["date"])
    out["history"] = hist
    mls = [x for x in hist if x["source"].upper() == "MLS"]
    starts = [i for i, x in enumerate(mls) if x["event"].lower() in ("listed", "relisted")]
    run = mls[starts[-1]:] if starts else mls
    first = run[0] if run else None
    out["list_date"] = (first or {}).get("date") or out["date_posted"]
    out["original_price"] = (first or {}).get("price") or out["list_price"]
    out["price_cuts"] = sum(1 for x in run if "reduc" in x["event"].lower())
    out["prior_listings"] = max(0, len(starts) - 1)
    ev = [x["event"].lower() for x in run]
    out["went_pending"] = any(("pending" in e or "contingent" in e or "under contract" in e) for e in ev) or "pending" in out["status"].lower()
    out["back_on_market"] = any("back on market" in e for e in ev)
    ls = motivation.last_sale(hist, dt.date.fromisoformat(out["list_date"]) if out["list_date"] else None)
    out["last_sale_date"], out["last_sale_price"] = (ls["date"], ls.get("price")) if ls else (None, None)
    return out


# ------------------------------------------------------------------ matching
def _street_base(line1):
    hn, st = split_line1(line1)
    return hn, _SUFX.sub("", st or "")


def _meters(a, b, c, d):
    if None in (a, b, c, d):
        return 9e9
    return math.hypot((a - c) * 111000, (b - d) * 111000 * math.cos(math.radians(a)))


def match(r, items):
    hn, base = _street_base(r.get("line1"))
    if not hn:
        return None
    same = [it for it in items if _street_base(it.get("line1"))[0] == hn]
    for it in same:
        if _street_base(it["line1"])[1] == base:
            return it
    near = [it for it in same if _meters(r.get("lat"), r.get("lng"), it.get("lat"), it.get("lng")) < 80]
    return near[0] if len(near) == 1 else None


# ------------------------------------------------------------------ fetching
class Blocked(Exception):
    pass


class Fetcher:
    def __init__(self, deadline):
        self.deadline, self.last, self.n, self.search = deadline, 0.0, 0, {}

    def get(self, url):
        if time.time() > self.deadline:
            raise TimeoutError
        wait = self.last + PAUSE + random.random() - time.time()
        if wait > 0:
            time.sleep(wait)
        self.last = time.time()
        self.n += 1
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html", "Accept-Language": "en-US"})
        # A slow answer raises socket timeouts, which Python spells TimeoutError, the same name the callers use for their
        # own time budget: wait and retry twice, then stop the run as Blocked so it isn't mistaken for "budget used".
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return resp.geturl(), resp.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code in (403, 429):
                    raise Blocked(f"HTTP {e.code} on {url}")
                if e.code in (404, 410):
                    return None, None
                if e.code >= 500 and attempt < 2:
                    time.sleep(30 * (attempt + 1))
                    continue
                raise
            except (TimeoutError, urllib.error.URLError, ConnectionError) as e:
                if attempt < 2:
                    time.sleep(30 * (attempt + 1))
                    continue
                raise Blocked(f"no answer after 3 tries ({type(e).__name__}) on {url}")

    def search_page(self, zip5, n):
        key = (zip5, n)
        if key not in self.search:
            url = f"{BASE}/{market.M['broker_state']}/{zip5}/" + (f"p_{n}/" if n > 1 else "") + "?sortId=1"
            _, h = self.get(url)
            self.search[key] = parse_search(h) if h else ([], False)
        return self.search[key]

    def find(self, r):
        """Broker page URL for a listing via its ZIP's price-sorted search pages, or None."""
        z, price = str(r.get("zip") or "").zfill(5), r.get("price") or 0
        for n in range(1, MAX_PAGES + 1):
            items, more = self.search_page(z, n)
            hit = match(r, items)
            if hit:
                return hit["url"]
            prices = [it["price"] for it in items if it.get("price")]
            if not more or not items or (prices and min(prices) > price * 1.15):
                return None
        return None


def todo(L, B, today, only_new=False):
    out = []
    for z, r in L.items():
        b = B.get(z)
        if r.get("home_type") not in ("singleFamily", "multiFamily") or not r.get("line1") or not r.get("zip"):
            continue
        if b is None:
            if r.get("status") == "active":
                out.append((0, z))
            elif r.get("gone_date") and (today - dt.date.fromisoformat(r["gone_date"])).days <= GONE_LOOKUP_DAYS:
                out.append((1, z))  # left before we ever looked it up: read once (pending vs withdrawn)
            continue
        if only_new:
            continue
        last = dt.date.fromisoformat(b["checked"])
        if not b.get("url"):
            if r.get("status") == "active" and (today - last).days >= NOT_FOUND_RETRY_DAYS:
                out.append((4, z))
        elif r.get("status") == "gone" and not b.get("checked_gone"):
            out.append((1, z))
        elif r.get("status") == "active" and r.get("price") != b.get("zillow_price"):
            out.append((2, z))
        elif r.get("status") == "active" and "description" not in (b.get("detail") or {"description": 1}):
            out.append((3, z))  # read before 2026-12-02, when the description was not kept yet
        elif r.get("status") == "active" and (today - last).days >= REFRESH_DAYS:
            out.append((3.5, z))
    # newest listings first within a group, so a daily run always covers what came in today
    return [z for _, z in sorted(out, key=lambda t: (t[0], -(int(dt.date.fromisoformat(L[t[1]].get("first_seen") or "2000-01-01").toordinal()))))]


def fields(b):
    """Broker fields stored on a listing (MarketListing broker_*)."""
    if not b:
        return {}
    d = b.get("detail") or {}
    return {"broker_url": b.get("url"), "broker_checked": b.get("checked"), "broker_mls": d.get("mls"), "broker_status": d.get("status"),
            "broker_list_date": d.get("list_date"), "broker_original_price": d.get("original_price"), "broker_price_cuts": d.get("price_cuts"),
            "broker_prior_listings": d.get("prior_listings"), "broker_went_pending": d.get("went_pending"),
            "broker_photos": d.get("photos"), "broker_photo_urls": (d.get("photo_urls") or [])[:40],
            "broker_history": [x for x in (d.get("history") or []) if x.get("source", "").upper() == "MLS"][-30:],
            "broker_note": b.get("note"), "broker_remarks": d.get("description"),
            "broker_last_sale_date": d.get("last_sale_date"), "broker_last_sale_price": d.get("last_sale_price")}


def add_motivation(r, b, today):
    """Motivation score for an active listing, from its fields and the broker page's full history and description."""
    if r.get("status") != "active":
        return {}
    d = (b or {}).get("detail") or {}
    return motivation.score(r, today, history=d.get("history"), description=d.get("description"))


def main():
    mins = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 15
    only_new = "--only-new" in sys.argv
    today = dt.date.today()
    state = json.load(open(ST / "listings.json"))
    L, B = state["listings"], load()
    queue = todo(L, B, today, only_new)
    F = Fetcher(time.time() + mins * 60)
    done = found = 0
    stop = None
    try:
        for z in queue:
            r = L[z]
            b = dict(B.get(z) or {})
            url = b.get("url") or F.find(r)
            b.update(checked=today.isoformat(), zillow_price=r.get("price"))
            if not url:
                b.update(url=None, note="not found on Coldwell Banker")
            else:
                final, h = F.get(url)
                if h is None:
                    b.update(note="the broker page is gone (listing removed)")
                    if b.get("detail"):
                        b["detail"]["status"] = "Removed"
                else:
                    b.update(url=final or url, detail=parse_detail(h), note=None)
                    found += 1
                if r.get("status") == "gone":
                    b["checked_gone"] = today.isoformat()
            B[z] = b
            done += 1
    except TimeoutError:
        stop = "time budget used"
    except Blocked as e:
        stop = f"stopped: {e}"
        print(f"::warning::Coldwell Banker {e}; stopping until the next run")
    json.dump(B, open(FILE, "w"), indent=0, sort_keys=True)
    # carry the broker fields into this run's listings and CRM payload
    for z, r in L.items():
        r.update(fields(B.get(z)))
        r.update(add_motivation(r, B.get(z), today))
    json.dump(state, open(ST / "listings.json", "w"), indent=0, default=str)
    crm = ST / "crm.json"
    if crm.exists():
        P = json.load(open(crm))
        for p in P["listings"]:
            r = L.get(str(p["zpid"])) or {}
            p.update({k: v for k, v in fields(B.get(str(p["zpid"]))).items() if v is not None})
            p.update({k: v for k, v in r.items() if k.startswith("motivation_")})
        json.dump(P, open(crm, "w"), indent=0, default=str)
    print(json.dumps({"queue": len(queue), "looked_up": done, "found": found, "requests": F.n, "left": len(queue) - done,
                      "stop": stop or "done"}))


if __name__ == "__main__":
    main()
