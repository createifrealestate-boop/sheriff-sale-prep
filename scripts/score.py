"""Preliminary deal score (0-100). A rough screen to decide what to research first -
NOT an appraisal, NOT DealScore. All assumptions live in reference/scoring_config.json.

ARV (user, 2026-12-27: one ARV across the site): the county ARV, with the On-Market page's confidence factors
(reference/onmarket_config.json arv). scripts/county.py puts it on each case first. Only a house without a county ARV
(condos, no parcel match, too few sales) uses the Zestimate, or the median of the comps' sale prices when that is lower.
The assumed winning bid stays a share of the Zillow value, because that is what the shares were measured on.

Usage: python3 -I score.py classified.json zillow_cache.json out.json
       python3 -I score.py --rescore crm_payload.json    # the GitHub workflow, after county.py sheriff added the county ARVs
Adds to every OK-to-Sell / Almost-Ready case: prelim_score (BRRRR 45 + flip 35 + data confidence 20 - penalties),
flip_score, brrrr_score, arv, rehab_est (rehab level x sqft, scripts/rehab_level.py), expected_bid, flip/BRRRR MAOs (scripts/deal.py), best refi,
transfer tax, zestimate, rent_est, score_notes. Cases without Zillow data get prelim_score = None.
"""
import json, re, statistics, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deal import underwrite, property_tax, M as DM  # noqa: E402
from risk import danger  # noqa: E402
from rehab_level import level as rehab_level  # noqa: E402

AREA_PATH = Path(__file__).resolve().parent.parent / "state" / "area_flip_rates.json"
AREA = json.load(open(AREA_PATH)) if AREA_PATH.exists() else {}

REF = Path(__file__).resolve().parent.parent / "reference"
OM = json.load(open(REF / "onmarket_config.json"))  # county ARV factors and confidence points: the same as On Market
ASSESSED_PATH = Path(__file__).resolve().parent.parent / "state" / "assessed.json"
_ASSESSED = None


def parid(c):
    """WPRDC parcel id (e.g. 0188B00264000000) of the first parcel on the listing."""
    p = (c.get("portal_parcel") or "").split(";")[0].strip()
    return p.replace("-", "") if p and p[0].isdigit() else None


def assessed_for(c):
    """County assessed value (WPRDC FAIRMARKETTOTAL) from state/assessed.json, kept by the GitHub workflow."""
    global _ASSESSED
    if _ASSESSED is None:
        _ASSESSED = json.load(open(ASSESSED_PATH)) if ASSESSED_PATH.exists() else {}
    rec = _ASSESSED.get(parid(c) or "")
    return rec.get("fmv") if rec else None


def assessed_rec(c):
    global _ASSESSED
    if _ASSESSED is None:
        _ASSESSED = json.load(open(ASSESSED_PATH)) if ASSESSED_PATH.exists() else {}
    return _ASSESSED.get(parid(c) or "")


def cache_key(c):
    addr = (c.get("address") or "").split(";")[0].strip().lower()
    return f"{addr}|{c.get('zip') or ''}"


def zillow_query(c):
    addr = (c.get("address") or "").split(";")[0].strip()
    return f"{addr}, {c.get('city') or c.get('municipality')}, PA {c.get('zip') or ''}".strip()


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def lerp(x, x0, x1):
    return clip((x - x0) / (x1 - x0), 0.0, 1.0)


def county_arv(c):
    """(ARV used, source, confidence points) from the county ARV on the case, or None. Same rule as onmarket_update.py."""
    a, conf = c.get("county_arv"), c.get("county_arv_conf")
    if not a:
        return None
    A, cp = OM["arv"], OM["score"]["confidence_points"]
    if conf == "high":
        return round(float(a), -2), "county sales (high confidence)", cp["high_10_comps"] if (c.get("county_arv_comps") or 0) >= 10 else cp["high"]
    fac = A.get(f"{conf}_conf_factor", A["low_conf_factor"])
    return round(float(a) * fac, -2), f"county sales x {fac:.0%} ({conf} confidence)", cp.get(conf, cp["low"])


