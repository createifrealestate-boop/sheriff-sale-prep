"""County-wide broker sweep (open-work items 3 and 11): every Allegheny County listing on Coldwell Banker, active and recently
sold, tracked over time. Feeds the acceptance model (how far below asking sellers actually sell).

scripts/broker_cb.py reads broker history only for our On-Market listings (Zillow buy box). This sweep covers the whole
county so we learn how the market behaves, not just our picks:
  - price cuts (dates and amounts, from each listing page's MLS history)
  - pending / contingent and back on market: the listing page does NOT record pending dates, so we keep our own
    status log from the search cards (one entry per change, dated by the run that saw it). Works from Dec 2 2026 on.
  - days on market (list date from the MLS history to sale, pending or today)
  - sold price and date (recent-sales pages, last 6 months by default; the daily runs keep adding sales from then on)

Each run:
  1. Active sweep: /pa/allegheny-county/p_<n>/?sortId=1 (24 a page, ~235 pages). Card status ("Sale Pending",
     "Contingent", ...) and price; changes go into the status log. A listing missing from a complete sweep and not
     sold is marked "Off market"; if it comes back it is logged as back on market.
  2. Sold sweep: /pa/allegheny-county/recent-sales/p_<n>/.
  3. Listing pages within the time budget, in this order: sold and not read since the sale; new; card price changed;
     went off market; read 30+ days ago. Parsed with broker_cb.parse_detail.
  Polite: broker_cb.Fetcher (one request every 3-4 s, stops at the first 403/429). Results are kept in the state file,
  so a page is only fetched again for a reason.

State: state/broker_sweep/listings.jsonl, one listing per line (sorted by pid, so git stores small diffs).
Photos: state/broker_sweep/photos.jsonl keeps each listing's richest gallery (up to 60, short form; photo_url() expands)
and description, for the comp tool. Listings with no photo record are read after everything else: pending, active, sold.
Outputs: state/broker_sweep/acceptance.csv (one row per sold listing) and summary.json / summary.md.
Other cities: MARKET=milwaukee (the city) or southbend (St. Joseph County) uses that entry's "sweep" in reference/markets.json:
its own site path and state folder (state/broker_sweep_milwaukee, state/broker_sweep_southbend), same files and rules.
Usage: python3 scripts/broker_sweep.py [--minutes 150] [--no-search]
       python3 scripts/broker_sweep.py --summary   (outputs only, no requests)
"""
import csv, datetime as dt, json, re, zlib, statistics as S, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402
from broker_cb import BASE, Blocked, Fetcher, parse_detail, parse_search, _lds  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SWEEP = market.M["sweep"]  # {"path": site path, "folder": state folder, "place": name for the reports}
DIR = ROOT / "state" / SWEEP["folder"]
FILE = DIR / "listings.jsonl"
PHOTOS = DIR / "photos.jsonl"   # pid -> gallery + description, for the comp tool (open-work 6)
MAX_PHOTOS = 60           # was 30 until Dec 25 2026: basements and backs often come last (scripts/photo_copies.py)
OLD_MAX_PHOTOS = 30
REFRESH_DAYS = 30
MAX_PAGES = 400
MIN_COVERAGE = 0.95  # share of the reported total a sweep must see before missing listings count as off market


# ------------------------------------------------------------------ state
def load():
    out = {}
    if FILE.exists():
        for line in open(FILE):
            if line.strip():
                r = json.loads(line)
                out[r["pid"]] = r
    return out


def save(L):
    DIR.mkdir(parents=True, exist_ok=True)
    with open(FILE, "w") as f:
        for pid in sorted(L, key=lambda p: int(p) if p.isdigit() else 0):
            f.write(json.dumps(L[pid], sort_keys=True, separators=(",", ":"), default=str) + "\n")


def load_photos():
    out = {}
    if PHOTOS.exists():
        for line in open(PHOTOS):
            if line.strip():
                r = json.loads(line)
                out[r["pid"]] = r
    return out


