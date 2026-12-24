"""Test caches for the county sale label question (nothing here is used live).
Rebuilds the county sales with the deed type kept and writes one cache per labelling:
  now   as scripts/county.py does today (must reproduce the live cache)
  A     real resales labelled DUPLICATE (not a corrective/quit-claim deed), OTHER INVALID or NOT ANALYZED count as market sales
  B     A, and TIME ON MARKET (5-8% on the MLS) no longer counts as a market sale (still a real purchase)
  C     B, and CORPORATION TRANSFER counts as a market sale too
Usage: python3 analysis/arv_labels/build.py <dir with sales_*.csv> <out dir>   (needs cache/county.pkl.gz)"""
import csv, datetime as dt, gzip, pickle, sys
from collections import defaultdict
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
from county import MARKET, NOT_A_BUY, SALES, _num
src, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
d = pickle.load(gzip.open(R / "cache/county.pkl.gz"))
P = d["P"]; raw, seen = [], set()
for y in SALES:
    for r in csv.DictReader(open(src / f"sales_{y}.csv", newline="", encoding="utf-8", errors="replace")):
        price, day = _num(r["PRICE"]), r["SALEDATE"][:10]
        if r["PARID"] not in P or not price or not day: continue
        k = (r["PARID"], day, r["PRICE"], r["DEEDBOOK"], r["DEEDPAGE"])
        if k in seen: continue
        seen.add(k); raw.append((r["PARID"], dt.date.fromisoformat(day), price, r["SALEDESC"], r["INSTRTYPDESC"]))
raw.sort(key=lambda s: s[:4])
REAL = {"OTHER INVALID SALES INDICATED", "CORRECTIVE DEED / DUPLICATE SALE", "SALE NOT ANALYZED"}
def relabel(s, v):
    t, i = s[3], s[4]
    bad = "CORRECTIVE" in i or "QUIT" in i or "SHERIFF" in i
    if v == "now": return t
    if t in REAL and not bad: return "VALID SALE"
    if v == "C" and t == "CORPORATION TRANSFER" and not bad: return "VALID SALE"
    if v in "BC" and t.startswith("TIME ON MARKET"): return "OFF MARKET"
    return t
def flips(S):
    by = defaultdict(list); out = []
    for s in S: by[s[0]].append(s)
    for pid, ss in by.items():
        for i, b in enumerate(ss):
            if b[3] in NOT_A_BUY or b[2] < 3000: continue
            for r in ss[i + 1:]:
                n = (r[1] - b[1]).days
                if n < 60: continue
                if n > 548: break
                if r[3] in MARKET and r[2] >= 1.4 * b[2] and r[2] - b[2] >= 25000 and r[2] >= 50000:
                    out.append({"pid": pid, "buy_d": b[1], "buy": b[2], "buy_type": b[3], "sale_d": r[1], "sale": r[2], "days": n}); break
                if r[3] not in NOT_A_BUY: break
    return out
for v in ("now", "A", "B", "C"):
    S = [(s[0], s[1], s[2], relabel(s, v)) for s in raw]
    F = flips(S)
    pickle.dump({**d, "S": S, "flips": F}, gzip.open(out / f"{v}.pkl.gz", "wb", compresslevel=3), protocol=pickle.HIGHEST_PROTOCOL)
    print(v, "market sales", sum(s[3] in MARKET for s in S), "flips", len(F), "resold 2025+", sum(f["sale_d"].year >= 2025 for f in F))
live = {(f["pid"], f["sale_d"]) for f in d["flips"]}
print("live cache flips", len(live))
