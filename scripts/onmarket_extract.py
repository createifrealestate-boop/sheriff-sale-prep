"""Collect this Claude session's Zillow results into a file for the On-Market pipeline.

The Zillow connector is only reachable from a Claude session, and its results land in the session's transcript
(~/.claude/projects/*/*.jsonl). Rather than retyping hundreds of listings, this reads them back from there.

Every zillow_property_search call made after --since is parsed together with the filters it was called with
(the days-on-Zillow range tells how long each listing has been up; recentlySold searches mark sales). Every
get_rent_zestimate call after --since becomes a rent for the matching listing (by address, via
state/onmarket/rent_todo.json or the listings already known).

South Bend only: searches with a yearBuilt range are year lookups (scripts/SOUTHBEND_RUN.md), not listing searches. A house
found with yearBuilt min = max gets that year in "years"; scripts/house_details.py reads it.

Usage: python3 -I scripts/onmarket_extract.py --since 2026-11-20T20:00:00Z --kind daily|sweep [--out state/onmarket/raw]
  --kind sweep : a full pass over the buy box. Listings missing from a complete sweep are marked gone by the update.
  --complete   : with sweep, after any capped search was redone in narrower price bands.
Prints a summary, including any search that hit Zillow's 100-result cap (those need a narrower price band).
"""
import argparse, datetime as dt, glob, json, os, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKETS = {k: v for k, v in json.load(open(ROOT / "reference" / "markets.json")).items() if not k.startswith("_")}


def transcripts():
    files = glob.glob(os.path.expanduser("~/.claude/projects/*/*.jsonl"))
    return sorted(files, key=os.path.getmtime, reverse=True)[:3]


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict))


