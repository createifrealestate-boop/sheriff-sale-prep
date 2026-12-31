"""On-Market pipeline: fold new Zillow pulls into the tracked listings, value and score them, and write the CRM
payload, the rent to-do list for the next Claude run, and an alert email. Runs in GitHub Actions
(.github/workflows/onmarket.yml) because it needs the county data (scripts/county.py).

State (state/onmarket/):
  raw/*.json        Zillow pulls written by scripts/onmarket_extract.py in a Claude session (deleted after 14 days)
  listings.json     every tracked listing, gone ones kept for good: {meta, listings: {zpid: {...}}}
                    gone listings get sold_* from the county's sales (sold_match); broker_* come from broker.json
  rents.json        Rent Zestimates by zpid
  broker.json       Coldwell Banker listing history by zpid (scripts/broker_cb.py, run right after this script)
  photo_condition.json  condition and rehab level read from the listing photos by zpid (other cities only, written in a Claude session);
                    used for the rehab level when the county record has no condition
  rent_todo.json    listings worth a Rent Zestimate (read by the next Claude run)
  house_details.json  South Bend only: year built, beds, baths, neighborhood by zpid (scripts/house_details.py)
                    Milwaukee only: active listings carry city_flags (registered vacant, permits, back taxes; scripts/city_flags.py),
                    which stay out of crm.json
  crm.json          payload for the CRM's On-Market page (scripts/push_onmarket.py)
  alert_email.json  alert email (only when something new reaches the threshold)

Settings: reference/onmarket_config.json; underwriting: reference/deal_model.json (on_market) and scripts/deal.py.
Other cities: MARKET=milwaukee or southbend (scripts/market.py, reference/markets.json) keeps its own state folder and city records
(COUNTY_CACHE, built by scripts/county_milwaukee.py / county_southbend.py); the parameters are the same.
Usage: python3 scripts/onmarket_update.py [--rescore]   (--rescore: after broker_cb.py, so a new listing's remarks count on day one)
"""
import datetime as dt, glob, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402
from deal import underwrite, property_tax as millage_tax, market_costs, M as DM  # noqa: E402
import county  # noqa: E402
from county import County  # noqa: E402
from risk import danger  # noqa: E402
from rehab_level import level as rehab_level, remark_words  # noqa: E402
import auction  # noqa: E402
import area_lookup  # noqa: E402
import broker_cb as broker  # noqa: E402
import house_details  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
MK = market.M
ST = market.STATE_DIR
county.MI_LON = MK["miles_per_deg_lon"]
CFG = json.load(open(ROOT / "reference" / "onmarket_config.json"))
TODAY = dt.date.today()
HUD = json.load(open(ST / "hud_safmr.json")) if (ST / "hud_safmr.json").exists() else {}
# South Bend only: details the county doesn't record, by zpid (scripts/house_details.py). Empty for every other city.
DETAILS = house_details.load() if market.KEY == house_details.MARKET else {}


def detail(r, field, county=None):
    """The county's value; only when it has none, South Bend's value from house_details.json."""
    return county or ((DETAILS.get(r.get("zpid")) or {}).get(field) or {}).get("value") or county


def load(p, default):
    return json.load(open(p)) if Path(p).exists() else default


# Never read for Pittsburgh: its levels rest on the county's own ratings.
PHOTO_COND = {} if market.DEFAULT else load(ST / "photo_condition.json", {})


def dom_today(r):
    if r.get("dom_floor") is None or not r.get("dom_floor_date"):
        return None
    return r["dom_floor"] + (TODAY - dt.date.fromisoformat(r["dom_floor_date"])).days


def query_addr(r):
    return f"{r['line1']}, {r['city']}, {MK['state']} {r['zip']}"