def score_case(c, z, cfg):
    z = z or {}
    Z = float(z["zestimate"]) if z.get("zestimate") else None
    comps = [float(x) for x in (z.get("comp_sold") or []) if x]
    zval, zsrc = Z, "Zestimate; no county ARV"
    if Z and len(comps) >= 2 and statistics.median(comps) < Z:
        zval, zsrc = statistics.median(comps), "median of comps' sale prices; no county ARV"
    cty = county_arv(c)
    if not cty and not zval:
        return None
    arv, arv_src = cty[:2] if cty else (zval, zsrc)
    bid = float(c.get("opening_bid") or 0)
    flags_l = " | ".join(c.get("flags") or []).lower()
    cat_l = (c.get("sale_category") or "").lower()
    byt = cfg.get("win_pct_by_type")
    if byt:
        if c.get("fc_min_bid"):
            grp, pct = "free & clear", byt["free_and_clear"]
        elif cat_l.startswith("tax lien") and "court decree" in flags_l:
            grp, pct = "tax-lien decree", byt["tax_lien_decree"]
        elif cat_l.startswith("tax lien"):
            grp, pct = "tax lien", byt["tax_lien"]
        elif cat_l.startswith("mortgage"):
            grp, pct = "mortgage", byt["mortgage"]
        elif cat_l.startswith("hoa"):
            grp, pct = "HOA/condo", byt["hoa"]
        else:
            grp, pct = "other", byt["other"]
    else:
        grp, pct = "all", cfg["win_pct_of_arv"]
    base, base_name = zval, "Zillow value"
    if not zval:  # no Zestimate: shares of the county ARV, measured on the same past sales
        pct, base, base_name = cfg["win_pct_of_county_arv"][grp], arv, "county ARV"
    exp_bid = max(bid, pct * base)
    rent = float(z["rent"]) if z.get("rent") else None
    rec = assessed_rec(c)
    assessed = rec.get("fmv") if rec else None
    ptax, ptax_note = property_tax(rec)
    cond = (rec or {}).get("cond")
    # Sheriff bids are low by nature, so price vs ARV says nothing about condition here; no listing text either.
    sqft = z.get("sqft") or c.get("county_sqft")
    lvl, _, lvl_why = rehab_level(cond, None, None, None, z.get("year_built") or c.get("county_year"))
    uw = underwrite(exp_bid, arv, sqft, rent, assessed, c.get("tax_municipality"), ptax, ptax_note, level=lvl)
    dpts, dwhy = danger(rec, AREA)  # sheriff bids are low by nature, so no price-vs-ARV check here
    rehab = uw["rehab_est"]
    yld = (rent * 12 / (exp_bid + rehab)) if rent and (exp_bid + rehab) else None
    W = DM["scores"]["total_weights"]
    lo, hi = z.get("range_lo"), z.get("range_hi")
    conf = 0.0
    if cty:
        conf = cty[2] / W["confidence"]
    else:
        if lo and hi:
            conf += 0.5 * (1 - lerp((hi - lo) / Z, 0.20, 0.50))
        if len(comps) >= 3:
            conf += 0.25
        if comps and abs(Z - statistics.median(comps)) / Z <= 0.15:
            conf += 0.25

    pen, notes = 0.0, []
    pc = cfg["penalties"]
    flags = " | ".join(c.get("flags") or []).lower()
    cat = c.get("sale_category", "")
    if cat.startswith("HOA"):
        pen += pc["hoa_condo_judgment"]; notes.append(f"-{pc['hoa_condo_judgment']} HOA/condo judgment")
    if "federal tax lien" in flags or "united states is a named" in flags:
        pen += pc["federal_tax_lien"]; notes.append(f"-{pc['federal_tax_lien']} federal lien/IRS")
    if "dhs lien" in flags or "redevelopment authority" in flags:
        pen += pc["other_gov_lien"]; notes.append(f"-{pc['other_gov_lien']} govt lien")
    if "entered an appearance" in flags:
        pen += pc["defense_attorney"]; notes.append(f"-{pc['defense_attorney']} defense attorney")
    if "bankruptcy history" in flags:
        pen += pc["bankruptcy_history"]; notes.append(f"-{pc['bankruptcy_history']} bankruptcy history")
    if str(c.get("bucket_reason", "")).startswith("VERIFY"):
        pen += pc["verify_case"]; notes.append(f"-{pc['verify_case']} verify status")
    elif c.get("bucket") == "almost":
        pen += pc["almost_ready"]; notes.append(f"-{pc['almost_ready']} not fully cleared")
    if z.get("anchored") and not cty:
        pen += pc["zestimate_anchored_to_price"]; notes.append(f"-{pc['zestimate_anchored_to_price']} Zestimate tied to a listing/sale price")
    if "forfeited" in flags_l:
        notes.append("FORF: re-auction, prior winner walked away")
    bonus = 0.0
    if c.get("fc_min_bid"):
        bonus = cfg["bonuses"]["free_and_clear_order"]; notes.append(f"+{bonus:g} free & clear order")

    flip_pts = W["flip"] * uw["flip_score"] / 100
    brrrr_pts = W["brrrr"] * uw["brrrr_score"] / 100
    conf_pts = W["confidence"] * conf
    score = int(round(clip(flip_pts + brrrr_pts + conf_pts - pen + bonus + dpts, 0, 100)))
    if dwhy:
        notes.append(f"danger {dpts:+d}: " + "; ".join(dwhy))
    tt_note = (f"transfer tax ${uw['transfer_tax']:,.0f}" if uw["transfer_tax"] is not None
               else f"closing ${DM['buy_closing_flat']:,} + sheriff fee ${DM['sheriff_closing_fee']:,}, no transfer tax")
    fm = lambda k: "n/a" if uw.get(k) is None else f"${uw[k]:,.0f}"
    return {
        "prelim_score": score, "zestimate": Z, "arv": round(arv), "arv_source": arv_src, "expected_bid": round(exp_bid),
        "rent_est": rent, "gross_yield": round(yld, 3) if yld is not None else None,
        "condition": cond, "danger_points": dpts, "danger_reasons": dwhy, "rehab_level": lvl, "rehab_level_why": lvl_why,
        **uw,
        "headroom": round(uw["mao_flip_30k"] - bid),
        "score_points": {"brrrr": round(brrrr_pts, 1), "flip": round(flip_pts, 1), "confidence": round(conf_pts, 1), "penalties": -pen, "bonus": bonus, "danger": dpts},
        "score_notes": (f"ARV ${arv:,.0f} ({arv_src}); rehab ${rehab:,.0f} ({lvl}, ${uw['rehab_rate']}/sqft: {'; '.join(lvl_why)}) + ${uw['contingency']:,.0f} contingency; {tt_note}; "
                        f"assumed winning bid ${exp_bid:,.0f} ({grp}, {pct*100:.0f}% of the ${base:,.0f} {base_name} or opening bid if higher). "
                        f"At that bid: flip profit ${uw['flip_profit']:,.0f} (flip score {uw['flip_score']}); "
                        + (f"BRRRR {uw['refi_terms']}, ${uw['refi_cash_flow']:,.0f}/mo, ${uw['brrrr_cash_left']:,.0f} left in the deal (BRRRR score {uw['brrrr_score']})"
                           if uw.get("refi_ok") else f"BRRRR: {uw['refi_terms']} (BRRRR score 0)")
                        + f". MAO flip {fm('mao_flip_30k')} ($30k profit), {fm('mao_flip_45k')} ($45k), {fm('mao_flip_60k')} ($60k); "
                        + f"MAO BRRRR {fm('mao_brrrr_0k')} ($0 left), {fm('mao_brrrr_15k')} ($15k), {fm('mao_brrrr_30k')} ($30k). "
                        + f"Points: BRRRR {brrrr_pts:.0f}/{W['brrrr']}, flip {flip_pts:.0f}/{W['flip']}, confidence {conf_pts:.0f}/{W['confidence']}"
                        + ("; " + ", ".join(notes) if notes else "")),
    }


