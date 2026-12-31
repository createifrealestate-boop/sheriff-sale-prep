"""Guess a house's rehab level (Cosmetic / Medium / Heavy / Gut) before anyone has looked at it.

Rates per level are in reference/deal_model.json rehab.levels (the user's, 2026-11-22: $25 / $45 / $65 / $95 per
sqft; calibrated from their own jobs: a cosmetic rehab at ~$25/sqft and a near-gut at ~$65/sqft). The score uses the
guessed level as is; the team can pick the level in the CRM popup, which then wins.

Signals (settings and points in reference/rehab_levels.json), added to a 0-3 scale and rounded:
- county condition rating (stale, but the only house-specific record for most homes)
- only when the county has none: the listing photos (photo: a state/onmarket_<city>/photo_condition.json entry, Milwaukee
  and South Bend). A rehab level read from the photos is used as is (user, 2026-12-24: the points below ran heavier than
  the photos in 19 of 40 test houses). Outside-only photos carry no level: their condition stands in for the county's.
- words in the Zillow listing ("as-is", "cash only", "fire" push heavier; "renovated", "updated" lighter)
- list price vs the county ARV (a house listed at 30% of ARV is priced for a big rehab)
- age (pre-1940 houses lean heavier)
- recent resale: bought within 2 years and now listed at 1.4x+ (likely already redone, lighter)

level(signals) -> (name, rate, reasons)
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
C = json.load(open(ROOT / "reference" / "rehab_levels.json"))
RATES = json.load(open(ROOT / "reference" / "deal_model.json"))["rehab"]["levels"]
NAMES = ["Cosmetic", "Medium", "Heavy", "Gut"]
WORDS = {**C["words"], **C.get("wholesale_words", {})}


def _norm(t):
    t = re.sub(r"[\u2010-\u2015]", "-", str(t or "").lower())
    t = re.sub(r"\bmove[\s-]*in[\s-]*ready\b", "move-in ready", t)
    t = re.sub(r"\bas[\s-]+is\b", "as-is", t)
    t = re.sub(r"\bfixer[\s-]*upper\b", "fixer upper", t)
    return re.sub(r"\s+", " ", t)


def wholesale_words(phrases):
    """The condition phrases a wholesaler's email uses (verbatim) -> the rehab words they amount to.
    Longest phrase first, and a matched stretch of text is used once ("needs new roof" is not also "new roof")."""
    plain = lambda t: re.sub(r"\s+", " ", _norm(t).replace("-", " "))  # "full-rehab", "Turn-key" = "full rehab", "turn key"
    keys = sorted(C.get("wholesale_words", {}), key=len, reverse=True)
    ignore = {plain(x) for x in C.get("wholesale_ignore", [])}
    found = []
    for ph in phrases or []:
        t = plain(ph)
        for k in keys:
            if plain(k) in ignore:
                continue
            pat = r"(?<![a-z])" + re.escape(plain(k)) + r"(?![a-z])"
            if re.search(pat, t):
                found.append(k)
                t = re.sub(pat, " | ", t)
    return sorted(set(found))


def level(cond=None, words=None, price=None, arv=None, year_built=None, last_sale_date=None, last_sale_price=None, today=None,
          price_signal=True, photo=None, resold_strict=False):
    """price_signal=False (wholesale deals whose email describes the condition): skip the price-vs-ARV points, since a
    wholesale price is set by the wholesaler's margin, not the house (user, 2026-12-16).
    resold_strict (Pittsburgh): "probably redone" only without a heavy word ("investor special") and at 75%+ of the ARV: a
    redone house is priced like one (5142 Natrona Way, bought $65k and listed at $100k = 49%, says "bring your hammer")."""
    why = []
    cond = (cond or "").strip().upper()
    s = C["condition"].get(cond, C["condition_unknown"])
    photo = photo or {}
    if not cond and photo.get("rehab_level") in NAMES:
        n = photo["rehab_level"]
        return n, RATES[n], [f"{n} from listing photos ({photo.get('date')}, {photo.get('confidence')} confidence): {photo.get('reasons')}"]
    photo_cond = (photo.get("condition") or "").strip().upper()
    if not cond and photo_cond in C["condition"]:
        s = C["condition"][photo_cond]
        why.append(f"condition {photo_cond.lower()} from listing photos (outside only)")
    else:
        why.append(f"county condition {cond.lower()}" if cond else "no county condition rating")
    up = down = 0.0
    words = [w.lower() for w in words or [] if w.lower() in WORDS]
    heavy = [w for w in words if WORDS[w] > 0]
    cheap = bool(price_signal and price and arv and price / arv < C["light_words_ignored_below"])
    # Zillow's word search is loose ("renovated" also catches "could be renovated"): a heavy word, or a price far
    # under the ARV, overrules the light words.
    # Words copied from a wholesaler's email (price_signal=False) are what the email says, so they all count.
    if (heavy and price_signal) or cheap:
        words = heavy
    for w in words:
        p = WORDS[w]
        if p > 0:
            up += p
        else:
            down += p
        why.append(f"listing says \"{w}\"")
    s += min(up, C["words_max_up"]) + max(down, -C["words_max_down"])
    if price_signal and price and arv:
        r = price / arv
        for lo, hi, p in C["price_vs_arv"]:
            if lo <= r < hi:
                if p:
                    s += p
                    why.append(f"listed at {r:.0%} of the ARV")
                break
    if year_built and year_built < C["old_before"]:
        s += C["old_points"]
        why.append(f"built {int(year_built)}")
    if price and last_sale_price and last_sale_date and today:
        try:
            import datetime as dt
            days = (today - dt.date.fromisoformat(str(last_sale_date)[:10])).days
        except ValueError:
            days = None
        if days is not None and 60 <= days <= 730 and price >= C["resold_factor"] * last_sale_price \
                and not (resold_strict and (heavy or not arv or price / arv < 0.75)):
            s += C["resold_points"]
            why.append(f"bought for ${last_sale_price:,.0f} {days // 30} months ago, now listed at ${price:,.0f} (probably redone)")
    i = max(0, min(3, int(round(s))))
    return NAMES[i], RATES[NAMES[i]], why