def hud_rent(r, p):
    """HUD Small Area FMR for the listing's ZIP and bedroom count (per unit, times the units for a 2-4 unit)."""
    if not HUD:
        return None, "No HUD rent file yet (scripts/hud_safmr.py)."
    t = HUD["zips"].get(str(r.get("zip") or "").zfill(5))
    area = f"Small Area FMR, ZIP {str(r.get('zip')).zfill(5)}"
    if not t and not HUD["zips"] and HUD.get("metro"):  # HUD gives this metro one rent table, not one per ZIP
        t, area = HUD["metro"], f"Fair Market Rent, {MK['label']} metro"
    if not t:
        return None, f"ZIP {r.get('zip')} is not in HUD's {MK['label']}-area Small Area FMR list."
    units = (p or {}).get("units") or 0
    guessed = False
    if units < 1:
        units, guessed = (2, True) if r.get("home_type") == "multiFamily" else (1, False)
    units = min(units, CFG["buy_box"]["max_units"])
    beds = r.get("beds") or (p or {}).get("beds")
    if not beds:
        return None, "No bedroom count, so no HUD rent."
    b = max(0, round(beds / units))
    per = t[b] if b <= 4 else round(t[4] * (1 + 0.15 * (b - 4)))  # HUD: +15% of the 4BR rent per bedroom over 4
    note = (f"HUD FY{HUD['fy']} {area}, {b}BR ${per:,}"
            + (f" x {units} units ({beds:g} beds total{', 2 units assumed' if guessed else ''})" if units > 1 else "")
            + ". Gross rent (incl. utilities); the Section 8 payment standard is 90-110% of it.")
    return per * units, note


SOLD_KEYS = ("sold_price", "sold_date", "sold_source", "sold_type", "sold_to_list", "sold_to_first_list", "gone_to_close_days",
             "sold_check")
KEEP = {"zpid", "first_seen", "price_history", "status", "line1", "city", "zip", "lat", "lng", "beds", "baths", "sqft", "lot_sqft",
        "home_type", "url", "price", "last_seen", "dom_floor", "dom_floor_date", "parid", "back_on_market", "gone_date", "gone_reason",
        "listing_words", *SOLD_KEYS}


def sold_match(r, C):
    """Sold price for a gone listing from the county's own sales: the first real sale of the parcel from 30 days before
    it left the market to 9 months after (reference/onmarket_config.json "gone"). Deeds reach the county data weeks
    late, so a listing is checked every run until a sale turns up or the window closes. Returns the fields to update."""
    G = CFG["gone"]
    if r.get("status") != "gone" or not r.get("parid") or not r.get("gone_date") or r.get("sold_source") == "county":
        return {}
    gone = dt.date.fromisoformat(r["gone_date"])
    first = dt.date.fromisoformat(r["first_seen"]) if r.get("first_seen") else gone
    start = max(first, gone - dt.timedelta(days=G["sold_window_before_days"]))
    end = gone + dt.timedelta(days=G["sold_window_after_days"])
    s = C.sale_between(r["parid"], start, end)
    if not s:
        closed = dt.date.fromisoformat(C.built) > end
        return {"sold_check": f"no county sale {start} to {end}" if closed else f"waiting for the county sale (checked to {C.built})"}
    first_price = r.get("broker_original_price") or ((r.get("price_history") or [{}])[0].get("price"))
    return {"sold_price": s["price"], "sold_date": s["date"], "sold_type": s["type"], "sold_source": "county",
            "sold_to_list": round(s["price"] / r["price"], 3) if r.get("price") else None,
            "sold_to_first_list": round(s["price"] / first_price, 3) if first_price else None,
            "gone_to_close_days": (dt.date.fromisoformat(s["date"]) - gone).days,
            "sold_check": "found", "gone_reason": "sold"}


def zillow_sold(r, price):
    """Sold fields from Zillow's recently-sold search. The county's own sale, weeks later, replaces them (sold_match)."""
    first = r.get("broker_original_price") or ((r.get("price_history") or [{}])[0].get("price"))
    return {"sold_price": price, "sold_source": "Zillow",
            "sold_to_list": round(price / r["price"], 3) if price and r.get("price") else None,
            "sold_to_first_list": round(price / first, 3) if price and first else None}