def score_sizes(c, z, cfg):
    """score_case, on one house size. When Zillow's size and the county's differ (arv_by_size, from county.py), the house is
    scored on each and the one with the lower max bid is kept. A flag says so when the sizes are over 15% apart or the max
    bids over $10,000 (Yomi, 2026-12-31)."""
    c["flags"] = [f for f in c.get("flags") or [] if not f.startswith(SIZE_FLAG)]
    sizes = c.pop("arv_by_size", None)
    if not sizes:
        return score_case(c, z, cfg)
    keys = {k for s in sizes for k in s if k.startswith("county_arv")}
    runs = []
    for s in sizes:
        t = {**{k: v for k, v in c.items() if k not in keys}, **{k: s[k] for k in keys if k in s}}
        r = score_case(t, {**(z or {}), "sqft": s["sqft"]}, cfg)
        if r:
            runs.append((max(v for v in (r.get("mao_flip_30k"), r.get("mao_brrrr_0k")) if v is not None), s, r))
    if not runs:
        return None
    mx, s, r = min(runs, key=lambda x: x[0])
    for k in keys:
        c.pop(k, None)
    c.update({k: s[k] for k in keys if k in s})
    a, b = sizes[0]["sqft"], sizes[-1]["sqft"]
    if abs(a / b - 1) <= SIZE_GAP and abs(runs[0][0] - runs[-1][0]) <= MAX_GAP:
        return {**r, "sqft": s["sqft"]}
    note = f"{SIZE_FLAG}: " + ", ".join(f"{x['from']} says {x['sqft']:,.0f} sqft (max bid {'-' if m < 0 else ''}${abs(m):,.0f})" for m, x, _ in runs) + ". Using the lower max bid."
    c["flags"] = c["flags"] + [note]
    return {**r, "sqft": s["sqft"], "score_notes": f"{note} {r['score_notes']}"}


