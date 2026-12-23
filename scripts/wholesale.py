"""Wholesale deals: fold the facts a Claude run read out of the createifdeals@gmail.com inbox into our wholesale deal
list, score them with the On-Market code (county ARV v2, rent, tax, rehab, flip/BRRRR, max offer) and write the CRM
payload. Runs in GitHub Actions (.github/workflows/wholesale.yml). Spec: Claude project doc claude/wholesale-spec.md.

LLM reads, code computes: the Claude run (scripts/WHOLESALE_RUN.md) only writes facts, one file per run, to
state/wholesale/inbox/*.json. Everything below is plain code.

State (state/wholesale/):
  inbox/*.json   facts per email, written by the Claude run (kept; small)
  deals.json     every deal ever seen, gone ones kept for good: {meta, deals: {key: {...}}}
  crm.json       payload for the CRM (MarketListing rows with source "wholesale"; scripts/push_onmarket.py --scope wholesale)
  pushed.json    hashes of what the CRM already has
  alert_email.json  strong deals not alerted before (our max offer >= 90% of asking)

A deal's key (= its MarketListing zpid): "ws:<house number street>|<zip>" when the address is known, else
"ws:<wholesaler>:<zip>:<beds>:<year built>" (New Western and InvestorLift send no street address). An address typed
on the CRM page ("Add address", MarketListing.ws_address_fix, read through the CRM function wholesaleAddressFixes)
is used for scoring; the key never changes.

Usage: python3 scripts/wholesale.py [--no-crm]   (--no-crm: don't read address fixes from the CRM, for local tests)
"""
import datetime as dt, glob, json, os, re, subprocess, sys, tempfile, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from onmarket_update import score_listing, risky_penalty, CFG  # noqa: E402
from county import County, split_line1  # noqa: E402
from rehab_level import wholesale_words  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ST = ROOT / "state" / "wholesale"
TODAY = dt.date.today()
W = CFG.get("wholesale") or {}
STALE_DAYS = W.get("stale_days", 21)
ALERT_PCT = W.get("alert_max_offer_pct_of_asking", 0.9)
# Deals in the other markets are scored with that city's own records (scripts/wholesale_city.py), when the workflow has
# restored them. City of Milwaukee ZIPs start 532; St. Joseph County IN ZIPs are 465xx-466xx.
CITY_CACHE = {"milwaukee": ROOT / "cache_milwaukee" / "county.pkl.gz", "southbend": ROOT / "cache_southbend" / "county.pkl.gz"}


def ws_city(state, zip5):
    st_ = str(state or "").upper()
    if st_ in ("WI", "WISCONSIN") and zip5.startswith("532"):
        return "milwaukee"
    if st_ in ("IN", "INDIANA") and zip5[:3] in ("465", "466"):
        return "southbend"
    return None


def score_city(city, items):
    """{key: score fields} for [(key, listing)] in one city, or {} if its records aren't here or the run fails."""
    if not items or not CITY_CACHE[city].exists():
        return {}
    with tempfile.TemporaryDirectory() as td:
        i, o = Path(td) / "in.json", Path(td) / "out.json"
        json.dump(items, open(i, "w"), default=str)
        env = {**os.environ, "MARKET": city, "COUNTY_CACHE": str(CITY_CACHE[city])}
        r = subprocess.run([sys.executable, str(ROOT / "scripts" / "wholesale_city.py"), str(i), str(o)], env=env,
                           capture_output=True, text=True)
        print(r.stdout.strip(), r.stderr.strip()[-500:])
        return json.load(open(o)) if r.returncode == 0 and o.exists() else {}