def recover_sold(L):
    """Sold prices missed before 2026-12-31, from the old Zillow pulls (sold_recovered.json: {zpid: {price, day}})."""
    n = 0
    for z, s in load(ST / "sold_recovered.json", {}).items():
        r = L.get(z)
        if r and r.get("status") == "gone" and not r.get("sold_price") and s["day"] >= (r.get("back_on_market") or r["first_seen"]):
            r.update(gone_reason="sold", **zillow_sold(r, s["price"]))
            n += 1
    return n


def in_box(x):
    B = CFG["buy_box"]
    return (x.get("price") or 0) <= MK.get("max_price", B["max_price"]) and x.get("home_type") in B["home_types"]


def apply_raw(L, meta):
    done = set(meta.get("processed", []))
    files = sorted(glob.glob(str(ST / "raw" / "*.json")))
    rents = load(ST / "rents.json", {})
    todo = {t["query"]: t["zpid"] for t in load(ST / "rent_todo.json", [])}
    events = []
    for f in files:
        name = os.path.basename(f)
        if name in done:
            continue
        raw = json.load(open(f))
        day = raw["taken_at"][:10]
        seen = set()
        for x in raw["listings"]:
            z = x["zpid"]
            r = L.get(z)
            if x.get("sold"):
                if r and r.get("status") == "active":
                    r.update(status="gone", gone_date=day, gone_reason="sold", **zillow_sold(r, x.get("price")))
                elif r and r.get("status") == "gone" and not r.get("sold_price"):  # already gone (pending) when the price came
                    r.update(gone_reason="sold", **zillow_sold(r, x.get("price")))
                continue
            if not in_box(x):
                continue
            seen.add(z)
            if r is None:
                r = L[z] = {"zpid": z, "first_seen": day, "price_history": [], "status": "active"}
                events.append(("new", z))
            elif r.get("status") == "gone":
                r.update(status="active", gone_date=None, gone_reason=None, **{k: None for k in SOLD_KEYS})
                r["back_on_market"] = day
                events.append(("back", z))
            for k in ("line1", "city", "zip", "lat", "lng", "beds", "baths", "sqft", "lot_sqft", "home_type", "url"):
                if x.get(k) is not None:
                    r[k] = x[k]
            old = r.get("price")
            if old != x["price"]:
                r["price_history"].append({"date": day, "price": x["price"]})
                if old and x["price"] < old:
                    events.append(("drop", z))
                r["price"] = x["price"]
            r["last_seen"] = day
            if x.get("words"):  # listing-word searches (kept for good: descriptions rarely change)
                r["listing_words"] = sorted(set(r.get("listing_words") or []) | set(x["words"]))
            # days on market: a lower bound from the search's days-on-Zillow band (word searches carry none)
            lo = x.get("dom_min")
            if lo is not None and (r.get("dom_floor") is None or lo > dom_today(r)):
                r["dom_floor"], r["dom_floor_date"] = lo, day
        n_active = sum(1 for r in L.values() if r.get("status") == "active")
        if raw.get("kind") == "sweep" and raw.get("complete") and len(seen) < 0.5 * n_active:
            print(f"::warning::sweep {name} saw only {len(seen)} of {n_active} active listings; not marking any gone")
        elif raw.get("kind") == "sweep" and raw.get("complete"):
            for z, r in L.items():
                if r.get("status") == "active" and z not in seen and (r.get("last_seen") or "") < day:
                    r.update(status="gone", gone_date=day, gone_reason="left the market (pending, sold or withdrawn)")
            meta["last_sweep"] = day
        if any(s.get("kw") and not s.get("dom") for s in raw.get("searches") or []):
            meta["words_backfill"] = day  # listing-word searches over the whole buy box
        by_q = {query_addr(r): z for z, r in L.items() if r.get("line1")}
        for q, v in (raw.get("rents") or {}).items():
            z = todo.get(q) or by_q.get(q)
            if z:
                rents[z] = v
        done.add(name)
        meta.setdefault("pulls", []).append({"file": name, "kind": raw.get("kind"), "complete": raw.get("complete"),
                                             "listings": len(raw["listings"]), "rents": len(raw.get("rents") or {})})
    meta["processed"] = sorted(done)[-200:]
    meta["pulls"] = meta.get("pulls", [])[-60:]
    json.dump(rents, open(ST / "rents.json", "w"), indent=0)
    # old raw files
    for f in files:
        if (TODAY - dt.date.fromisoformat(os.path.basename(f)[:10])).days > 14:
            os.remove(f)
    return rents, events


