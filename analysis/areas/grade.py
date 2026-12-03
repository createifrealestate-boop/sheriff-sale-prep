"""Investor class A-D per area + cash-flow verdict. Reads areas.pkl, writes areas_graded.pkl."""
import numpy as np, pandas as pd

A = pd.read_pickle("/home/claude/analysis/areas.pkl")
A = A[A.area != "Pittsburgh: (unplaced)"].copy()


def wpct(s, w):
    """Parcel-weighted percentile (0-100) of each value within the column."""
    v = s.astype(float)
    ok = v.notna()
    order = v[ok].sort_values()
    cw = w[order.index].cumsum()
    tot = w[order.index].sum()
    pct = (cw - w[order.index] / 2) / tot * 100
    out = pd.Series(np.nan, index=s.index)
    out[order.index] = pct
    return out


w = A.parcels.astype(float)
A["p_price"] = wpct(np.log(A.sale_med), w)
A["p_income"] = wpct(A.income, w)
A["p_poverty"] = 100 - wpct(A.poverty, w)
A["p_owner"] = wpct(A.owner_occ, w)
A["p_school"] = wpct(A.school_score, w)
# crime scores are only comparable inside their own group (city blotter vs state UCR), so rank within group
A["p_crime"] = np.nan
for k in A.kind.unique():
    m = A.kind == k
    c = A.loc[m, "crime"].where(A.loc[m, "crime"] > -1000)  # Chateau / North / South Shore: tiny populations
    A.loc[m, "p_crime"] = wpct(c, w[m])
W = {"p_price": 0.30, "p_income": 0.20, "p_poverty": 0.10, "p_owner": 0.15, "p_school": 0.10, "p_crime": 0.15}
num = sum(A[k].fillna(0) * v for k, v in W.items())
den = sum(A[k].notna() * v for k, v in W.items())
A["class_score"] = num / den
A["class_pct"] = wpct(A.class_score, w)
BANDS = [(88, "A"), (75, "B+"), (60, "B"), (48, "B-"), (36, "C+"), (24, "C"), (12, "C-"), (0, "D")]
A["grade"] = A.class_pct.map(lambda p: next(g for t, g in BANDS if p >= t))
# student-rental areas: Census income and poverty read as students, not tenants
A["student_area"] = A.area.isin(["Pittsburgh: South Oakland", "Pittsburgh: Central Oakland", "Pittsburgh: West Oakland",
                                 "Pittsburgh: North Oakland"])

# ---------------- cash flow verdict
A["gap20"] = A.b_mao20 - A.buy_typ
A["rent_to_price"] = A.rent3 / A.sale_med
A["rent_vs_acs3"] = A.rent3 / A.acs_rent3
GOOD_ORDER = ["A", "B+", "B", "B-", "C+", "C", "C-", "D"]
A["grade_rank"] = A.grade.map(GOOD_ORDER.index)


def verdict(r):
    if not r.b_refi_ok:
        return "No BRRRR at area prices"
    if r.b_mao20 is None or r.b_mao20 <= 15000:
        return "Too cheap to refi"
    if r.gap20 >= 10000:
        return "Cash-flow zone"
    if r.gap20 >= -15000:
        return "Possible with a discount"
    return "Thin: buys trade above BRRRR max"


A["verdict"] = A.apply(verdict, axis=1)
A.to_pickle("/home/claude/analysis/areas_graded.pkl")
pd.set_option("display.width", 250); pd.set_option("display.max_rows", 300)
print(A.grade.value_counts().reindex(GOOD_ORDER).to_dict())
print(A.verdict.value_counts().to_dict())
cols = ["area", "grade", "class_pct", "sale_med", "income", "owner_occ", "crime", "school_niche", "verdict"]
for g in GOOD_ORDER:
    print(g, ", ".join(A[A.grade == g].sort_values("class_pct", ascending=False).area.str.replace("Pittsburgh: ", "Pgh/").tolist()[:40]))