SIZE_FLAG, SIZE_GAP, MAX_GAP = "Check the house size", 0.15, 10000
SCORED = ["prelim_score", "zestimate", "arv", "arv_source", "expected_bid", "rent_est", "gross_yield", "condition", "danger_points", "danger_reasons",
          "rehab_level", "rehab_level_why", "rehab_est", "rehab_rate", "contingency", "transfer_rate", "assessed_value", "transfer_tax",
          "flip_profit", "flip_score", "mao_flip_30k", "mao_flip_45k", "mao_flip_60k", "property_tax", "property_tax_note", "brrrr_cash_left",
          "brrrr_score", "refi_terms", "refi_cash_flow", "refi_dscr", "refi_ok", "mao_brrrr_0k", "mao_brrrr_15k", "mao_brrrr_30k", "headroom",
          "score_points", "score_notes"]


def house_facts(c):
    """Size, beds and year from the county where Zillow gave none (the popup needs the size for the rehab)."""
    for k, src in (("sqft", "county_sqft"), ("beds", "county_beds"), ("year_built", "county_year")):
        if c.get(k) is None and c.get(src):
            c[k] = c[src]


def rescore(path):
    """Score a CRM payload again after county.py added the county ARVs. Written only when everything worked."""
    cfg = json.load(open(REF / "scoring_config.json"))
    cache_p = REF.parent / "state" / "zillow_cache.json"
    cache = json.load(open(cache_p)) if cache_p.exists() else {}
    d = json.load(open(path))
    n = 0
    for p in d["properties"]:
        z = dict(cache.get(cache_key(p)) or {})
        for k, src in (("zestimate", "zestimate"), ("rent", "rent_est"), ("sqft", "sqft"), ("year_built", "year_built"),
                       ("range_lo", "range_lo"), ("range_hi", "range_hi"), ("anchored", "anchored")):
            if z.get(k) is None and p.get(src) is not None:
                z[k] = p[src]
        r = score_sizes(p, z, cfg)
        if r is None:
            continue
        for k in SCORED:
            p.pop(k, None)
        p.update({k: v for k, v in r.items() if k in SCORED and v is not None})
        if r.get("sqft"):
            p["sqft"] = r["sqft"]
        house_facts(p)
        n += p["arv_source"].startswith("county")
    d["sale"]["unscored"] = sum(1 for p in d["properties"] if p.get("prelim_score") is None)
    json.dump(d, open(path, "w"), indent=1, default=str)
    print(f"rescored: {n} of {len(d['properties'])} on the county ARV, {d['sale']['unscored']} without any ARV")


def main():
    if sys.argv[1] == "--rescore":
        return rescore(sys.argv[2])
    classified, cache_path, out = sys.argv[1:4]
    cfg = json.load(open(REF / "scoring_config.json"))
    cases = json.load(open(classified))
    cache = json.load(open(cache_path)) if Path(cache_path).exists() else {}
    n = miss = 0
    for c in cases:
        if c["bucket"] == "excluded":
            continue
        n += 1
        c["lot_sqft"] = (assessed_rec(c) or {}).get("lot")  # county lot area, square feet
        r = score_sizes(c, cache.get(cache_key(c)), cfg)
        if r is None:
            miss += 1
            c["prelim_score"] = None
            c["score_notes"] = "No county ARV and no Zestimate"
            rec = assessed_rec(c)
            c["condition"] = (rec or {}).get("cond")
            c["danger_points"], c["danger_reasons"] = danger(rec, AREA)
            c["rehab_level"], _, c["rehab_level_why"] = rehab_level(c["condition"])
        else:
            c.update(r)
            house_facts(c)
    json.dump(cases, open(out, "w"), indent=1, default=str)
    print(f"scored {n - miss} of {n} OK/Almost cases ({miss} without any ARV); "
          f"{sum(1 for c in cases if str(c.get('arv_source') or '').startswith('county'))} on the county ARV")


if __name__ == "__main__":
    main()