def area_key(p, xy):
    """The market area's key, as in that city's area model; None when the record names no place."""
    if market.DEFAULT:
        return area_lookup.area_of(p["muni"], *xy)[0]
    a = area_lookup.city_area(market.KEY, p, *xy)
    return None if a == "?" else a


def property_tax(rec):
    """Yearly property tax: Allegheny millage tables, or one city-wide rate on the assessment (reference/markets.json)."""
    T = MK["property_tax"]
    if T == "millage":
        return millage_tax(rec)
    if not rec or not rec.get("fmv"):
        return None, "no city assessment"
    return round(rec["fmv"] * T["per_1000"] / 1000), f"{MK['label']}, ${T['per_1000']:.2f} per $1,000 on ${rec['fmv']:,.0f} assessed"


def buy_costs(muni):
    c = market_costs(muni)
    if MK["transfer_tax_rate"] is not None:
        c.update(tt_rate=MK["transfer_tax_rate"], tt_pct=MK["transfer_tax_rate"] * DM["on_market"]["transfer_tax_buyer_share"])
    return c


def wrong_parcel(r, C):
    return C.wrong_house(r.get("parid"), r.get("zip"), r.get("city"), r.get("lat"), r.get("lng"))


def score_listing(r, C, rents, offer_pct=None):
    """offer_pct: share of the price used as our offer (default: deal_model on_market offer_pct_of_list, 90%).
    Wholesale deals (scripts/wholesale.py) are scored at the asking price (1.0)."""
    S, A = CFG["score"], CFG["arv"]
    out = {"ideal_box": bool(r.get("beds") in CFG["buy_box"]["ideal_beds"] and (r.get("sqft") or 9e9) <= CFG["buy_box"]["ideal_max_sqft"])}
    pid = r.get("parid")
    if pid and wrong_parcel(r, C):  # matched before 2026-12-31, when the ZIP wasn't checked
        r["parid"] = pid = None
    pid = pid or C.match(r.get("line1"), r.get("zip"), r.get("city"), r.get("lat"), r.get("lng"))
    p = C.P.get(pid) if pid else None
    if not p and DETAILS:
        out.update({k: detail(r, k) for k in ("neighborhood", "year_built")})
    sale_d, sale_p = (C.last_sale(pid) if market.DEFAULT else (p["last_sale"], p["last_price"])) if p else (None, None)
    if p:
        r["parid"] = pid
        out.update({"parid": pid, "municipality": p["muni"], "neighborhood": detail(r, "neighborhood", p["nbname"]), "units": p["units"],
                    "year_built": detail(r, "year_built", p["yr"]),
                    "county_sqft": p["sqft"], "county_beds": p["beds"], "condition": p["cond"], "assessed_value": p["fmv"],
                    "last_sale_date": sale_d or None, "last_sale_price": sale_p, "homestead": p["homestead"]})
        if p["units"] > CFG["buy_box"]["max_units"]:
            out["out_of_box"] = "more than 4 units"
        xy = (C.XY.get(pid) if getattr(C, "XY", None) else None) or (r.get("lat"), r.get("lng"))
        if MK["areas"]:
            out["area_name"] = area_key(p, xy)  # key of the CRM's AreaInsight (Market insights)
    sqft = r.get("sqft") or (p or {}).get("sqft")
    out["sqft_used"] = sqft
    rv = rents.get(r["zpid"]) or {}
    out["rent_zestimate"], out["rent_comp"] = rv.get("rent"), rv.get("comp_rent")
    out["hud_rent"], out["hud_rent_note"] = hud_rent(r, p)
    # rent used for the BRRRR math: Rent Zestimate, else Zillow's nearby-rentals figure, else HUD's by ZIP (a metro-wide
    # HUD table is shown but not used: in South Bend it runs well above the Rent Zestimates of the cheap houses we look at)
    rent, out["rent_source"] = next(((v, s) for v, s in ((out["rent_zestimate"], "Rent Zestimate"),
                                                        (out["rent_comp"], "Zillow nearby rentals (no Rent Zestimate)"),
                                                        (out["hud_rent"] if HUD.get("zips") else None, "HUD Small Area FMR (no Zillow rent)")) if v), (None, None))
    out["rent_est"] = rent
    if not p:
        out.update({"score_notes": "No county parcel matched this address, so no county ARV: needs your ARV.", "needs_arv": True,
                    "priority_score": None})
        return out
    a = C.arv(pid, sqft=sqft, list_price=r["price"])
    out.update(a)
    dpts, dwhy = danger(C.assessed_rec(pid), C.area if MK["area_risk"] else {}, price=r["price"], arv=a.get("county_arv"))
    out.update({"danger_points": dpts, "danger_reasons": dwhy, "area_flip_rate": (C.area.get(p["muni"]) or {}).get("rate")})
    fl = C.flips_like(pid, beds=r.get("beds"), sqft=sqft, months=S["flip_area_months"])
    out["flips_nearby"] = fl[:6]
    out["flips_nearby_count"] = len(fl)
    out["flips_work"] = len(fl) >= S["flip_area_min_flips"]
    tax, tax_note = property_tax(C.assessed_rec(pid))
    if not a.get("county_arv"):
        out.update({"score_notes": f"No county ARV ({a.get('county_arv_note')}): needs your ARV.", "needs_arv": True,
                    "priority_score": None, "property_tax": tax, "property_tax_note": tax_note})
        return out
    conf = a["county_arv_conf"]
    hi = conf == "high"
    fac = 1.0 if hi else A.get(f"{conf}_conf_factor", A["low_conf_factor"])
    arv = round(a["county_arv"] * fac, -2)
    out.update({"arv": arv, "arv_source": "county sales (high confidence)" if hi else f"county sales x {fac:.0%} ({conf} confidence)",
                "needs_arv": not hi or bool(a.get("county_arv_check"))})
    pct = offer_pct or DM["on_market"]["offer_pct_of_list"]
    offer = round(r["price"] * pct, -2)
    costs = buy_costs(p["muni"])
    said = remark_words(r.get("broker_remarks")) if market.DEFAULT else []  # what the agent wrote; the Zillow word searches miss it
    lvl, _, lvl_why = rehab_level(p["cond"], (r.get("listing_words") or []) + said, r["price"], a.get("county_arv"), detail(r, "year_built", p["yr"]),
                                  sale_d, sale_p, TODAY,
                                  price_signal=not (r.get("words_from_email") and r.get("listing_words")),
                                  photo=PHOTO_COND.get(r["zpid"]), resold_strict=market.DEFAULT)
    out.update({"rehab_level": lvl, "rehab_level_why": lvl_why})
    uw = underwrite(offer, arv, sqft, rent, p["fmv"], None, tax, tax_note, costs=costs, level=lvl)
    W = DM["scores"]["total_weights"]
    cp = S["confidence_points"]
    conf_pts = (cp["high_10_comps"] if a["county_arv_comps"] >= 10 else cp["high"]) if hi else cp.get(conf, cp["low"])
    flip_pts, brrrr_pts = W["flip"] * uw["flip_score"] / 100, W["brrrr"] * uw["brrrr_score"] / 100
    dom = dom_today(r)
    dom_pts = max([b for d, b in S["dom_bonus"] if dom is not None and dom >= d] or [0])
    fa_pts = S["flip_area_bonus"] if out["flips_work"] else 0
    pri = int(round(max(0, min(100, flip_pts + brrrr_pts + conf_pts + fa_pts + dom_pts + dpts))))
    fm = lambda k: "n/a" if uw.get(k) is None else f"${uw[k]:,.0f}"
    notes = (f"ARV ${arv:,.0f} ({out['arv_source']}; {a['county_arv_note']}). Offer ${offer:,.0f} ({pct:.0%} of ${r['price']:,.0f} {"asking" if offer_pct else "list"}); "
             f"rehab ${uw['rehab_est']:,.0f} ({lvl}, ${uw['rehab_rate']}/sqft: {'; '.join(lvl_why)}) + ${uw['contingency']:,.0f} contingency; closing ${costs['closing']:,} + transfer tax ${uw['transfer_tax']:,.0f} "
             f"(buyer's half of {(DM['on_market']['transfer_rate_default'] if costs['tt_rate'] is None else costs['tt_rate']):.1%}). At the offer: flip profit ${uw['flip_profit']:,.0f} (flip score {uw['flip_score']}); "
             + (f"BRRRR {uw['refi_terms']}, ${uw['refi_cash_flow']:,.0f}/mo, ${uw['brrrr_cash_left']:,.0f} left (BRRRR score {uw['brrrr_score']})"
                if uw.get("refi_ok") else f"BRRRR: {uw['refi_terms']} (BRRRR score 0)")
             + f". MAO flip {fm('mao_flip_30k')} / {fm('mao_flip_45k')} / {fm('mao_flip_60k')}; MAO BRRRR {fm('mao_brrrr_0k')} / {fm('mao_brrrr_15k')} / {fm('mao_brrrr_30k')}. "
             f"Points: BRRRR {brrrr_pts:.0f}/{W['brrrr']}, flip {flip_pts:.0f}/{W['flip']}, confidence {conf_pts}/20"
             + (f", flips work here +{fa_pts} ({len(fl)} similar flips nearby)" if fa_pts else "")
             + (f", {dom}+ days on market +{dom_pts}" if dom_pts else "")
             + (f", danger {dpts:+d}: {'; '.join(dwhy)}" if dwhy else "") + ".")
    if rent:
        notes += f" Rent used ${rent:,.0f}/mo: {out['rent_source']}."
    out.update(uw)
    out.update({"offer_price": offer, "priority_score": pri, "dom_bonus": dom_pts, "flip_area_bonus": fa_pts,
                "score_points": {"brrrr": round(brrrr_pts, 1), "flip": round(flip_pts, 1), "confidence": conf_pts,
                                 "flips_work": fa_pts, "days_on_market": dom_pts, "danger": dpts},
                "score_notes": notes})
    return out