FIX_URL = os.environ.get("CRM_WS_FIX_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/wholesaleAddressFixes"
GONE_STATUSES = {"under_contract", "sold"}
FACTS = ["address", "city", "state", "zip", "county", "beds", "baths", "sqft", "year_built", "units", "occupancy", "access",
         "description", "deal_name", "package", "condition_words"]


def load(p, default):
    return json.load(open(p)) if Path(p).exists() else default


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")


def norm_line1(a):
    hn, street = split_line1(a or "")
    return f"{hn} {street}".strip() if hn else None


def deal_key(d, wholesaler):
    z = str(d.get("zip") or "")[:5]
    n = norm_line1(d.get("address"))
    if n:
        return f"ws:{n}|{z}"
    yr = d.get("year_built") or "x"
    beds = d.get("beds") if d.get("beds") is not None else "x"
    return f"ws:{slug(wholesaler)}:{z or slug(d.get('city'))}:{beds}:{yr}"


def num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def same_house(D, d):
    """A deal sent without an address that matches one we already have with an address (same ZIP, beds and baths,
    price within 5%): the same house from another wholesaler (InvestorLift often re-sends other wholesalers' deals)."""
    z, beds, price = str(d.get("zip") or "")[:5], num(d.get("beds")), num(d.get("asking_price"))
    if not (z and beds and price):
        return None
    for k, r in D.items():
        if not k.startswith("ws:") or "|" not in k or str(r.get("zip") or "")[:5] != z or num(r.get("beds")) != beds:
            continue
        if d.get("baths") is not None and r.get("baths") is not None and num(r["baths"]) != num(d["baths"]):
            continue
        ps = [s["price"] for s in r["sources"] if s.get("price")]
        if ps and abs(ps[-1] - price) <= 0.05 * ps[-1]:
            return k
    return None


def merge(D, inbox_files, done):
    """Fold every not-yet-read email into D (deals by key). Returns the keys touched."""
    touched = set()
    for f in inbox_files:
        name = Path(f).name
        if name in done:
            continue
        run = json.load(open(f))
        for e in sorted(run.get("emails") or [], key=lambda e: e.get("date") or ""):
            if e.get("kind") == "not_deal":
                continue
            who = e.get("wholesaler") or e.get("sender") or "unknown"
            date = (e.get("date") or run.get("read_at") or TODAY.isoformat())[:10]
            for d in e.get("deals") or []:
                k = d.get("key_hint") or deal_key(d, who)
                if not norm_line1(d.get("address")):
                    k = same_house(D, d) or k
                r = D.setdefault(k, {"key": k, "first_seen": date, "sources": [], "status": "active"})
                for f2 in FACTS:  # newest email wins for facts it gives; blanks never erase
                    if d.get(f2) not in (None, "", []):
                        r[f2] = d[f2]
                src = {"wholesaler": who, "sender": e.get("sender"), "date": date, "subject": e.get("subject"),
                       "message_id": e.get("message_id"), "status": d.get("status") or "available",
                       "price": num(d.get("asking_price")), "price_type": d.get("price_type") or "asking",
                       "buy_now_price": num(d.get("buy_now_price")), "arv": num(d.get("wholesaler_arv")),
                       "rehab": num(d.get("wholesaler_rehab")), "rent": num(d.get("wholesaler_rent")),
                       "deadline": d.get("deadline"), "assignment_fee": num(d.get("assignment_fee")),
                       "deal_url": d.get("deal_url"), "comps_url": d.get("comps_url")}
                if any(s.get("message_id") == src["message_id"] and s["message_id"] for s in r["sources"]):
                    continue
                r["sources"].append(src)
                for lst in ("video_urls", "photo_urls"):
                    have = r.setdefault(lst, [])
                    have += [u for u in d.get(lst) or [] if u and u not in have]
                r["last_news"] = max(r.get("last_news") or date, date)
                touched.add(k)
        done.append(name)
    return touched


def current(r):
    """Latest word from each wholesaler -> price, status, deadline etc. for the deal as a whole."""
    by = {}
    for s in sorted(r["sources"], key=lambda s: s["date"]):
        prev = by.get(s["wholesaler"], {})
        by[s["wholesaler"]] = {**prev, **{k: v for k, v in s.items() if v not in (None, "")}}
    live = [s for s in by.values() if s.get("status") not in GONE_STATUSES]
    out = {"wholesalers": sorted(by), "by_wholesaler": by}
    if not live:
        last = max(by.values(), key=lambda s: s["date"])
        out.update({"status": "gone", "gone_reason": "sold" if last.get("status") == "sold" else "under contract",
                    "gone_date": last["date"]})
        live = list(by.values())
    else:
        out["status"] = "active"
    priced = [s for s in live if s.get("price")]
    best = min(priced, key=lambda s: s["price"]) if priced else (live[0] if live else {})
    out.update({"price": best.get("price"), "price_type": best.get("price_type"), "buy_now_price": best.get("buy_now_price"),
                "wholesaler": best.get("wholesaler"), "ws_arv": best.get("arv") or next((s.get("arv") for s in live if s.get("arv")), None),
                "ws_rehab": best.get("rehab"), "ws_rent": best.get("rent"), "deadline": best.get("deadline"),
                "assignment_fee": best.get("assignment_fee"), "deal_url": best.get("deal_url"), "comps_url": best.get("comps_url")})
    return out


def address_fixes(use_crm):
    if not use_crm or not os.environ.get("CRM_API_KEY"):
        return {}
    try:
        req = urllib.request.Request(FIX_URL, data=b"{}", method="POST",
                                     headers={"content-type": "application/json", "x-api-key": os.environ["CRM_API_KEY"]})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return {x["zpid"]: x for x in (json.loads(resp.read()).get("fixes") or [])}
    except Exception as ex:  # a CRM hiccup never stops the run
        print(f"::warning::could not read address fixes from the CRM: {ex}")
        return {}


def main():
    ST.mkdir(parents=True, exist_ok=True)
    state = load(ST / "deals.json", {"meta": {"read_files": []}, "deals": {}})
    D, meta = state["deals"], state["meta"]
    touched = merge(D, sorted(glob.glob(str(ST / "inbox" / "*.json"))), meta.setdefault("read_files", []))
    fixes = address_fixes("--no-crm" not in sys.argv)
    C = County()
    alg_zips = {p["zip"] for p in C.P.values() if p.get("zip")}
    rows, hits, city_items = [], [], {}
    for k, r in D.items():
        cur = current(r)
        fix = fixes.get(k) or {}
        line1 = fix.get("address") or r.get("address")
        zip5 = str(fix.get("zip") or r.get("zip") or "")[:5]
        county_word = str(r.get("county") or "").lower()
        out_county = bool(county_word and "allegheny" not in county_word) or (zip5 and zip5 not in alg_zips)
        city = ws_city(r.get("state"), zip5) if out_county else None
        needs_addr = not norm_line1(line1)
        stale = cur["status"] == "active" and (TODAY - dt.date.fromisoformat(r["last_news"])).days > STALE_DAYS
        row = {"zpid": k, "source": "wholesale", "status": cur["status"], "gone_reason": cur.get("gone_reason"),
               "gone_date": cur.get("gone_date"), "address": line1 or r.get("deal_name") or f"{r.get('city') or ''} deal",
               "city": r.get("city"), "zip": zip5, "beds": num(r.get("beds")), "baths": num(r.get("baths")),
               "sqft": num(r.get("sqft")), "year_built": num(r.get("year_built")), "units": num(r.get("units")),
               "list_price": cur["price"], "first_seen": r["first_seen"], "last_seen": r["last_news"],
               "dom_floor": 0, "dom_floor_date": r["first_seen"],
               "ws_wholesaler": cur["wholesaler"], "ws_wholesalers": cur["wholesalers"], "ws_deal_name": r.get("deal_name"),
               "ws_price_type": cur["price_type"], "ws_buy_now_price": cur["buy_now_price"], "ws_arv": cur["ws_arv"],
               "ws_rehab": cur["ws_rehab"], "ws_rent": cur["ws_rent"], "ws_deadline": cur["deadline"],
               "ws_assignment_fee": cur["assignment_fee"], "ws_deal_url": cur["deal_url"], "ws_comps_url": cur["comps_url"],
               "ws_access": r.get("access"), "ws_occupancy": r.get("occupancy"), "ws_description": r.get("description"),
               "ws_package": bool(r.get("package")), "ws_needs_address": needs_addr, "ws_out_of_county": bool(out_county),
               "ws_stale": stale, "ws_last_news": r["last_news"], "ws_county": r.get("county"),
               "ws_sources": [{k2: s.get(k2) for k2 in ("wholesaler", "date", "status", "price", "price_type", "arv", "subject", "deal_url")}
                              for s in r["sources"]][-30:],
               "ws_condition_words": r.get("condition_words") or [],
               "ws_rehab_per_sqft": round(cur["ws_rehab"] / num(r.get("sqft"))) if cur["ws_rehab"] and num(r.get("sqft")) else None,
               "ws_video_urls": r.get("video_urls") or [],  # links only; no video files are stored
               "broker_photo_urls": r.get("photo_urls") or [], "broker_remarks": r.get("description")}
        scorable = cur["status"] == "active" and cur["price"] and not needs_addr and not out_county and not r.get("package")
        if city and cur["status"] == "active" and cur["price"] and not needs_addr and not r.get("package") and CITY_CACHE[city].exists():
            lr = {"zpid": k, "line1": line1, "city": r.get("city"), "zip": zip5, "price": cur["price"], "beds": row["beds"],
                  "sqft": row["sqft"], "listing_words": wholesale_words(r.get("condition_words")), "words_from_email": True,
                  "parid": None}
            city_items.setdefault(city, []).append((k, lr))
            row["_city"] = city
        elif scorable:
            lr = {"zpid": k, "line1": line1, "city": r.get("city"), "zip": zip5, "price": cur["price"], "beds": row["beds"],
                  "sqft": row["sqft"], "listing_words": wholesale_words(r.get("condition_words")), "words_from_email": True,
                  "parid": r.get("parid") if not fix else None}
            sc = score_listing(lr, C, {}, offer_pct=1.0)
            if lr.get("parid"):
                r["parid"] = lr["parid"]
            lr.update(sc)
            sc.update(risky_penalty({**lr, "price": cur["price"]}))
            row.update({k2: v for k2, v in sc.items()})
            mx = max([v for v in (sc.get("mao_flip_30k"), sc.get("mao_brrrr_0k")) if v is not None] or [None]) \
                if sc.get("priority_score") is not None else None
            row["ws_max_offer"] = mx
            row["ws_max_offer_pct"] = round(mx / cur["price"], 3) if mx and cur["price"] else None
            strong = bool(mx and mx >= ALERT_PCT * cur["price"] and sc.get("county_arv_conf") in ("high", "medium"))
            row["ws_strong"] = strong
            if strong and r.get("alerted_price") != cur["price"]:
                hits.append(row)
                r["alerted_price"] = cur["price"]
        else:
            why = (f"a {city.title()} deal, but that city's records weren't loaded on this run" if city else
                   "an outside-county deal: our county ARV only covers Allegheny County" if out_county else
                   "no street address in the wholesaler's email: add it on the page and it is scored on the next run" if needs_addr else
                   "a package of several houses: score each house on its own" if r.get("package") else
                   "gone" if cur["status"] != "active" else "no asking price in the email")
            row.update({"priority_score": None, "needs_arv": True, "score_notes": f"Not scored: {why}."})
        rows.append(row if row.get("_city") else {k2: v for k2, v in row.items() if v is not None})
    for city, items in city_items.items():  # Milwaukee / South Bend deals, scored with that city's records
        got = score_city(city, items)
        for i, row in enumerate(rows):
            if row.get("_city") != city:
                continue
            sc = got.get(row["zpid"])
            if sc:
                row.update(sc)
                mx = max([v for v in (sc.get("mao_flip_30k"), sc.get("mao_brrrr_0k")) if v is not None] or [None]) \
                    if sc.get("priority_score") is not None else None
                row["ws_max_offer"] = mx
                row["ws_max_offer_pct"] = round(mx / row["list_price"], 3) if mx and row.get("list_price") else None
                row["ws_out_of_county"] = False
                row["score_notes"] = f"Scored with {city.title()} records. " + (row.get("score_notes") or "")
            else:
                row.update({"priority_score": None, "needs_arv": True, "score_notes": f"Not scored: {city.title()} scoring failed on this run."})
            row.pop("_city", None)
            rows[i] = {k2: v for k2, v in row.items() if v is not None}
    meta.update({"updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "county_data": C.built})
    json.dump(state, open(ST / "deals.json", "w"), indent=0, default=str)
    active = [x for x in rows if x["status"] == "active"]
    json.dump({"run": None, "listings": rows}, open(ST / "crm.json", "w"), indent=0, default=str)
    if hits:
        trs = "".join(
            f"<tr><td><b>{h.get('priority_score')}</b></td><td>{h['address']}, {h.get('city') or ''}</td><td>{h.get('ws_wholesaler')}</td>"
            f"<td>${h['list_price']:,.0f}</td><td>${h['ws_max_offer']:,.0f} ({h['ws_max_offer_pct']:.0%})</td>"
            f"<td>${(h.get('arv') or 0):,.0f} vs their ${(h.get('ws_arv') or 0):,.0f}</td><td>{h.get('ws_deadline') or ''}</td></tr>"
            for h in sorted(hits, key=lambda h: -(h.get("priority_score") or 0)))
        html = ("<div style=\"font-family:Arial,sans-serif;font-size:14px\"><h2>Wholesale: our max offer is at least "
                f"{ALERT_PCT:.0%} of asking</h2><table border=\"1\" cellpadding=\"4\" cellspacing=\"0\" style=\"border-collapse:collapse;font-size:13px\">"
                "<tr style=\"background:#001F3E;color:#fff\"><th>Score</th><th>Deal</th><th>From</th><th>Asking</th><th>Our max offer</th>"
                "<th>Our ARV vs theirs</th><th>Due</th></tr>" + trs + "</table>"
                "<p><a href=\"https://create-if-crm.base44.app/on-market?src=wholesale\">Open the Wholesale view</a></p></div>")
        json.dump({"subject": f"Wholesale: {len(hits)} strong deal{'s' if len(hits) != 1 else ''} ({TODAY:%b %-d})", "html": html,
                   "text": f"{len(hits)} wholesale deals where our max offer is at least {ALERT_PCT:.0%} of asking.", "attach": False,
                   "to": CFG["alerts"]["to"], "made_at": meta["updated_at"]}, open(ST / "alert_email.json", "w"), indent=1)
    print(json.dumps({"deals": len(rows), "active": len(active), "new_or_updated": len(touched),
                      "scored": sum(1 for x in active if x.get("priority_score") is not None),
                      "needs_address": sum(1 for x in active if x.get("ws_needs_address")),
                      "outside_county": sum(1 for x in active if x.get("ws_out_of_county")),
                      "strong_new": len(hits)}))


if __name__ == "__main__":
    main()