def save_photos(P):
    DIR.mkdir(parents=True, exist_ok=True)
    with open(PHOTOS, "w") as f:
        for pid in sorted(P, key=lambda p: int(p) if p.isdigit() else 0):
            f.write(json.dumps(P[pid], sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n")


def short_url(u):
    """https://m1.cbhomes.com/p/716/1761444/7c26FA0A8DE44Ff/full.webp -> m1/716/1761444/7c26FA0A8DE44Ff (photo_url() undoes it)."""
    m = re.match(r"https://([a-z0-9]+)\.cbhomes\.com/p/(\d+)/(\d+)/([A-Za-z0-9]+)/[a-z0-9]+\.webp$", u or "")
    return "/".join(m.groups()) if m else u


def photo_url(s, size="full"):
    """size: full (large), pdm23tp (medium), s23cc (thumbnail)."""
    if s.startswith("http"):
        return s
    host, a, mls, h = s.split("/")
    return f"https://{host}.cbhomes.com/p/{a}/{mls}/{h}/{size}.webp"


def keep_photos(P, pid, d, today, status):
    """Keep the richest gallery seen: Coldwell Banker shows the full gallery while a house is for sale and often
    only one photo once it has sold, so a later read never replaces a bigger gallery with a smaller one."""
    urls = [short_url(u) for u in (d.get("photo_urls") or []) if "not-available" not in u][:MAX_PHOTOS]
    old = P.get(pid)
    rec = old or {"pid": pid, "first_photo_read": today}
    rec["last_photo_read"], rec["photos_now"], rec["cap"] = today, len(urls), MAX_PHOTOS
    if not old or len(urls) > len(old.get("photos") or []):
        rec.update(photos=urls, photos_from_status=status, photos_date=today)
    if d.get("description") and (not old or not old.get("desc") or status != "Sold"):
        rec["desc"] = d["description"]
    if d.get("mls"):
        rec["mls"] = d["mls"]
    P[pid] = rec


# ------------------------------------------------------------------ parsing (pure; tested on saved pages)
def total_results(h):
    m = re.search(r"([\d,]+)\s+Results", h or "")
    return int(m.group(1).replace(",", "")) if m else None


def card_statuses(h):
    """pid -> status label on the search card ("Sale Pending", "Contingent", ...); no label = Active."""
    out = {}
    for chunk in (h or "").split("property-snapshot-psr-panel")[1:]:
        m = re.search(r"pid_(\d+)", chunk)
        if not m or m.group(1) in out:
            continue
        s = re.search(r'property-status-indicator-text"[^>]*>([^<]*)<', chunk)
        out[m.group(1)] = status_of(s.group(1) if s else "")
    return out


def status_of(label):
    """Card label -> status. Marketing labels ("Just Listed", "Price Reduced", "Open House") mean Active."""
    t = (label or "").replace("\xa0", " ").strip()
    return t if re.search(r"pending|contingent|contract|coming soon|sold", t, re.I) else "Active"


def card_extras(h):
    """pid -> {type, beds, baths, sold} from the JSON-LD list (parse_search keeps only address/price)."""
    out = {}
    for ld in _lds(h or ""):
        for g in ld.get("@graph") or []:
            for it in ((g.get("mainEntity") or {}).get("itemListElement") or []):
                me = it.get("mainEntity") or {}
                t = me.get("@type")
                out[str(it.get("@id") or "")] = {
                    "type": t[0] if isinstance(t, list) else t, "beds": me.get("numberOfBedrooms"),
                    "baths": me.get("numberOfBathroomsTotal"),
                    "sold": "SoldOut" in str((it.get("offers") or {}).get("availability") or "")}
    return out


def parse_page(h):
    items, more = parse_search(h)
    st, ex = card_statuses(h), card_extras(h)
    for it in items:
        it.update(ex.get(it["pid"], {}))
        it["status"] = "Sold" if it.get("sold") else st.get(it["pid"], "Active")
    return items, more


# ------------------------------------------------------------------ sweep
def log_status(r, status, price, today):
    log = r.setdefault("log", [])
    if not log or log[-1]["s"] != status or log[-1]["p"] != price:
        log.append({"d": today, "s": status, "p": price})


def sweep(F, L, kind, today):
    """Read every search page of one kind ("active" or "sold"); returns (pids seen, reported total, complete)."""
    seen, total = set(), None
    for n in range(1, MAX_PAGES + 1):
        path = f"/{SWEEP['path']}/" + ("recent-sales/" if kind == "sold" else "") + (f"p_{n}/" if n > 1 else "")
        _, h = F.get(BASE + path + ("" if kind == "sold" else "?sortId=1"))
        if not h:
            break
        if n == 1:
            total = total_results(h)
        items, more = parse_page(h)
        for it in items:
            pid = it["pid"]
            if not pid:
                continue
            seen.add(pid)
            r = L.setdefault(pid, {"pid": pid, "first_seen": today})
            for k in ("url", "line1", "city", "zip", "lat", "lng", "type", "beds", "baths"):
                if it.get(k) is not None:
                    r[k] = it[k]
            r["last_seen"] = today
            if kind == "sold" or it["status"] == "Sold":
                if r.get("sold_price") != it.get("price"):
                    r["sold_price"] = it.get("price")
                    r["sold_seen"] = today
                log_status(r, "Sold", it.get("price"), today)
            else:
                if r.get("log") and r["log"][-1]["s"] in ("Off market", "Sold") and r["log"][-1]["s"] != it["status"]:
                    r["relisted"] = today
                r["price"] = it.get("price")
                log_status(r, it["status"], it.get("price"), today)
        if not more or not items:
            break
    complete = bool(total) and len(seen) >= MIN_COVERAGE * total
    print(f"{kind}: {len(seen)} listings seen of {total} reported" + ("" if complete else " (incomplete)"))
    return seen, total, complete


def mark_off_market(L, active, sold, today):
    n = 0
    for pid, r in L.items():
        last = (r.get("log") or [{}])[-1].get("s")
        if pid not in active and pid not in sold and last not in (None, "Sold", "Off market"):
            log_status(r, "Off market", r.get("price"), today)
            r["off_market"] = today
            n += 1
    return n


PHOTO_ORDER = {"pending": 5, "active": 6, "sold": 7}


def photo_group(status):
    t = (status or "").lower()
    if t == "sold":
        return PHOTO_ORDER["sold"]
    if t == "off market":
        return None
    return PHOTO_ORDER["pending"] if re.search(r"pending|contingent|contract", t) else PHOTO_ORDER["active"]


def cut_short(rec):
    return bool(rec) and len(rec.get("photos") or []) == OLD_MAX_PHOTOS and (rec.get("cap") or OLD_MAX_PHOTOS) <= OLD_MAX_PHOTOS


def queue(L, today, P=None):
    t = dt.date.fromisoformat(today)
    out = []
    for pid, r in L.items():
        if not r.get("url"):
            continue
        d, last = r.get("detail"), r.get("detail_checked")
        s = (r.get("log") or [{}])[-1].get("s")
        if s == "Sold" and (not last or last < (r.get("sold_seen") or "")):
            out.append((0, pid))
        elif not d:
            out.append((1, pid))
        elif s not in ("Sold", "Off market") and r.get("price") != r.get("detail_price"):
            out.append((2, pid))
        elif s == "Off market" and last < (r.get("off_market") or ""):
            out.append((3, pid))
        elif s not in ("Sold", "Off market") and (t - dt.date.fromisoformat(last)).days >= REFRESH_DAYS:
            out.append((4, pid))
        elif SWEEP.get("facts") and "facts" not in d:
            out.append((4.5, pid))  # read before house details were kept
        elif P is not None and s not in ("Sold", "Off market") and 100000 <= (r.get("price") or 0) <= 400000 and cut_short(P.get(pid)):
            out.append((4.2, pid))  # gallery stopped at the old 30-photo limit: read once more for the rest
        elif P is not None and pid not in P and photo_group(s) is not None:
            out.append((photo_group(s), pid))  # photo backfill: pending first (they sell soonest), then active, then sold
    # Within a group, a fixed pseudo-random order (not newest first), so a partly read backlog is a fair sample:
    # newest-first read mostly quick, pricey sales on the first night (no sale over 90 days among 2,037).
    return [p for _, p in sorted(out, key=lambda x: (x[0], zlib.crc32(x[1].encode())))]


BED_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}
_BEDS = re.compile(r"\b(\d|one|two|three|four|five|six)[\s-]*(?:\(\d\)\s*)?(?:spacious |large |generous |nice |good[- ]sized? |big |true |full )?"
                   r"(?:bed(?:room)?s?|br|bdrms?|bds?)\b(?!\s*(?:on|up|down|upstairs|downstairs|unit|apartment|each|per))", re.I)


def beds_in_text(t):
    """Bedrooms from the description, only when it gives one number (tested Dec 23 2026: right on 92% of 7,423 Pittsburgh
    and 96% of 575 Milwaukee listings)."""
    v = {BED_WORDS.get(x.lower()) or int(x) for x in _BEDS.findall(t or "")} - {0, 9}
    return v.pop() if len(v) == 1 else None


def listing_facts(h, description=None):
    """House details off the listing page, for a city whose public records lack them (markets.json sweep.facts).
    South Bend's MLS feed puts nonsense in the bedroom field, so bedrooms come from the description only."""
    f = {}
    for ld in _lds(h or ""):
        for g in ld.get("@graph") or []:
            for o in (g, g.get("mainEntity"), g.get("itemOffered")):
                for x in (o.get("amenityFeature") or []) if isinstance(o, dict) else []:
                    if isinstance(x, dict) and x.get("name") and x["name"] not in f:  # the first value; later repeats are per-unit rows
                        f[x["name"]] = str(x.get("value") or "").strip()

    def n(k, lo, hi):
        m = re.search(r"\d[\d, ]*", f.get(k) or "")
        v = int(re.sub(r"\D", "", m.group(0))) if m else None
        return v if v is not None and lo <= v <= hi else None
    half = n("Half Bathrooms", 0, 9)
    if half is None:
        half = n("Partial Bathrooms", 0, 9)
    fb, tot = n("Full Bathrooms", 0, 12), n("Total Bathrooms", 0, 15)
    if half is None and fb is not None and tot is not None and tot >= fb:
        half = tot - fb
    gar = (f.get("Garage") or f.get("Attached garage") or "").lower()
    out = {"sqft": n("Finished Above Grnd", 300, 15000), "below": n("Finished Below Grnd", 1, 9000), "yr": n("Year Built", 1800, 2035),
           "fb": fb, "hb": half, "beds": beds_in_text(description), "style": (f.get("Architectural Style") or "")[:40] or None,
           "garage": 1 if gar.startswith("y") else None, "units": n("Units in Building", 1, 50)}
    return {k: v for k, v in out.items() if v is not None}


def slim(d):
    keep = ("mls", "status", "list_date", "original_price", "list_price", "price_cuts", "prior_listings", "went_pending",
            "back_on_market", "last_sale_date", "last_sale_price")
    out = {k: d.get(k) for k in keep}
    out["history"] = [{k: x[k] for k in ("date", "event", "price")} for x in (d.get("history") or [])
                      if x.get("source", "").upper() == "MLS"][-30:]
    return out


def read_details(F, L, today, P=None):
    q = queue(L, today, P)
    done = 0
    for pid in q:
        r = L[pid]
        final, h = F.get(r["url"])
        r["detail_checked"], r["detail_price"] = today, r.get("price")
        if h is None:
            r["page_gone"] = today
        else:
            r["url"] = final or r["url"]
            full = parse_detail(h)
            r["detail"] = slim(full)
            if SWEEP.get("facts"):
                r["detail"]["facts"] = listing_facts(h, full.get("description"))
            if P is not None:
                keep_photos(P, pid, full, today, (r.get("log") or [{}])[-1].get("s"))
        done += 1
    return len(q), done


# ------------------------------------------------------------------ derived facts and the acceptance data
def facts(r, today):
    d = r.get("detail") or {}
    hist = d.get("history") or []
    log = r.get("log") or []
    sold = next((x for x in reversed(hist) if x["event"].lower() == "sold"), None)
    sold_date = sold["date"] if sold else None
    sold_price = (sold or {}).get("price") or r.get("sold_price")
    starts = [i for i, x in enumerate(hist) if x["event"].lower() in ("listed", "relisted")]
    run = hist[starts[-1]:] if starts else hist
    asks = [x for x in run if x["event"].lower() != "sold" and x.get("price")]
    last_ask = asks[-1]["price"] if asks else None
    orig = d.get("original_price") or (asks[0]["price"] if asks else None)
    pend = next((x["d"] for x in log if "pending" in x["s"].lower() or "contingent" in x["s"].lower()
                 or "under contract" in x["s"].lower()), None)
    back = any(("pending" in a["s"].lower() or "contingent" in a["s"].lower()) and b["s"] == "Active"
               for a, b in zip(log, log[1:])) or bool(d.get("back_on_market"))
    end = sold_date or pend or today
    dom = (dt.date.fromisoformat(end) - dt.date.fromisoformat(d["list_date"])).days if d.get("list_date") else None
    return {"pid": r["pid"], "address": f"{r.get('line1')}, {r.get('city')} {r.get('zip')}", "zip": r.get("zip"),
            "type": r.get("type"), "beds": r.get("beds"), "status": (log[-1]["s"] if log else None),
            "list_date": d.get("list_date"), "original_price": orig, "last_ask": last_ask,
            "price_cuts": d.get("price_cuts"), "cut_pct": round(1 - last_ask / orig, 4) if orig and last_ask else None,
            "pending_seen": pend, "back_on_market": back, "days_on_market": dom,
            "sold_date": sold_date, "sold_price": sold_price,
            "sale_to_ask": round(sold_price / last_ask, 4) if sold_price and last_ask else None,
            "sale_to_original": round(sold_price / orig, 4) if sold_price and orig else None}


BANDS = [("under $50k", 0, 50e3), ("$50-100k", 50e3, 100e3), ("$100-200k", 100e3, 200e3), ("$200-350k", 200e3, 350e3),
         ("$350k+", 350e3, 1e12)]
DOMB = [("under 30 days", 0, 30), ("30-90 days", 30, 90), ("90-180 days", 90, 180), ("180+ days", 180, 1e9)]
HOUSES = {"House", "SingleFamilyResidence", "Residence", "Duplex", "Triplex", "Fourplex", "MultiFamilyResidence",
          "Townhouse", "TownHouse", "Apartment", "Condominium", None}


def stats(rows):
    v = [r["sale_to_ask"] for r in rows if r["sale_to_ask"] and 0.3 < r["sale_to_ask"] < 2]
    if not v:
        return {"n": 0}
    return {"n": len(v), "median_sale_to_ask": round(S.median(v), 3),
            **{f"share_at_least_{int(k * 100)}pct": round(sum(x >= k for x in v) / len(v), 3) for k in (1.0, 0.95, 0.9, 0.85, 0.8)}}


def summarize(L, today):
    F = [facts(r, today) for r in L.values()]
    sold = [f for f in F if f["status"] == "Sold" and f["sale_to_ask"] and f["type"] in HOUSES]
    active = [f for f in F if f["status"] and f["status"] not in ("Sold", "Off market")]
    out = {"date": today, "listings_tracked": len(F), "active": len(active),
           "active_pending": sum(1 for f in active if f["status"] != "Active"),
           "active_with_cuts": sum(1 for f in active if (f["price_cuts"] or 0) > 0),
           "active_read": sum(1 for f in active if f["list_date"]),
           "back_on_market_seen": sum(1 for f in F if f["back_on_market"]),
           "off_market": sum(1 for f in F if f["status"] == "Off market"),
           "sold_tracked": sum(1 for f in F if f["status"] == "Sold"), "sold_with_history": len(sold),
           "sold_all": stats(sold),
           "sold_by_price": {b: stats([f for f in sold if lo <= (f["last_ask"] or 0) < hi]) for b, lo, hi in BANDS},
           "sold_by_days": {b: stats([f for f in sold if f["days_on_market"] is not None and lo <= f["days_on_market"] < hi])
                            for b, lo, hi in DOMB},
           "sold_by_cuts": {k: stats([f for f in sold if fn(f["price_cuts"] or 0)])
                            for k, fn in (("no cuts", lambda c: c == 0), ("1 cut", lambda c: c == 1), ("2+ cuts", lambda c: c >= 2))}}
    DIR.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(DIR / "summary.json", "w"), indent=1)
    with open(DIR / "acceptance.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(F[0].keys()) if F else ["pid"])
        w.writeheader()
        for r in sorted((f for f in F if f["status"] == "Sold"), key=lambda f: f["sold_date"] or ""):
            w.writerow(r)
    open(DIR / "summary.md", "w").write(summary_md(out))
    return out


def summary_md(o):
    def tbl(title, d):
        rows = [f"| {k} | {v.get('n', 0)} | " + (" | ".join(f"{v[c]:.0%}" if v.get('n') else "–" for c in
                ("median_sale_to_ask", "share_at_least_100pct", "share_at_least_95pct", "share_at_least_90pct", "share_at_least_85pct")))
                + " |" for k, v in d.items()]
        return (f"\n### {title}\n| | Sales | Median sale ÷ asking | ≥100% | ≥95% | ≥90% | ≥85% |\n|---|---|---|---|---|---|---|\n"
                + "\n".join(rows) + "\n")
    return (f"# Broker sweep, {SWEEP['place']} (Coldwell Banker) — {o['date']}\n\n"
            f"- Listings tracked: {o['listings_tracked']:,}; active now {o['active']:,} (pending/contingent {o['active_pending']:,}, "
            f"with price cuts {o['active_with_cuts']:,} of {o['active_read']:,} read)\n"
            f"- Back on market after pending (seen so far): {o['back_on_market_seen']:,}; went off market unsold: {o['off_market']:,}\n"
            f"- Sold tracked: {o['sold_tracked']:,}; with full MLS history: {o['sold_with_history']:,}\n"
            "\n\"Asking\" is the last list price before the sale.\n"
            + tbl("All sales", {"all": o["sold_all"]}) + tbl("By asking price", o["sold_by_price"])
            + tbl("By days on market", o["sold_by_days"]) + tbl("By price cuts before the sale", o["sold_by_cuts"]))


# ------------------------------------------------------------------ main
def main():
    today = dt.date.today().isoformat()
    L = load()
    P = load_photos()
    if "--summary" in sys.argv:
        print(json.dumps(summarize(L, today)["sold_all"]))
        return
    mins = float(sys.argv[sys.argv.index("--minutes") + 1]) if "--minutes" in sys.argv else 150
    start = time.time()
    F = Fetcher(start + 10 * 3600)  # the search sweeps always finish (about 30 minutes)
    stop = None
    try:
        if "--no-search" not in sys.argv:
            act, _, ok_a = sweep(F, L, "active", today)
            sold, _, _ = sweep(F, L, "sold", today)
            if ok_a:
                print(f"off market today: {mark_off_market(L, act, sold, today)}")
            else:
                print("::warning::active sweep incomplete; no listing marked off market this run")
        F.deadline = start + mins * 60
        n, done = read_details(F, L, today, P)
        stop = f"{done} of {n} listing pages read"
    except TimeoutError:
        stop = "time budget used"
    except Blocked as e:
        stop = f"stopped: {e}"
        print(f"::warning::Coldwell Banker {e}; stopping until the next run")
    finally:
        save(L)
        save_photos(P)
        o = summarize(L, today)
    from collections import Counter
    left = queue(L, today, P)
    by = Counter()
    for pid in left:
        s_ = (L[pid].get("log") or [{}])[-1].get("s")
        by[("photos " + ("pending" if photo_group(s_) == 5 else "active" if photo_group(s_) == 6 else "sold")) if pid not in P and photo_group(s_) else "other"] += 1
    gal = [len(r.get("photos") or []) for r in P.values()]
    print(json.dumps({"photo_records": len(P), "with_5plus_photos": sum(g >= 5 for g in gal),
                      "one_photo_or_none": sum(g <= 1 for g in gal), "left_by_kind": dict(by)}))
    print(json.dumps({"requests": F.n, "stop": stop, "left_in_queue": len(left),
                      "tracked": o["listings_tracked"], "sold_with_history": o["sold_with_history"], "sold_all": o["sold_all"]}))


if __name__ == "__main__":
    main()
