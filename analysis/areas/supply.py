import sys, pickle, datetime as dt, pandas as pd
sys.path.insert(0, "/home/claude/sheriff-sale-prep/scripts")
import county as CO
C = CO.County(); AREA = pickle.load(open("area_map.pkl", "rb"))
A = pd.read_pickle("areas_graded.pkl").set_index("area")
LO = dt.date(2025, 12, 1)
below = {a: 0 for a in A.index}; total = {a: 0 for a in A.index}
for pid, ss in C.SP.items():
    a = AREA[pid][0]
    if a not in A.index or C.P[pid]["units"] != 1:
        continue
    for d_, price, desc in ss:
        if desc in CO.MARKET and d_ >= LO and price >= 10000:
            total[a] += 1
            m = A.at[a, "b_mao20"]
            if pd.notna(m) and A.at[a, "b_refi_ok"] and price <= m:
                below[a] += 1
A["sales_12m_sfr"] = pd.Series(total); A["sold_below_mao_12m"] = pd.Series(below)
L = pd.read_pickle("listings_area.pkl")
act = L[(L.status == "Active") & (L.units == 1)]
A["active_sfr"] = act.groupby("area").size()
m = act.merge(A[["b_mao20", "c_mao20", "b_refi_ok"]], left_on="area", right_index=True)
m = m[m.b_refi_ok == True]
A["active_below_mao"] = m[m.last_ask <= m.b_mao20].groupby("area").size()
A["active_below_cos_mao"] = m[m.last_ask <= m.c_mao20].groupby("area").size()
A = A.reset_index(); A.to_pickle("areas_graded.pkl")
c = ["area", "grade", "verdict", "b_mao20", "c_mao20", "sales_12m_sfr", "sold_below_mao_12m", "active_sfr", "active_below_mao", "active_below_cos_mao"]
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 100)
print(A[A.b_refi_ok == True].sort_values("sold_below_mao_12m", ascending=False)[c].head(40).to_string(index=False))
