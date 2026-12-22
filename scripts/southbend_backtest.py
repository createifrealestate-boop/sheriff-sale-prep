"""South Bend: how close the county ARV comes to real flip resales, and how the current listings score.
Writes analysis/southbend/backtest.md. Usage: MARKET=southbend COUNTY_CACHE=cache_southbend/county.pkl.gz python3 scripts/southbend_backtest.py"""
import datetime as dt, json, statistics as st, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import county, market  # noqa: E402
from arv_backtest import run, summarize  # noqa: E402

county.MI_LON = market.M["miles_per_deg_lon"]
C = county.County()
A = county.ARV_CFG
OUT = market.ROOT / "analysis" / market.KEY
OUT.mkdir(parents=True, exist_ok=True)
FAC = {"high": 1.0, "medium": A["medium_conf_factor"], "low": A["low_conf_factor"]}
o = [f"# {market.M['label']} ARV backtest ({C.built})", "", f"size exponent {C.size_exp}; {len(C.flips)} flips since 2023", ""]
subs = [f for f in C.flips if f["sale_d"] >= dt.date(2025, 1, 1) and C.P[f["pid"]]["sqft"] and C.P[f["pid"]]["fmv"]]
for name, keep in (("all county", lambda p: True), ("South Bend city", lambda p: p["muni"] == market.M["label"])):
    rows = [r for r in run(C, [f for f in subs if keep(C.P[f["pid"]])], "v2", False)]
    ok = [r for r in rows if r.get("arv")]
    e = [r["arv"] * FAC[r["conf"]] / r["sale"] - 1 for r in ok]
    if not e:
        continue
    o.append(f"**{name}**: {len(rows)} flip resales since 2025, {len(ok)} valued. As scored: median miss {st.median(map(abs, e)):.1%}, "
             f"median bias {st.median(e):+.1%}, over by 10%+ on {sum(x > .1 for x in e) / len(e):.0%}, over by 20%+ on {sum(x > .2 for x in e) / len(e):.0%}")
    s = summarize(rows)
    for g in ("by_conf", "by_path", "by_price", "by_size", "by_radius"):
        o.append(f"- {g}: " + "; ".join(f"{k} n {v['n']} miss {v['median_miss']:.0%} bias {v['median_bias']:+.0%}" for k, v in s[g].items() if v.get("n")))
    o.append(f"- parts (raw): size-adjusted {s['part_size_adjusted_or_ppsf']}; price/assessed {s['part_price_to_assessed']}")
o.append("")
p = market.STATE_DIR / "listings.json"
if p.exists():
    L = [r for r in json.load(open(p))["listings"].values() if r.get("status") == "active"]
    sc = [r for r in L if r.get("priority_score") is not None]
    top = lambda r: max(r.get("mao_flip_30k") or 0, r.get("mao_brrrr_0k") or 0) / r["price"]
    q = [r["sqft"] / r["county_sqft"] for r in L if r.get("sqft") and r.get("county_sqft")]
    o += [f"**Listings**: {len(L)} active, {sum(bool(r.get('parid')) for r in L)} matched to a parcel, {len(sc)} scored; ARV confidence {Counter(r.get('county_arv_conf') for r in L)}; CHECK flags {sum(bool(r.get('county_arv_check')) for r in L)}",
          f"Zillow size / county size: median {st.median(q):.2f}, within 10% on {sum(.9 <= x <= 1.1 for x in q)} of {len(q)}" if q else "",
          f"Rehab level {Counter(r.get('rehab_level') for r in sc)}; refi passes {sum(bool(r.get('refi_ok')) for r in sc)}; HUD rent on {sum(bool(r.get('hud_rent')) for r in L)}; Coldwell Banker page on {sum(bool(r.get('broker_url')) for r in L)}",
          "Max offer (flip $30k or $0-left BRRRR) as share of asking: " + ", ".join(f"{t:.0%}+: {sum(top(r) >= t for r in sc)}" for t in (.9, .8, .7, .6)),
          "", "| listing | ask | ARV | conf | flips | rehab | max offer | why ARV |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(sc, key=top, reverse=True)[:15]:
        o.append(f"| {r['line1']} | {r['price']:,} | {r['arv']:,.0f} | {r['county_arv_conf']}{' CHECK' if r.get('county_arv_check') else ''} | {r.get('county_arv_flips')} | {r['rehab_level']} {r['rehab_est']:,.0f} | {top(r):.0%} | {r['county_arv_note']} |")
    o += ["", "Not matched: " + "; ".join(f"{r['line1']} {r['zip']}" for r in L if not r.get("parid"))]
(OUT / "backtest.md").write_text("\n".join(o) + "\n")
print("\n".join(o))
