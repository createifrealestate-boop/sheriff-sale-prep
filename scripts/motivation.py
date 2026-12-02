"""Seller motivation score (0-100) for On-Market listings: how likely the seller is to take a low offer.
Agreed with the user 2026-12-02. Not a deal score: read it next to the priority score ("motivated AND good numbers").

Points (caps in brackets):
  cuts      [30]  price down from the MLS original: 0.6 pt per 1% (max 20), +5 at 3+ cuts, +5 at 5+ cuts
  pace      [10]  still cutting: 2+ cuts in the last 45 days = 10; one in the last 30 = 5; one in the last 45 = 3
  days      [15]  on the market 60 / 120 / 180+ days = 5 / 10 / 15 (the longer of MLS listing age and Zillow days)
  relist     [5]  Zillow shows it 30+ days longer than the current MLS listing (relisted to reset the clock)
  words     [15]  distress words in the listing (Zillow keyword hits + the broker page's description)
  owner     [15]  last public-record sale before this listing: owned 10+ yrs = 5, 20+ = 8; bought for <= 40% of
                  today's price (lots of equity) = +7
  absentee   [5]  no homestead exemption (not owner-occupied), only together with owner points
  bank       [5]  taken back by the lender at sheriff sale (bank-owned)
Fields: motivation_score, motivation_points {part: pts}, motivation_reasons [plain-English lines].
"""
import datetime as dt
import re

# word -> points; regexes run on the broker description (lowercased); Zillow's listing_words use the same keys
WORDS = {
    "cash only": (8, r"\bcash only\b|\bcash buyers? only\b"),
    "motivated seller": (8, r"\bmotivated\b"),
    "estate sale": (6, r"\bestate (sale|property|settlement)\b|\bestate of\b|\bexecutor\b"),
    "probate": (6, r"\bprobate\b"),
    "bring all offers": (6, r"\b(bring|submit) (all|any) offers?\b|\ball offers (will be )?considered\b|\bmake (an|your) offer\b"),
    "as-is": (6, r"\bas[- ]is\b"),
    "investor special": (6, r"\binvestor(s)? special\b|\battention investors\b|\binvestors? (welcome|wanted)\b"),
    "handyman special": (6, r"\bhandyman special\b"),
    "contractor special": (6, r"\bcontractor special\b"),
    "fixer upper": (5, r"\bfixer[- ]?upper\b"),
    "needs work": (5, r"\bneeds (a )?(lot of )?(work|tlc|updating|rehab)\b|\bcomplete rehab\b|\bfull rehab\b|\bgutted\b|\b(total |complete )?gut (renovation|rehab|job)\b"),
    "divorce": (5, r"\bdivorce\b"),
    "seller will not repair": (4, r"\bno repairs\b|\bwill not (make|do) (any )?repairs\b|\bsold in (its )?current condition\b"),
    "relocating": (4, r"\brelocat"),
    "vacant": (4, r"\bvacant\b"),
    "tlc": (4, r"\btlc\b"),
    "water damage": (4, r"\bwater damage\b"),
    "foundation issues": (4, r"\bfoundation (issue|problem|repair)s?\b"),
    "priced to sell": (3, r"\bpriced to sell\b|\bpriced (well )?below\b|\bquick sale\b|\bquick close\b"),
}
ALIASES = {"motivated": "motivated seller"}


def _d(s):
    return dt.date.fromisoformat(str(s)[:10]) if s else None


def word_hits(listing_words, description):
    hits = {ALIASES.get(w, w) for w in (listing_words or []) if ALIASES.get(w, w) in WORDS}
    text = (description or "").lower()
    for k, (_, rx) in WORDS.items():
        if re.search(rx, text):
            hits.add(k)
    return sorted(hits, key=lambda k: -WORDS[k][0])


def last_sale(history, listed):
    """Latest public-record sale before this listing: {date, price} or None."""
    s = [h for h in (history or []) if h.get("event") == "Sold" and h.get("date") and (not listed or _d(h["date"]) < listed)]
    return s[-1] if s else None


def score(r, today, history=None, description=None):
    """r: a listing (state/onmarket/listings.json) with broker_* fields; history: the broker page's full history
    (MLS and public record); description: the broker page's listing text. Returns the motivation fields."""
    pts, why = {}, []
    price, orig = r.get("price") or r.get("list_price"), r.get("broker_original_price")
    hist = history if history is not None else (r.get("broker_history") or [])
    cuts = [h for h in hist if h.get("source", "MLS").upper() == "MLS" and h.get("event") == "Price Reduced" and h.get("date")]
    listed = _d(r.get("broker_list_date"))

    if orig and price and orig > price:
        down, n = (orig - price) / orig, len(cuts)
        pts["cuts"] = min(30, min(20, round(down * 60)) + (5 if n >= 3 else 0) + (5 if n >= 5 else 0))
        why.append(f"Down {down:.0%} from ${orig:,.0f}" + (f" in {n} cut{'s' * (n != 1)}" if n else ""))
    recent = [h for h in cuts if (today - _d(h["date"])).days <= 45]
    if recent:
        last = (today - _d(recent[-1]["date"])).days
        pts["pace"] = 10 if len(recent) >= 2 else 5 if last <= 30 else 3
        why.append(f"{len(recent)} cut{'s' * (len(recent) != 1)} in the last 45 days (latest {last} days ago)")

    mls_days = (today - listed).days if listed else None
    z_days = (r["dom_floor"] + (today - _d(r["dom_floor_date"])).days) if r.get("dom_floor") and r.get("dom_floor_date") else None
    days = max([x for x in (mls_days, z_days) if x is not None], default=None)
    if days and days >= 60:
        pts["days"] = 15 if days >= 180 else 10 if days >= 120 else 5
        why.append(f"{days} days on the market")
    if mls_days is not None and z_days is not None and z_days - mls_days >= 30:
        pts["relist"] = 5
        why.append(f"Relisted: {z_days} days on Zillow vs {mls_days} on this MLS listing")

    hits = word_hits(r.get("listing_words"), description)
    if hits:
        pts["words"] = min(15, sum(WORDS[k][0] for k in hits))
        why.append("Listing says: " + ", ".join(hits))

    s = last_sale(hist, listed)
    if s:
        yrs = (today - _d(s["date"])).days / 365.25
        o = 8 if yrs >= 20 else 5 if yrs >= 10 else 0
        e = 7 if s.get("price") and price and s["price"] <= 0.4 * price else 0
        if o + e:
            pts["owner"] = o + e
            why.append(f"Owner bought it in {s['date'][:4]}" + (f" for ${s['price']:,.0f}" if s.get("price") else "")
                       + (" (lots of equity)" if e else ""))
            if not r.get("homestead"):
                pts["absentee"] = 5
                why.append("Not owner-occupied (no homestead)")
    if r.get("auction_outcome") == "plaintiff":
        pts["bank"] = 5
        why.append("Bank-owned: the lender took it back at sheriff sale")
    return {"motivation_score": min(100, sum(pts.values())), "motivation_points": pts, "motivation_reasons": why}
