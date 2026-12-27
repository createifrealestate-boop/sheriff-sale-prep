"""Separate re-pick in Python: filters, points and top 5 for random 2026 flips, compared with value.mjs (run with KEYS=1); plus leak checks
and the headline numbers recomputed. Usage: python3 verify.py <bt dir> <points.json> <keys json>"""
import datetime as dt, json, math, random, re, sys
import numpy as np
bt, pts, kf = sys.argv[1:4]; rows = json.load(open(f"{bt}/rows.json")); subs = {(s["parid"], s["when"]): s for s in json.load(open(f"{bt}/subs.json"))}; T = json.load(open(pts))["new"]; V = json.load(open(kf)); by = {r["key"]: r for r in rows}
ld = lambda s: dt.date.fromisoformat(s); I = lambda t, x: float(np.interp(x, [a for a, _ in t], [b for _, b in t])); nm = lambda s: re.sub(r"[^a-z]", "", (s or "").lower().replace(" school district", "").replace(" area", "").replace("city", "").replace("borough", "").replace("boro", "").replace("township", "").replace("twp", ""))
st = lambda a: re.sub(r"^[\d\s\-a-z]*?\d+[a-z]?\s+", "", str(a or "").lower()).strip()
leak = 0
for v in V:
    for p in ("page", "wide"):
        for ks in (v[p].get("keys") or {}).values():
            for k in ks: leak += by[k]["date"] >= v["when"] or by[k].get("parid") == v["parid"]
print("comps sold on or after the resale, or the house itself:", leak)
random.seed(5); same = tot = lists = 0; diff = []
for v in random.sample(V, 80):
    s = subs[(v["parid"], v["when"])]; day = ld(v["when"]) - dt.timedelta(days=1); P = T["city" if v["city"] else "suburb"]; K = T["cond"]
    for pool, R, M in (("page", .5, 6), ("wide", 1, 12)):
        C = []; lo = (dt.datetime.combine(day, dt.time(12)) - dt.timedelta(days=M * 30.44)).date().isoformat(); sq = s["sqft"]; r10 = lambda x: math.floor(x / 10 + .5) * 10
        for r in rows:
            if abs(r["lat"] - s["lat"]) > .02 or r["date"] >= v["when"] or r["date"] < lo or r.get("parid") == s["parid"] or r.get("units", 1) != s["units"] or not r.get("sqft"): continue
            d = math.hypot((r["lat"] - s["lat"]) * 69, (r["lon"] - s["lon"]) * 52.6 * math.cos(math.radians(s["lat"])) / math.cos(math.radians(40.44)))
            if d > R or r["sale_type"] not in ("valid", "unverified") or (r["source"] == "county" and str(r.get("sale_desc", "")).lower().startswith("time on market")) or (r["source"] == "county" and r["sale_type"] == "unverified" and r["date"] >= "2026-07-01"): continue
            if not r.get("parid") and d < .1 and re.search(r"\d+", r["address"] or "x0") and re.search(r"\d+", r["address"]).group() == re.search(r"\d+", s["address"]).group(): continue
            if r.get("beds") is None or abs(r["beds"] - s["beds"]) > 1 or r.get("baths") is None or not max(0, s["baths"] - 1) <= r["baths"] <= s["baths"] + 1 or not r10(sq * .8) <= r["sqft"] <= r10(sq * 1.2): continue
            C.append((r, d))
        x = sorted(r["price"] / r["fmv"] for r, _ in C if r.get("fmv")); q = lambda f: x[min(len(x) - 1, math.floor(f * (len(x) - 1)))]; hi, lw = (q(.75), q(.25)) if len(x) >= 4 else (None, None); sc = []
        for r, d in C:
            f = r["flip"] if not (r["flip"] == "asis_buy" and not (r.get("resold") or "9") < v["when"]) else ""; h = r.get("cond_hint"); u = K["unknown"]; cc = (r.get("county_cond") or "").upper()
            LV = {"renovated": 0, "high_end": .55 * u, "average": u, "needs_work": u + K["fair_add"], "distressed": K["asis"]}
            if f == "flip_resale": c = 0
            elif f == "asis_buy": c = K["asis"]
            elif h: c = (LV[h] + u) / 2
            else:
                c = u + (K["fair_add"] if cc == "FAIR" else K["poor_add"] if "POOR" in cc or cc == "UNSOUND" else 0)
                if hi is not None and r.get("fmv"): z = r["price"] / r["fmv"]; c += K["guess_hi"] if z >= hi else K["guess_lo"] if z <= lw else 0
                c = max(0, min(c, K["asis"]))
            mu, sk = nm(r.get("muni")) != nm(s["muni"]) if r.get("muni") else False, nm(r.get("school")) != nm(s["school"]) if r.get("school") else False
            fb, hb = (r["fb"] - s["fb"], (r.get("hb") or 0) - (s.get("hb") or 0)) if r.get("fb") is not None else (math.floor(abs(r["baths"] - s["baths"])), abs(r["baths"] - s["baths"]) % 1 * 2)
            y = r.get("year"); mo = (day - ld(r["date"])).days / 30.44
            t = np.interp(abs(r["beds"] - s["beds"]), range(4), P["bed"]) + np.interp(abs(fb), range(4), P["fb"]) + np.interp(abs(hb), range(4), P["hb"]) + I(P["size"], max(r["sqft"] / sq, sq / r["sqft"]) - 1) + I(P["mi"], d) + I(P["age"], abs(y - s["year"]) if y and s.get("year") else 20) \
                + P["style"] * (.5 if not r.get("style") or not s.get("style") else r["style"] != s["style"]) + (P["outside"] * (mu or sk) if v["city"] else P["school"] * sk + P["muni"] * mu) + (P["street"] if st(r["address"]) == st(s["address"]) else 0) + I(P["mo"], max(0, mo)) + c
            sc.append((t, r["key"]))
        mine = [k for _, k in sorted(sc)[:5]]; js = v[pool].get("keys", {}).get("new", []); lists += len(C) == v[pool]["n"]; tot += 1; ok = set(mine) == set(js); same += ok
        if not ok: diff.append((s["address"], pool, len(C), v[pool]["n"], len(set(mine) & set(js))))
print(f"lists of the same length: {lists} of {tot}; same top 5: {same} of {tot}"); print(diff[:12])
for p in ("page", "wide"):
    X = [v for v in V if v[p].get("today")]
    for n in ("today", "appr", "new", "mix", "new, today's condition x scale"): e = sorted(abs(v[p][n] / v["sale"] - 1) for v in X); print(p, n, len(X), round((e[len(e) // 2] + e[(len(e) - 1) // 2]) / 2, 4), "high", sum(v[p][n] > 1.1 * v["sale"] for v in X), round(sum(v[p][n] > 1.1 * v["sale"] for v in X) / len(X), 4))