def lot_sqft(lot):
    if not lot or lot.get("size") is None:
        return None
    return round(lot["size"] * 43560) if (lot.get("sizeUnits") or "").lower().startswith("acre") else round(lot["size"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", required=True)
    ap.add_argument("--kind", choices=["daily", "sweep"], required=True)
    ap.add_argument("--complete", action="store_true",
                    help="sweep only: every capped search was re-run in narrower bands, so the sweep covers the whole buy box")
    ap.add_argument("--market", choices=list(MARKETS), default="pittsburgh", help="keep only this city's searches and rents")
    ap.add_argument("--out")
    a = ap.parse_args()
    MK = MARKETS[a.market]
    a.out = a.out or str(ROOT / "state" / MK["folder"] / "raw")
    since = a.since.replace("Z", "+00:00")
    uses, results = {}, {}
    for f in transcripts():
        for line in open(f, encoding="utf-8", errors="replace"):
            try:
                m = json.loads(line)
            except ValueError:
                continue
            ts = (m.get("timestamp") or "").replace("Z", "+00:00")
            c = (m.get("message") or {}).get("content")
            if not isinstance(c, list):
                continue
            for b in c:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and ts >= since and (
                        b.get("name", "").endswith("zillow_property_search") or b.get("name", "").endswith("get_rent_zestimate")):
                    uses[b["id"]] = (b["name"].rsplit("__", 1)[-1], b.get("input") or {}, ts)
                elif b.get("type") == "tool_result" and b.get("tool_use_id"):
                    txt = text_of(b.get("content"))
                    # Large results are not inlined: the harness saves them to a file and leaves its path here.
                    sm = re.search(r"(?:Output has been saved to|[Oo]utput saved to:)\s*(\S+?\.(?:txt|json))", txt)
                    if sm and os.path.isfile(sm.group(1)) and os.path.realpath(sm.group(1)).startswith(
                            (os.path.realpath(os.path.expanduser("~/.claude")), "/tmp/claude-tool-results/")):
                        txt = open(sm.group(1), encoding="utf-8", errors="replace").read()
                        if txt.lstrip().startswith("["):  # saved as the list of text blocks
                            try:
                                txt = text_of(json.loads(txt))
                            except ValueError:
                                pass
                    results[b["tool_use_id"]] = txt

    listings, searches, rents, capped, years = {}, [], {}, [], {}
    for uid, (name, inp, ts) in sorted(uses.items(), key=lambda kv: kv[1][2]):
        res = results.get(uid)
        if res is None:
            continue
        if name == "get_rent_zestimate":
            mm = re.search(r"Rent Zestimate for the given address: (.+?) is \$([\d,]+)", res)
            addr = inp.get("address", "")
            st = re.search(r",\s*([A-Z]{2})\b[ ,]*\d{0,5}\s*$", addr)
            if (st.group(1) if st else "PA") != MK["state"]:
                continue
            # No Rent Zestimate: Zillow often still quotes "around $X per month" from 3 nearby rentals.
            cm = None if mm else re.search(r"works out to around \$([\d,]+) per month", res)
            rents[addr] = {"rent": int(mm.group(2).replace(",", "")) if mm else None,
                           "comp_rent": int(cm.group(1).replace(",", "")) if cm else None, "date": ts[:10],
                           "note": None if mm else res.strip()[:200]}
            continue
        req = inp.get("request") or {}
        pf = req.get("propertyFiltersRequest") or {}
        # one session can pull several cities: each search belongs to the city whose region it names
        regions = {g.get("name") for g in (req.get("propertySearchRegionFiltersRequest") or {}).get("propertySearchRegions") or []}
        if (a.market != "pittsburgh" and MK["region"] not in regions) or any(
                v["region"] in regions for k, v in MARKETS.items() if k != a.market) or "forRent" in (pf.get("homeStatuses") or []):
            continue
        sold = "recentlySold" in (pf.get("homeStatuses") or [])
        doz = pf.get("daysOnZillow") or {}
        kw = (pf.get("keywords") or "").strip().lower() or None
        jm = re.search(r"\{.*\}\s*$", res, re.S)
        if not jm:
            continue
        try:
            data = json.loads(jm.group(0))
        except ValueError:
            continue
        yb = pf.get("yearBuilt")
        if yb and a.market == "southbend":
            if yb.get("min") and yb.get("min") == yb.get("max"):
                for r in data.get("results") or []:
                    zm = re.search(r"/(\d+)_zpid", (r.get("result") or {}).get("homeDetailsPageUrl") or "")
                    if zm:
                        years[zm.group(1)] = {"year": yb["min"], "date": ts[:10]}
            continue
        cnt = data.get("resultCounts") or {}
        total, shown = cnt.get("totalMatchingCount"), cnt.get("displayResultsCount")
        searches.append({"at": ts, "sold": sold, "kw": kw, "price": pf.get("salePrice"), "dom": doz, "total": total, "shown": shown,
                         "home_types": pf.get("homeTypes"), "statuses": pf.get("homeStatuses")})
        if total is not None and shown is not None and total > shown:
            capped.append(searches[-1])
        for r in data.get("results") or []:
            x = r.get("result") or {}
            url = x.get("homeDetailsPageUrl") or ""
            zm = re.search(r"/(\d+)_zpid", url)
            if not zm:
                continue
            fa, ll = x.get("formattedAddress") or {}, (x.get("geoRegion") or {}).get("latLong") or {}
            rec = {"zpid": zm.group(1), "line1": fa.get("line1"), "city": fa.get("city"), "zip": fa.get("postalCode"),
                   "lat": ll.get("latitude"), "lng": ll.get("longitude"), "beds": x.get("bedroomCount"), "baths": x.get("bathroomCount"),
                   "sqft": x.get("livingAreaSquareFeet"), "lot_sqft": lot_sqft(x.get("lotArea")), "home_type": x.get("homeType"),
                   "price": (x.get("price") or {}).get("filteredPrice"), "url": url.split("?")[0], "seen_at": ts,
                   "sold": sold, "dom_min": None if sold or (kw and not doz) else doz.get("min", 0), "dom_max": doz.get("max") if not sold else None,
                   "words": [kw] if kw else []}
            old = listings.get((rec["zpid"], sold))
            if old and not sold:  # seen twice (two DOM bands, or a word search): keep the higher floor and all words
                floors = [v for v in (old["dom_min"], rec["dom_min"]) if v is not None]
                rec["dom_min"] = max(floors) if floors else None
                rec["words"] = sorted(set(old.get("words") or []) | set(rec["words"]))
            listings[(rec["zpid"], sold)] = rec

    # A capped search is fine when narrower searches (same days-on-Zillow band) cover its whole price range.
    def covered(c):
        lo, hi = (c["price"] or {}).get("min", 0), (c["price"] or {}).get("max", 10 ** 9)
        parts = sorted(((s["price"] or {}).get("min", 0), (s["price"] or {}).get("max", 10 ** 9)) for s in searches
                       if s is not c and not s["sold"] and not s.get("kw") and s["dom"] == c["dom"] and s["total"] is not None and s["total"] <= (s["shown"] or 0))
        at = lo
        for a, b in parts:
            if a <= at + 1 and b >= at:
                at = max(at, b)
        return at >= hi
    capped = [c for c in capped if not c.get("kw") and not (c["sold"] is False and covered(c))]
    word_capped = [{"words": s["kw"], "price": s["price"], "total": s["total"]} for s in searches if s.get("kw") and (s["total"] or 0) > (s["shown"] or 0)]
    now = dt.datetime.now(dt.timezone.utc)
    if a.kind == "sweep" and not any(not k[1] for k in listings):
        raise SystemExit("refusing to save a sweep with no for-sale listings (it would mark every listing gone)")
    out = {"kind": a.kind, "taken_at": now.isoformat(timespec="seconds"), "since": a.since,
           "complete": a.kind == "sweep" and (not capped or a.complete), "searches": searches,
           "listings": list(listings.values()), "rents": rents, **({"years": years} if years else {})}
    Path(a.out).mkdir(parents=True, exist_ok=True)
    path = Path(a.out) / f"{now:%Y-%m-%dT%H%MZ}-{a.kind}.json"
    json.dump(out, open(path, "w"), indent=0)
    n_sale = sum(1 for k in listings if not k[1])
    print(json.dumps({"file": str(path), "searches": len(searches), "for_sale": n_sale, "sold": len(listings) - n_sale,
                      "rents": len(rents), **({"years": len(years)} if years else {}), "capped_searches": [{"price": c["price"], "dom": c["dom"], "total": c["total"]} for c in capped],
                      "capped_word_searches": word_capped}))


if __name__ == "__main__":
    main()
