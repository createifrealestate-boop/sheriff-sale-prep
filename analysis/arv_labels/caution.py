"""Same caution, fairer comparison: one safety cut on version B, chosen on 2025 resales so it overshoots (10%+) no more often than today,
then read on 2026 resales. Usage: caution.py <cache dir>"""
import datetime as dt, statistics as st, sys, random
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "scripts"))
from county import County
D = Path(sys.argv[1]); F0 = {"high": 1.0, "medium": .92, "low": .85}
N, B = County(D / "now.pkl.gz"), County(D / "B.pkl.gz")
T = {}
for c in (N, B):
    for f in c.flips:
        if f["sale_d"].year >= 2025 and N.P[f["pid"]]["sqft"] and N.P[f["pid"]]["fmv"]: T[f["pid"], f["sale_d"]] = f
rows = []
for f in T.values():
    a, b = N.arv(f["pid"], when=f["sale_d"]), B.arv(f["pid"], when=f["sale_d"])
    if a.get("county_arv") and b.get("county_arv"):
        rows.append((f["sale_d"], f["sale"], a["county_arv"] * F0[a["county_arv_conf"]] / f["sale"], b["county_arv"] / f["sale"], b["county_arv_conf"]))
tr, te = [r for r in rows if r[0].year == 2025], [r for r in rows if r[0].year == 2026]
def S(x): return dict(n=len(x), miss=round(st.median(abs(v - 1) for v in x), 3), lean=round(st.median(x) - 1, 3), over10=round(sum(v > 1.1 for v in x) / len(x), 3), over20=round(sum(v > 1.2 for v in x) / len(x), 3), over30=round(sum(v > 1.3 for v in x) / len(x), 3), within10=round(sum(abs(v - 1) <= .1 for v in x) / len(x), 3))
now = lambda q: [r[2] for r in q]; b = lambda q, h, m, l: [r[3] * {"high": h, "medium": m, "low": l}[r[4]] for r in q]
goal = S(now(tr))["over10"]
print("today 2025", S(now(tr))); print("today 2026", S(now(te))); print("B, factors as today 2026", S(b(te, 1, .92, .85)))
best = []
for h in [x / 100 for x in range(88, 101)]:
    for m in [x / 100 for x in range(76, 97, 2)]:
        for l in (.80, .85, .90):
            s = S(b(tr, h, m, l))
            if s["over10"] <= goal: best.append((s["miss"], h, m, l, s))
best.sort(key=lambda t: t[0]); print("best on 2025:", best[:4])
even = next(k / 100 for k in range(100, 80, -1) if S(b(tr, k / 100, .92 * k / 100, .85 * k / 100))["over10"] <= goal)
for name, fac in (("one cut x%.2f" % even, (even, .92 * even, .85 * even)), ("best per level", best[0][1:4])):
    print(name, fac, "| 2025", S(b(tr, *fac)), "| 2026", S(b(te, *fac)))
    random.seed(2); z = [(abs(r[2] - 1), abs(v - 1)) for r, v in zip(te, b(te, *fac))]; d = []
    for _ in range(2000):
        s = random.choices(z, k=len(z)); d.append(st.median(y for _, y in s) - st.median(x for x, _ in s))
    d.sort(); print("   2026 change in typical miss, 95%:", round(d[50], 3), round(d[1949], 3))

# both versions together
print("\naverage of the two, cut chosen on 2025")
R2 = []
for f in T.values():
    a, b_ = N.arv(f["pid"], when=f["sale_d"]), B.arv(f["pid"], when=f["sale_d"])
    if a.get("county_arv") and b_.get("county_arv"):
        x, y = a["county_arv"] * F0[a["county_arv_conf"]] / f["sale"], b_["county_arv"] * F0[b_["county_arv_conf"]] / f["sale"]
        R2.append((f["sale_d"].year, x, (x + y) / 2, abs(y / x - 1)))
k = next(k / 100 for k in range(105, 80, -1) if S([r[2] * k / 100 for r in R2 if r[0] == 2025])["over10"] <= goal)
te2 = [r for r in R2 if r[0] == 2026]
print("cut", k, "| 2026 today", S([r[1] for r in te2]), "| 2026 average", S([r[2] * k for r in te2]))
random.seed(3); d = []
for _ in range(2000):
    s = random.choices(te2, k=len(te2)); d.append(st.median(abs(r[2] * k - 1) for r in s) - st.median(abs(r[1] - 1) for r in s))
d.sort(); print("change in typical miss, 95%:", round(d[50], 3), round(d[1949], 3))
for lab, q in (("agree within 10%", [r for r in R2 if r[3] <= .1]), ("10-25% apart", [r for r in R2 if .1 < r[3] <= .25]), ("25%+ apart", [r for r in R2 if r[3] > .25])):
    print(lab, "today:", S([r[1] for r in q]))
