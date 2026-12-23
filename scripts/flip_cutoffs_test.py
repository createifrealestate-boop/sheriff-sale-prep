"""Test the "cheap buys rarely flipped here" cut-offs (reference/risk_config.json area: rare under 1.5%, good over 8%,
30+ buys) on another market's own sales, before turning area_risk on there.

For each area (municipality, and the assessor's neighborhood), the market buys of $25k-150k from 2023 until 18 months
before the records date, and how many were flipped within 18 months (county.py's flip rule) - the same count risk.py uses.
Then a split-sample check: areas graded on the buys of the first half of the window, flip rate of their buys in the
second half. If "rare" areas keep flipping far less than "good" ones, the cut-offs carry over.

Writes state/citydata/<market>/flip_cutoffs.json. Usage: MARKET=southbend COUNTY_CACHE=... python3 scripts/flip_cutoffs_test.py
"""
import datetime as dt, json, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import county, market  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CFG = json.load(open(ROOT / "reference" / "risk_config.json"))["area"]


def grade(rate, n):
    if n < CFG["min_buys"]:
        return "too few"
    return "rare" if rate < CFG["rare_rate"] else "good" if rate > CFG["good_rate"] else "middle"


def main():
    C = county.County()
    built = dt.date.fromisoformat(C.built)
    cut = built - dt.timedelta(days=548)
    start = dt.date(2023, 1, 1)
    mid = start + (cut - start) / 2
    flipped = {(f["pid"], f["buy_d"]) for f in C.flips}
    buys = [(pid, d, (pid, d) in flipped) for pid, d, price, desc in C.S
            if desc in county.MARKET and 25000 <= price <= 150000 and start <= d <= cut and pid in C.P]
    out = {"market": market.KEY, "records_built": C.built, "window": [start.isoformat(), cut.isoformat()], "buys": len(buys),
           "flipped": sum(f for *_, f in buys), "cutoffs": {k: CFG[k] for k in ("min_buys", "rare_rate", "good_rate")}}
    out["rate"] = round(out["flipped"] / out["buys"], 4) if buys else None
    for level in ("muni", "nb"):
        n, k = defaultdict(int), defaultdict(int)
        for pid, d, f in buys:
            a = C.P[pid].get(level) or "?"
            n[a] += 1
            k[a] += f
        areas = {a: {"n": n[a], "flipped": k[a], "rate": round(k[a] / n[a], 4), "grade": grade(k[a] / n[a], n[a])} for a in n}
        cnt = defaultdict(int)
        for v in areas.values():
            cnt[v["grade"]] += 1
        # split sample: grade on the first half, measure the second half
        n1, k1, n2, k2 = (defaultdict(int) for _ in range(4))
        for pid, d, f in buys:
            a = C.P[pid].get(level) or "?"
            if d < mid:
                n1[a] += 1
                k1[a] += f
            else:
                n2[a] += 1
                k2[a] += f
        half = defaultdict(lambda: [0, 0])
        for a in n2:
            g = grade(k1[a] / n1[a], n1[a]) if n1[a] else "too few"
            half[g][0] += n2[a]
            half[g][1] += k2[a]
        out[level] = {"areas_by_grade": dict(cnt), "split_check": {g: {"later_buys": v[0], "later_flipped": v[1],
                      "later_rate": round(v[1] / v[0], 4) if v[0] else None} for g, v in half.items()},
                      "areas": dict(sorted(areas.items(), key=lambda kv: -kv[1]["n"]))}
    p = ROOT / "state" / "citydata" / market.KEY
    p.mkdir(parents=True, exist_ok=True)
    json.dump(out, open(p / "flip_cutoffs.json", "w"), indent=1)
    print(json.dumps({k: out[k] for k in ("buys", "flipped", "rate")}),
          {lv: (out[lv]["areas_by_grade"], out[lv]["split_check"]) for lv in ("muni", "nb")})


if __name__ == "__main__":
    main()
