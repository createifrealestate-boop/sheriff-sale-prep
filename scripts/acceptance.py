"""Acceptance model, first version (open-work item 3): how far below asking similar houses in Allegheny County sold,
and what that suggests for each active On-Market listing.

Input: state/broker_sweep/acceptance.csv (sold listings from scripts/broker_sweep.py) and state/onmarket/listings.json.
Rough by design. What a sale tells us: the seller took that price from that buyer (mostly owner-occupants with loans).
It doesn't show lower offers the seller turned down, seller credits, or cash discounts. So "X% of similar houses sold for
90% of asking or less" is a rough guide to how often a 90% offer is in range, not a promise.

Similar = same asking-price band, how long it had been listed when the deal was made, and how many price cuts.
"Days to the deal" for a sale: pending date if the sweep saw it, else sold date minus 30 days (typical closing).
Groups with fewer than MIN_N sales fall back to wider ones (price + days, then price, then all).

Outputs: state/broker_sweep/acceptance_model.json (group stats), state/broker_sweep/acceptance_report.md,
         state/broker_sweep/onmarket_acceptance.csv (one row per active On-Market listing).
Usage: python3 scripts/acceptance.py
"""
import csv, datetime as dt, json, statistics as S
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "state" / market.M["sweep"]["folder"]  # Pittsburgh: state/broker_sweep
MIN_N = 25
CLOSING_DAYS = 30
LEVELS = (0.80, 0.85, 0.90, 0.95, 1.00)
PRICE = [("under $50k", 0, 50e3), ("$50-100k", 50e3, 100e3), ("$100-200k", 100e3, 200e3), ("$200-350k", 200e3, 350e3),
         ("$350k+", 350e3, 1e12)]
DAYS = [("under 30 days", 0, 30), ("30-90 days", 30, 90), ("90-180 days", 90, 180), ("180+ days", 180, 1e9)]
HOUSES = {"House", "SingleFamilyResidence", "Residence", "Duplex", "Triplex", "Fourplex", "MultiFamilyResidence",
          "Townhouse", "TownHouse", ""}


def band(v, bands):
    if v is None:
        return None
    return next((b for b, lo, hi in bands if lo <= v < hi), None)


def cuts_group(c):
    return None if c is None else ("no cuts" if c == 0 else "1 cut" if c == 1 else "2+ cuts")


def num(x):
    try:
        return float(x) if x not in (None, "") else None
    except ValueError:
        return None


def sales(path=None):
    path = path or DIR / "acceptance.csv"
    out = []
    if not path.exists():
        return out
    for r in csv.DictReader(open(path)):
        ratio, ask = num(r.get("sale_to_ask")), num(r.get("last_ask"))
        if r.get("status") != "Sold" or not ratio or not ask or not 0.3 < ratio < 2 or (r.get("type") or "") not in HOUSES:
            continue
        days = None
        if r.get("list_date"):
            end = r.get("pending_seen") or (str(dt.date.fromisoformat(r["sold_date"]) - dt.timedelta(days=CLOSING_DAYS))
                                            if r.get("sold_date") else None)
            if end:
                days = max(0, (dt.date.fromisoformat(end) - dt.date.fromisoformat(r["list_date"])).days)
        out.append({"ratio": ratio, "price": band(ask, PRICE), "days": band(days, DAYS),
                    "cuts": cuts_group(int(num(r.get("price_cuts")))) if num(r.get("price_cuts")) is not None else None})
    return out


def stats(v):
    v = sorted(v)
    if not v:
        return {"n": 0}
    q = S.quantiles(v, n=4) if len(v) >= 4 else [v[0], S.median(v), v[-1]]
    return {"n": len(v), "median": round(S.median(v), 3), "p25": round(q[0], 3), "p75": round(q[2], 3),
            "at_or_below": {f"{int(k * 100)}": round(sum(x <= k + 1e-9 for x in v) / len(v), 3) for k in LEVELS}}


def build(rows):
    groups = {}
    keys = (("price", "days", "cuts"), ("price", "days"), ("price",), ())
    for ks in keys:
        for r in rows:
            if any(r[k] is None for k in ks):
                continue
            groups.setdefault(" / ".join(r[k] for k in ks) or "all sales", []).append(r["ratio"])
    return {g: stats(v) for g, v in groups.items()}


def lookup(model, price, days, cuts):
    for parts in ((price, days, cuts), (price, days), (price,), ()):
        if any(p is None for p in parts):
            continue
        g = " / ".join(parts) or "all sales"
        if model.get(g, {}).get("n", 0) >= MIN_N or g == "all sales":
            return g, model.get(g, {"n": 0})
    return "all sales", model.get("all sales", {"n": 0})


