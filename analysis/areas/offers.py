import pandas as pd, numpy as np
pd.set_option("display.width", 220); pd.set_option("display.max_rows", 200)
L = pd.read_pickle("listings_area.pkl")
A = pd.read_pickle("areas_graded.pkl")[["area", "grade"]].rename(columns={"grade": "aclass"})
L = L.merge(A, on="area", how="left")
S = L[(L.status == "Sold") & L.sale_to_ask.between(0.3, 2) & L.units.notna()].copy()
S["band"] = pd.cut(S.last_ask, [0, 50e3, 100e3, 150e3, 200e3, 350e3, 1e9], labels=["<50k", "50-100k", "100-150k", "150-200k", "200-350k", "350k+"])
S["days"] = S.days_on_market - 30  # sold date minus closing ~ days to the deal
S["dband"] = pd.cut(S.days, [-1e9, 14, 30, 60, 90, 180, 1e9], labels=["<2 wk", "2-4 wk", "1-2 mo", "2-3 mo", "3-6 mo", "6 mo+"])
S["cutg"] = pd.cut(S.price_cuts.fillna(0), [-1, 0, 1, 2, 99], labels=["0", "1", "2", "3+"])
S["over"] = S.last_ask / S.fmv
S["oband"] = pd.cut(S.over, [0, 1.0, 1.5, 2.0, 3.0, 99], labels=["<=1x assessed", "1-1.5x", "1.5-2x", "2-3x", "3x+"])
S["cheap"] = S.last_ask < 150e3
def summ(g):
    r = g.sale_to_ask
    return pd.Series({"n": len(r), "median": r.median(), "p25": r.quantile(.25), "le90": (r <= .9).mean(), "le80": (r <= .8).mean(), "ge100": (r >= 1).mean(),
                      "to_orig": g.sale_to_original.median()})
def show(t, by, d=S):
    print("\n==", t); print(d.groupby(by, observed=True).apply(summ, include_groups=False).round(3).to_string())
show("price band", "band")
U = S[S.cheap]
print("\nUNDER $150k ASKING: n", len(U))
show("days to deal (<150k)", "dband", U)
show("cuts (<150k)", "cutg", U)
show("units (<150k)", "units", U)
show("assessor condition (<150k)", "cond", U[U.cond.isin(["POOR", "FAIR", "AVERAGE", "GOOD", "VERY GOOD", "EXCELLENT", "UNSOUND", "VERY POOR"])])
show("ask vs assessed (<150k)", "oband", U)
show("area class (<150k)", "aclass", U)
show("sold month (all)", S.sold_date.str[:7])
show("sold month (<150k)", U.sold_date.str[:7], U)
show("days to deal x price (2 groups)", ["cheap", "dband"])
# pending -> back on market, prior relist
print("\nback_on_market sold:", S.back_on_market.sum())
# active market
Act = L[L.status.isin(["Active", "Contingent", "Sale Pending"]) & L.units.notna()].copy()
Act["band"] = pd.cut(Act.last_ask.fillna(Act.original_price), [0, 50e3, 100e3, 150e3, 200e3, 350e3, 1e9], labels=["<50k", "50-100k", "100-150k", "150-200k", "200-350k", "350k+"])
Act["listed_days"] = (pd.Timestamp("2026-12-02") - pd.to_datetime(Act.list_date)).dt.days
Act["lband"] = pd.cut(Act.listed_days, [-1, 30, 60, 90, 180, 365, 1e9], labels=["<30d", "30-60d", "60-90d", "90-180d", "180-365d", "1yr+"])
print("\n== active: pending share by band"); print(Act.groupby("band", observed=True).apply(lambda g: pd.Series({"n": len(g), "under_contract": (g.status != "Active").mean(), "with_cut": (g.price_cuts.fillna(0) > 0).mean(), "median_cut": g.cut_pct[g.cut_pct > 0].median()}), include_groups=False).round(3).to_string())
O = Act[Act.status == "Active"]
print("\n== active open: share with a cut, by days listed"); print(O.groupby("lband", observed=True).apply(lambda g: pd.Series({"n": len(g), "with_cut": (g.price_cuts.fillna(0) > 0).mean(), "median_total_cut": g.cut_pct[g.cut_pct > 0].median(), "cuts_avg": g.price_cuts.mean()}), include_groups=False).round(3).to_string())
O.to_pickle("active_open.pkl"); S.to_pickle("sold_enriched.pkl")
