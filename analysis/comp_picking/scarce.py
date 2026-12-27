"""Step 1, Pittsburgh: what gives when close comps are scarce. Supply = usable sales within 0.5 mi, 12 months, size 20%, same district."""
import sys, statistics as st, math
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import step2
from load import county, pgh
C = county(); step2.OFF = False; S = step2.sets(C, pgh(C)); R = []
for a in S:
    near = [c for c in a["cand"] if not c["pick"] and c["mi"] <= .5 and c["mo"] <= 12 and c["f"][2] <= math.log(1.2) and c["f"][8] == 0]
    p = [c for c in a["cand"] if c["pick"]]
    if p: R.append((len(near), st.fmean(c["mi"] for c in p), st.fmean(c["mo"] for c in p), st.fmean(math.exp(c["f"][2]) - 1 for c in p), sum(c["mi"] <= .5 for c in p) / len(p)))
R.sort(); h = len(R) // 2
for t, x in (("scarce half", R[:h]), ("plenty half", R[-h:])):
    m = [st.median(r[i] for r in x) for i in (1, 2, 3)]
    print(t, "n", len(x), "supply", x[0][0], "to", x[-1][0], f"| miles {m[0]:.2f} months {m[1]:.1f} size gap {m[2]:.0%}")