def risky_penalty(r):
    """Extra danger points for risky listings (reference/onmarket_config.json "risky"): under $40k, or taken back by the
    plaintiff at Sheriff sale. Run after auction.annotate so the sale outcome is known. Returns the fields to update."""
    K = CFG["risky"]
    if r.get("priority_score") is None:
        return {}
    pts, why = 0, []
    if (r.get("price") or 0) < K["under_price"]:
        pts += K["under_points"]
        why.append(f"listed under ${K['under_price'] // 1000}k ({K['under_points']:+d})")
    if r.get("auction_outcome") == "plaintiff":
        pts += K["plaintiff_points"]
        why.append(f"taken back by the plaintiff at the {r.get('auction_date') or ''} Sheriff sale ({K['plaintiff_points']:+d})".replace("the  ", "the "))
    if not pts:
        return {}
    sp = dict(r.get("score_points") or {})
    sp["danger"] = (sp.get("danger") or 0) + pts
    return {"priority_score": int(max(0, min(100, r["priority_score"] + pts))),
            "danger_points": (r.get("danger_points") or 0) + pts,
            "danger_reasons": list(r.get("danger_reasons") or []) + why,
            "score_points": sp,
            "score_notes": (r.get("score_notes") or "") + f" Risky listing {pts:+d}: {'; '.join(why)}."}


