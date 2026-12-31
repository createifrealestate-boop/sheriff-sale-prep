"""Quiet deal alerts for Claude's scheduled tasks (Yomi, 2026-12-22). Code decides, Claude only reads photos and reports.

  python3 scripts/deal_watch.py outstanding            houses good enough to act on while cash is tight
  python3 scripts/deal_watch.py second-chance W.json   houses the team already looked at that got cheaper or came back
  add --mark after reporting, so the same house at the same price is never reported twice

Outstanding = max offer (higher of MAO flip $30k and MAO BRRRR $0 left) at least 90% of asking, county ARV confidence
high or medium, asking $40k+, ARV not flagged "CHECK" (over 2.5x the asking price), danger points above -15, not pending on the broker page.
W.json: [{"address","zpid","parid","date","why"}], everything the team reviewed, comped, estimated or dropped.
State: state/deal_watch/sent.json {"outstanding": {key: price}, "second": {key: price}}. Prints JSON.
"""
import json, re, sys
from pathlib import Path

from deal import reassess_check

ROOT = Path(__file__).resolve().parent.parent
SENT = ROOT / "state/deal_watch/sent.json"
MIN_PCT, MIN_PRICE, MIN_DANGER = 0.90, 40000, -15
PENDING = re.compile(r"pending|contingent|removed|sold", re.I)


def load(p, default):
    return json.load(open(p)) if Path(p).exists() else default


def key(x):
    return str(x.get("zpid") or x.get("address"))


def max_offer(x):
    if x.get("source") == "wholesale":
        return x.get("ws_max_offer")
    v = [x.get(k) for k in ("mao_flip_30k", "mao_brrrr_0k") if x.get(k) is not None]
    return max(v) if v else None


def outstanding(x):
    price, mx = x.get("list_price") or 0, max_offer(x)
    return bool(x.get("status") == "active" and price >= MIN_PRICE and mx is not None and mx >= MIN_PCT * price
                and x.get("county_arv_conf") in ("high", "medium") and not x.get("county_arv_check")
                and (x.get("danger_points") or 0) > MIN_DANGER and not PENDING.search(x.get("broker_status") or "")
                and not x.get("ws_stale") and not x.get("ws_out_of_county"))


def tax_risk(x):
    """One line when a tax reassessment would leave no refi at our minimum cash flow, else None. Allegheny County only."""
    if x.get("market") or x.get("ws_out_of_county"):
        return None
    c = reassess_check(x.get("arv") or x.get("county_arv"), x.get("rent_est"), x.get("property_tax"), x.get("assessed_value"), x.get("municipality"))
    if not c or c["level"] != "fails":
        return None
    return (f"rental risk: a reassessment could raise the tax from ${c['tax_now']:,.0f} to ${c['tax_after']:,.0f} a year, "
            f"and then no refi passes (best cash flow ${c['best_after']:,.0f}/mo)")


def brief(x):
    price, mx = x["list_price"], max_offer(x)
    return {"key": key(x), "address": x.get("address"), "city": x.get("city"), "zip": x.get("zip"), "asking": price,
            "max_offer": round(mx) if mx is not None else None, "max_offer_pct": round(mx / price, 2) if mx is not None and price else None,
            "arv": x.get("county_arv"), "arv_confidence": x.get("county_arv_conf"), "rehab": x.get("rehab_est"),
            "rehab_level": x.get("rehab_level"), "danger": x.get("danger_reasons") or [], "tax_risk": tax_risk(x), "source": x.get("source") or "on market",
            "wholesaler": x.get("ws_wholesaler"), "deadline": x.get("ws_deadline"), "first_seen": x.get("first_seen"),
            "motivation": x.get("motivation_score"), "url": x.get("url") or x.get("ws_deal_url"), "photos": x.get("broker_photo_urls") or []}


def street(a):
    m = re.match(r"\s*(\d+)\s+(?:[nsew]\.?\s+)?([a-z0-9']+)", (a or "").lower())
    return m.groups() if m else None


def price_on(x, date):
    """Asking price on a date (first tracked price if the date is earlier)."""
    h = sorted((p for p in x.get("price_history") or [] if p.get("price")), key=lambda p: p["date"])
    before = [p for p in h if p["date"] <= date[:10]]
    return (before[-1] if before else h[0])["price"] if h else None


def find(w, rows):
    for f in ("zpid", "parid"):
        if w.get(f):
            hit = [x for x in rows if str(x.get(f)) == str(w[f])]
            if hit:
                return next((x for x in hit if x.get("status") == "active"), hit[0])
    s = street(w.get("address"))
    hit = [x for x in rows if s and street(x.get("address")) == s]
    return hit[0] if len(hit) == 1 else None  # two houses with the same number and street word: don't guess


def second_chance(watch, rows):
    out = {}
    for w in watch:
        x = find(w, rows)
        if not x or x.get("status") != "active" or not w.get("date"):
            continue
        then, now = price_on(x, w["date"]), x.get("list_price")
        back = (x.get("back_on_market") or "") >= w["date"][:10]
        if now and ((then and now < then) or back):
            out[key(x)] = {**brief(x), "looked_at": w["date"][:10], "why_known": w.get("why"), "asking_then": then,
                           "back_on_market": x.get("back_on_market") if back else None}
    return list(out.values())


def main():
    a = [v for v in sys.argv[1:] if v != "--mark"]
    rows = load(ROOT / "state/onmarket/crm.json", {}).get("listings", [])
    sent = load(SENT, {"outstanding": {}, "second": {}})
    if a[0] == "outstanding":
        rows = rows + load(ROOT / "state/wholesale/crm.json", {}).get("listings", [])
        kind, hits = "outstanding", [brief(x) for x in rows if outstanding(x)]
        # one that no longer qualifies is forgotten, so it is reported again if it comes back
        sent[kind] = {k: v for k, v in sent[kind].items() if k in {h["key"] for h in hits}}
    else:
        kind, hits = "second", second_chance(json.load(open(a[1])), rows)
    new = [h for h in hits if h["key"] not in sent[kind] or h["asking"] < sent[kind][h["key"]]]
    if "--mark" in sys.argv:
        sent[kind].update({h["key"]: h["asking"] for h in new})
        SENT.parent.mkdir(parents=True, exist_ok=True)
        json.dump(sent, open(SENT, "w"), indent=1, sort_keys=True)
    print(json.dumps({"checked": len(rows), "qualifying": len(hits), "new": sorted(new, key=lambda h: -(h["max_offer_pct"] or 0))}, indent=1))


if __name__ == "__main__":
    main()