def for_onmarket(model, today):
    f = market.STATE_DIR / "listings.json"
    L = json.load(open(f))["listings"] if f.exists() else {}
    out = []
    for z, r in L.items():
        if r.get("status") != "active" or not r.get("price"):
            continue
        if r.get("broker_list_date"):
            days = (today - dt.date.fromisoformat(r["broker_list_date"])).days
        else:
            days = r.get("dom")
        g, s = lookup(model, band(r["price"], PRICE), band(days, DAYS), cuts_group(r.get("broker_price_cuts")))
        row = {"zpid": z, "address": f"{r.get('line1')}, {r.get('zip')}", "asking": r["price"], "days_listed": days,
               "cuts": r.get("broker_price_cuts"), "group": g, "similar_sales": s.get("n", 0)}
        if s.get("n"):
            row.update({"typical_sale_pct": s["median"], "typical_low": round(r["price"] * s["p25"]),
                        "typical_high": round(r["price"] * s["p75"]),
                        **{f"sold_at_or_below_{k}pct": v for k, v in s["at_or_below"].items()}})
        out.append(row)
    return out


def pct(x):
    return f"{x:.0%}" if isinstance(x, (int, float)) else "–"


def report(model, rows, om, today):
    def line(g):
        s = model.get(g, {"n": 0})
        if not s["n"]:
            return f"| {g} | 0 | – | – | – | – | – | – |"
        a = s["at_or_below"]
        return (f"| {g} | {s['n']} | {pct(s['median'])} | {pct(s['p25'])}–{pct(s['p75'])} | "
                + " | ".join(pct(a[k]) for k in ("80", "85", "90", "95")) + " |")
    head = ("| Group | Sales | Typical sale ÷ asking | Middle half | Sold ≤80% | ≤85% | ≤90% | ≤95% |\n"
            "|---|---|---|---|---|---|---|---|")
    md = [f"# Acceptance model (first version) — {today}", "",
          f"{len(rows):,} {market.M['sweep']['place']} house sales with full MLS history (Coldwell Banker sweep). "
          "\"Asking\" is the last list price before the deal. \"Sold ≤90%\" = share of these sales that closed at 90% "
          "of asking or less: a rough guide to how often a 90% offer is in range. Mostly regular buyers with loans; "
          "lower offers the seller turned down are not visible.", "",
          "## All sales", head, line("all sales"), "", "## By asking price", head] + [line(b) for b, _, _ in PRICE]
    md += ["", "## By days listed before the deal", head]
    md += [line(g) for g in (f"{p} / {d}" for p, _, _ in PRICE for d, _, _ in DAYS) if model.get(g, {}).get("n", 0) >= 10]
    md += ["", "## By price cuts (within price and days)", head]
    md += [line(g) for g, s in model.items() if g.count(" / ") == 2 and s["n"] >= MIN_N]
    good = sorted((r for r in om if r.get("similar_sales", 0) >= MIN_N), key=lambda r: r.get("typical_sale_pct") or 9)[:15]
    md += ["", f"## On-Market listings where sellers have taken the deepest discounts ({len(om)} active listings scored)",
           "| Listing | Asking | Days listed | Cuts | Typical sale | Typical range | Based on |", "|---|---|---|---|---|---|---|"]
    md += [f"| {r['address']} | ${r['asking']:,.0f} | {r['days_listed']} | {r['cuts']} | {pct(r['typical_sale_pct'])} | "
           f"${r['typical_low']:,}–${r['typical_high']:,} | {r['group']} ({r['similar_sales']}) |" for r in good]
    return "\n".join(md) + "\n"


def main():
    today = dt.date.today()
    rows = sales()
    model = build(rows)
    om = for_onmarket(model, today)
    DIR.mkdir(parents=True, exist_ok=True)
    json.dump({"date": today.isoformat(), "sales": len(rows), "min_n": MIN_N, "groups": model},
              open(DIR / "acceptance_model.json", "w"), indent=1)
    if om:
        keys = sorted({k for r in om for k in r}, key=lambda k: list(om[0]).index(k) if k in om[0] else 99)
        with open(DIR / "onmarket_acceptance.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            w.writerows(om)
    open(DIR / "acceptance_report.md", "w").write(report(model, rows, om, today.isoformat()))
    print(json.dumps({"sales": len(rows), "all": model.get("all sales"), "onmarket_scored": len(om)}))


if __name__ == "__main__":
    main()