def main():
    global DETAILS
    ST.mkdir(parents=True, exist_ok=True)
    state = load(ST / "listings.json", {"meta": {}, "listings": {}})
    L, meta = state["listings"], state["meta"]
    before = {z: r.get("priority_score") for z, r in L.items()}
    rents, events = apply_raw(L, meta)
    if (n := recover_sold(L)):
        print(f"{n} sold prices recovered from old Zillow pulls")
    C = County()
    if market.KEY == house_details.MARKET:
        try:
            DETAILS = house_details.refresh(L, C, TODAY.isoformat())
        except Exception as e:  # a problem here must not stop the daily update; the last saved details are used
            print(f"::warning::house details not refreshed: {e!r}")
        for z, r in L.items():  # the Zillow listing normally has these
            if r.get("status") == "active":
                r.update({k: detail(r, k) for k in ("beds", "baths") if not r.get(k) and detail(r, k)})
    AH = auction.load() if MK["auction"] else {}  # Sheriff sale history by parcel (every results file in analysis/results)
    if market.DEFAULT:
        json.dump(dict(sorted(C.area.items())), open(ROOT / "state" / "area_flip_rates.json", "w"), indent=0)
    BR = broker.load()  # Coldwell Banker listing history by zpid (scripts/broker_cb.py)
    FL = None
    if market.KEY == "milwaukee":  # the city's vacant, permit and back-tax records (scripts/city_flags.py)
        import city_flags
        FL = city_flags.load()
    for z, r in L.items():  # gone listings are kept for good (our own listing database)
        r.update(broker.fields(BR.get(z)))
        if r.get("status") != "active":
            if r.get("parid") and wrong_parcel(r, C):  # another town's house: its sale isn't this listing's
                r["parid"] = None
                if r.get("sold_source") == "county":
                    r.update({k: None for k in SOLD_KEYS})
            r.update(sold_match(r, C))
            continue
        for k in [k for k in r if k not in KEEP and not k.startswith("broker_")]:
            r.pop(k)
        r.update(score_listing(r, C, rents))
        r.update(auction.annotate(r, AH))
        r.update(risky_penalty(r))
        r["dom"] = dom_today(r)
        if FL:
            r["city_flags"] = FL.flags(r)
    meta.update({"updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "county_data": C.built})
    json.dump(state, open(ST / "listings.json", "w"), indent=0, default=str)

    # rent to-do for the next Claude run
    R = {**CFG["rent"], **MK.get("rent", {})}  # a city without HUD ZIP rents looks up every scored house
    todo = []
    for z, r in L.items():
        if r.get("status") != "active" or r.get("flip_profit") is None or r["flip_profit"] < R["todo_min_flip_profit"]:
            continue
        have = rents.get(z)
        if have and have.get("date") and (TODAY - dt.date.fromisoformat(have["date"])).days < R["refresh_days"]:
            continue
        todo.append({"zpid": z, "query": query_addr(r), "flip_profit": r["flip_profit"]})
    todo.sort(key=lambda t: -t["flip_profit"])
    json.dump(todo[:R["todo_max_per_run"]], open(ST / "rent_todo.json", "w"), indent=0)

    # seller motivation (scripts/motivation.py); kept on gone listings as it was when they left (acceptance model)
    for z, r in L.items():
        r.update(broker.add_motivation(r, BR.get(z), TODAY))

    # market area (CRM AreaInsight key) for listings scored before area_name existed, gone ones included
    for z, r in L.items():
        p = C.P.get(r.get("parid")) if r.get("parid") else None
        if MK["areas"] and p and not r.get("area_name"):
            xy = (C.XY.get(r["parid"]) if getattr(C, "XY", None) else None) or (r.get("lat"), r.get("lng"))
            r["area_name"] = area_key(p, xy)

    # CRM payload: every listing, gone ones included (the page shows the last 45 days of gone by default)
    show = []
    for z, r in L.items():
        # the page works out days on market from dom_floor; city_flags isn't sent until the CRM's tables keep the cities apart
        p = {k: v for k, v in r.items() if v is not None and k not in ("dom", "city_flags")}
        p["address"] = r.get("line1")
        if not market.DEFAULT:
            p["market"] = market.KEY
        p["list_price"] = r.get("price")
        drops = [h["price"] for h in r.get("price_history", [])]
        p["price_drop_total"] = (max(drops) - r["price"]) if drops and r.get("price") else 0
        show.append(p)
    active = [p for p in show if p["status"] == "active"]
    payload = {"run": {"updated_at": meta["updated_at"], "last_sweep": meta.get("last_sweep"), "county_data": C.built,
                       "active": len(active), "gone": len(show) - len(active),
                       "scored": sum(1 for p in active if p.get("priority_score") is not None),
                       "new_today": sum(1 for e in events if e[0] == "new")
                       + (((load(ST / "crm.json", {}).get("run") or {}).get("new_today") or 0) if "--rescore" in sys.argv else 0)},
               "listings": show}
    json.dump(payload, open(ST / "crm.json", "w"), indent=0, default=str)

    # alerts
    A = CFG["alerts"]
    hits = []
    for kind, z in dict.fromkeys(events):
        r = L.get(z)
        if not r or r.get("status") != "active":
            continue
        if (r.get("price") or 0) < CFG["buy_box"].get("hide_under", 0):
            continue
        if not (r.get("sqft") or 0) > 0 and not (r.get("county_sqft") or 0) > 0 and not (r.get("beds") or 0) > 0:
            continue  # land (no living area, no bedrooms): hidden on the page by default
        good = (r.get("priority_score") or 0) >= A["min_priority"] or (r.get("brrrr_cash_left") is not None and r["brrrr_cash_left"] <= 0) \
            or (r.get("flip_profit") or 0) >= 30000
        if good and not (kind == "drop" and (before.get(z) or 0) >= A["min_priority"]):
            hits.append((kind, r))
    if hits and MK["alerts"]:
        label = {"new": "New", "drop": "Price drop", "back": "Back on market"}
        rows = "".join(
            f"<tr><td>{label[k]}</td><td><b>{r.get('priority_score') if r.get('priority_score') is not None else '-'}</b></td>"
            f"<td><a href=\"{r.get('url')}\">{r.get('line1')}, {r.get('city')}</a></td><td>${r['price']:,.0f}</td>"
            f"<td>{r.get('beds') or '?'} bd / {r.get('sqft') or '?'} sqft</td><td>${r.get('arv') or 0:,.0f}{'' if not r.get('needs_arv') else ' (check)'}</td>"
            f"<td>${r.get('flip_profit') or 0:,.0f}</td><td>{'' if r.get('brrrr_cash_left') is None else '$' + format(r['brrrr_cash_left'], ',.0f')}</td>"
            f"<td>{'Yes' if r.get('flips_work') else ''}</td><td>{r.get('dom') if r.get('dom') is not None else ''}</td></tr>"
            for k, r in sorted(hits, key=lambda h: -(h[1].get("priority_score") or 0)))
        html = (f"<div style=\"font-family:Arial,sans-serif;font-size:14px\"><h2>On-market: {len(hits)} listing{'s' if len(hits) != 1 else ''} worth a look</h2>"
                "<p>Scored at 90% of list with the county ARV. Open the CRM's On-Market page for the numbers.</p>"
                "<table border=\"1\" cellpadding=\"4\" cellspacing=\"0\" style=\"border-collapse:collapse;font-size:13px\">"
                "<tr style=\"background:#1F3A5F;color:#fff\"><th>Why</th><th>Priority</th><th>Listing</th><th>List</th><th>Size</th><th>ARV</th>"
                "<th>Flip profit</th><th>BRRRR left</th><th>Flips work</th><th>Days on market</th></tr>" + rows + "</table>"
                "<p><a href=\"https://create-if-crm.base44.app/on-market\">Open the On-Market page</a></p></div>")
        json.dump({"subject": f"On-market: {len(hits)} listing{'s' if len(hits) != 1 else ''} worth a look ({TODAY:%b %-d})", "html": html,
                   "text": f"{len(hits)} on-market listings reached the alert threshold. See the CRM On-Market page.", "attach": False,
                   "to": A["to"], "made_at": meta["updated_at"]}, open(ST / "alert_email.json", "w"), indent=1)
    print(json.dumps({**payload["run"], "events": {k: sum(1 for e in events if e[0] == k) for k in ("new", "drop", "back")},
                      "alerts": len(hits), "rent_todo": len(todo)}))


if __name__ == "__main__":
    main()
