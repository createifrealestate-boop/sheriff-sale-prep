"""Milwaukee city data -> per-neighborhood crime, flip rates and area figures (nothing here goes to the CRM or touches
Pittsburgh). Inputs: the files scripts/citydata.py saves in state/citydata/milwaukee/. Needs scipy, shapely, numpy.

  points   every parcel's neighborhood and location -> parcel_points.csv.gz (needs the city records cache: COUNTY_CACHE)
  crime    offenses per neighborhood per year, rates per 1,000 residents, score on a Milwaukee-only scale -> crime_scores.json|csv
  flips    how often cheap buys get flipped, with the non-market deeds MPROP shows, and what MPROP misses -> flip_rates.json
           (needs the city records cache: COUNTY_CACHE)
  areas    vacancy, permits, back taxes and flips per neighborhood, and whether permits track flips -> neighborhoods.json|csv
           (needs flips to have run, and the cache)
Usage: MARKET=milwaukee COUNTY_CACHE=cache_milwaukee/county.pkl.gz python3 scripts/milwaukee_city.py points crime flips areas
"""
import csv, datetime as dt, gzip, json, math, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import city_flags as CF  # noqa: E402
import citydata as CD  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "state" / "citydata" / "milwaukee"
CRIME = json.load(open(ROOT / "reference" / "crime_config.json"))
RISK = json.load(open(ROOT / "reference" / "risk_config.json"))["area"]
KM_LAT, KM_LON = 111.0, 81.3  # at Milwaukee's latitude
FAR_KM = 0.6

# NIBRS offense codes by what the crime is against (FBI). 09C (justifiable homicide) is not a crime; 999 is not a NIBRS code.
KIND = {**{c: "Person" for c in "09A 09B 100 11A 11B 11C 11D 13A 13B 13C 36A 36B 64A 64B".split()},
        **{c: "Property" for c in "120 200 210 220 23A 23B 23C 23D 23E 23F 23G 23H 240 250 26A 26B 26C 26D 26E 26F 26G 26H 270 280 290 510 90A".split()},
        **{c: "Society" for c in "35A 35B 370 39A 39B 39C 39D 40A 40B 40C 520 526 720 90B 90C 90D 90E 90F 90G 90H 90J 90Z".split()}}


def read(name):
    with gzip.open(D / f"{name}.csv.gz", "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def county_cache():
    import county
    return county.County()


class Hoods:
    """Neighborhood of a point: the city outline it falls in (state/areas_milwaukee/outlines.geojson, the larger
    neighborhoods), else that of the nearest home in a neighborhood without an outline, up to FAR_KM away, else None."""

    def __init__(self, homes):
        """homes: [(lat, lon, neighborhood)] of residential parcels, from the city's own neighborhood map."""
        import numpy as np
        from scipy.spatial import cKDTree
        from shapely.geometry import shape
        from shapely.strtree import STRtree
        g = json.load(open(ROOT / "state" / "areas_milwaukee" / "outlines.geojson"))["features"]
        self.names, self.polys = [f["properties"]["area_key"] for f in g], [shape(f["geometry"]) for f in g]
        self.tree = STRtree(self.polys)
        rest = [h for h in homes if h[2] not in set(self.names)]
        self.rest = [h[2] for h in rest]
        self.kd = cKDTree(np.array([(a * KM_LAT, b * KM_LON) for a, b, _ in rest]))

    def of(self, lat, lon):
        from shapely.geometry import Point
        p = Point(lon, lat)
        for i in self.tree.query(p):
            if self.polys[i].contains(p):
                return self.names[i]
        d, i = self.kd.query((lat * KM_LAT, lon * KM_LON))
        return self.rest[i] if d <= FAR_KM else None


def points():
    C = county_cache()
    nb = {k: p["nbname"].title() for k, p in C.P.items() if p.get("nbname")}
    H = Hoods([(*C.XY[k], n) for k, n in nb.items() if k in C.XY])
    n = Counter()
    with gzip.open(D / "parcel_points.csv.gz", "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["taxkey", "lat", "lon", "neighborhood", "home"])
        for k in sorted(C.XY):
            a = nb.get(k) or H.of(*C.XY[k]) or ""
            n["home" if k in nb else "other" if a else "none"] += 1
            w.writerow([k, *C.XY[k], a, 1 if k in C.P else 0])
    print("points:", dict(n))


def load_points():
    return {r["taxkey"]: (float(r["lat"]), float(r["lon"]), r["neighborhood"], r["home"] == "1") for r in read("parcel_points")}


def population(pts):
    """Census residents per neighborhood: each tract's residents spread over its homes (MPROP units), summed by neighborhood."""
    acs = json.load(open(D / "acs.json"))
    if not any(t.get("population") for t in acs["tracts"].values()):
        raise SystemExit("acs.json has no population: run scripts/citydata.py acs first")
    units, tract = Counter(), defaultdict(Counter)
    for m in read("mprop"):
        # homes, apartments and condos (groups 1-4) and mixed-use buildings (9999); unit counts elsewhere are shops, garages, hotel rooms
        if m["LAND_USE_GP"] not in ("1", "2", "3", "4") and m["LAND_USE"] != "9999":
            continue
        u, t = num(m["NR_UNITS"]), "55079" + (m["GEO_TRACT"] or "").zfill(6)
        a = (pts.get(m["TAXKEY"]) or (0, 0, ""))[2]
        if u and a:
            tract[t][a] += u
            units[a] += u
    pop, lost = Counter(), 0
    for t, r in acs["tracts"].items():
        tot = sum(tract[t].values())
        if tot:
            for a, u in tract[t].items():
                pop[a] += (r["population"] or 0) * u / tot
        elif r.get("in_city"):
            lost += r["population"] or 0
    return pop, {"source": acs["source"], "residents_placed": round(sum(pop.values())), "city_residents": acs["city"]["5553000"]["population"],
                 "in_tracts_without_homes": round(lost)}


def year_windows(end, n=3):
    out = []
    for i in range(n):
        b = dt.date(end.year - i, end.month, 1)
        b = (b + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
        a = (b.replace(day=1) + dt.timedelta(days=1)).replace(year=b.year - 1, day=1) + dt.timedelta(days=32)
        out.append((a.replace(day=1), b))
    return out


def crime():
    rows = read("crime_incidents")
    today = dt.date.today().isoformat()
    last = max(r["Incident_Date"][:10] for r in rows if r["Incident_Date"][:10] <= today)
    # like Pittsburgh's score: three 12-month years ending at the last quarter that closed 30+ days before the newest incident
    d = dt.date.fromisoformat(last) - dt.timedelta(days=30)
    q = (d.month - 1) // 3 * 3
    end = dt.date(d.year, q, 1) if q else dt.date(d.year - 1, 12, 1)
    wins = year_windows(end)
    pts = load_points()
    pop, popinfo = population(pts)
    H = Hoods([(a, b, n) for a, b, n, home in pts.values() if home and n])
    cnt = [defaultdict(Counter) for _ in wins]
    other, codes, noloc, nohood, memo = Counter(), Counter(), 0, 0, {}
    for r in rows:
        w = next((i for i, (a, b) in enumerate(wins) if a.isoformat() <= r["Incident_Date"][:10] <= b.isoformat()), None)
        if w is None:
            continue
        kinds = [KIND.get(c.strip()) for c in r["OffenseList"].split(";")]
        for c, k in zip(r["OffenseList"].split(";"), kinds):
            if not k:
                other[c.strip() or "(blank)"] += 1
        kinds = [k for k in kinds if k]
        if not r["lat"]:
            noloc += len(kinds)
            continue
        key = (r["lat"], r["lon"])
        if key not in memo:
            memo[key] = H.of(float(r["lat"]), float(r["lon"]))
        a = memo[key]
        if not a:
            nohood += len(kinds)
            continue
        for k in kinds:
            cnt[w][a][k] += 1
            codes[k] += 1
        if "90Z" in r["OffenseList"].split(";"):
            cnt[w][a]["90Z"] += r["OffenseList"].split(";").count("90Z")
    W, F = CRIME["weights"], CRIME["newest_first"]
    out = []
    for a in sorted({k for k in pop} | {k for c in cnt for k in c}):
        n = pop.get(a, 0)
        r = {"neighborhood": a, "population": round(n), "years": []}
        pen = pen_z = 0
        for i, (x, y) in enumerate(wins):
            c = cnt[i][a]
            yr = {"from": x.isoformat(), "to": y.isoformat(), **{k.lower(): c[k] for k in W}}
            if n >= CRIME["min_population"]:
                yr.update({f"{k.lower()}_per_1000": round(c[k] / n * 1000, 1) for k in W})
                pen += F[i] * sum(W[k] * c[k] for k in W) / n * 1000
                pen_z += F[i] * (sum(W[k] * c[k] for k in W) - W["Society"] * c["90Z"]) / n * 1000
            r["years"].append(yr)
        if n < CRIME["min_population"]:
            r.update(score=None, note=f"Not scored: about {round(n)} residents, so a per-person rate means nothing.")
        else:
            r["weighted_rate"], r["_z"] = round(pen, 2), pen_z
            if n < CRIME["small_population"]:
                r["note"] = f"Small area (about {round(n)} residents): a few incidents move this score a lot."
        out.append(r)
    ranked = sorted((r for r in out if "weighted_rate" in r), key=lambda r: r["weighted_rate"])
    for i, r in enumerate(ranked):
        r.update(rank=i + 1, score=round(100 * (len(ranked) - 1 - i) / (len(ranked) - 1)))
    from scipy.stats import spearmanr
    z = spearmanr([r["weighted_rate"] for r in ranked], [r.pop("_z") for r in ranked])[0]
    placed = sum(codes.values())
    meta = {"scale": "Milwaukee only: 100 = lowest weighted crime rate among Milwaukee's scored neighborhoods, 0 = highest (percentile rank). "
                     "Not comparable with the Pittsburgh scores in state/crime/.",
            "built": dt.date.today().isoformat(), "data_through": last, "years": [[a.isoformat(), b.isoformat()] for a, b in wins],
            "weights": W, "newest_first": F, "offenses_placed": placed, "offenses_by_kind": dict(codes),
            "offenses_without_location": noloc, "offenses_outside_neighborhoods": nohood, "codes_not_counted": dict(other),
            "rank_correlation_without_90Z": round(z, 3), "population": popinfo,
            "method": "Every offense listed on an incident counts once, sorted by the FBI's NIBRS crimes against person / property / society "
                      "(robbery is a property crime there; 90Z 'all other offenses' is counted as society). Rates use census residents, so areas "
                      "with many visitors and few residents read worse than they are to live in."}
    json.dump({"meta": meta, "rows": out}, open(D / "crime_scores.json", "w"), indent=1)
    with open(D / "crime_scores.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["neighborhood", "score_milwaukee_only", "rank", "population", "weighted_rate"]
                   + [f"{k.lower()}{s}_{b:%Y-%m}" for a, b in wins for k in W for s in ("", "_per_1000")] + ["note"])
        for r in sorted(out, key=lambda r: r.get("rank") or 999):
            w.writerow([r["neighborhood"], r["score"], r.get("rank"), r["population"], r.get("weighted_rate")]
                       + [y.get(f"{k.lower()}{s}") for y in r["years"] for k in W for s in ("", "_per_1000")] + [r.get("note")])
    print("crime:", json.dumps({k: meta[k] for k in ("years", "offenses_placed", "offenses_by_kind", "offenses_without_location",
                                                    "offenses_outside_neighborhoods", "codes_not_counted", "rank_correlation_without_90Z", "population")}))
    print("  scored", len(ranked), "best", [(r["neighborhood"], r["weighted_rate"]) for r in ranked[:5]],
          "worst", [(r["neighborhood"], r["weighted_rate"]) for r in ranked[-5:]])


# ---------------------------------------------------------------- flips and what MPROP misses
def day(s):
    try:
        return dt.date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


# last deeds that put a cheap house in a buyer's hands outside the open market, when a price was paid
BUYS = {"SD", "SH", "QC", "TD", "PR", "PD", "GD", "AD", "CO", "RD"}


def flips():
    """Cheap buys ($25-150k, 2023 until 18 months before the records date) and how many were flipped within 18 months.
    MPROP adds non-market buys, but only those not deeded again since, so by construction none of them can be a flip:
    the rate with them is a floor, not a better estimate."""
    import flip_cutoffs_test as FT
    C = county_cache()
    pts = load_points()
    built = dt.date.fromisoformat(C.built)
    cut, start = built - dt.timedelta(days=548), dt.date(2023, 1, 1)
    flipped = {(f["pid"], f["buy_d"]) for f in C.flips}
    home = lambda k: (C.P[k].get("nbname") or "").title()  # noqa: E731
    M, sales = {m["TAXKEY"]: m for m in read("mprop")}, defaultdict(list)
    A = defaultdict(Counter)
    for pid, d, price, desc in C.S:
        sales[pid].append((d, price))
        if 25000 <= price <= 150000 and start <= d <= cut:
            A[home(pid)]["market"] += 1
            A[home(pid)]["flipped"] += (pid, d) in flipped
    # which deed types are really open-market sales: share of each type's last deeds that the city's sales file also lists
    in_file = defaultdict(Counter)
    known = Counter()
    for k in C.P:
        m = M.get(k)
        d = day(m["CONVEY_DATE"]) if m else None
        if not d or not start <= d <= dt.date(2026, 6, 30):
            continue
        t = m["CONVEY_TYPE"] or "(blank)"
        hit = any(abs((d - s).days) <= 45 for s, _ in sales.get(k, ()))
        in_file[t]["n"] += 1
        in_file[t]["in_sales_file"] += hit
        price = num(m["CONVEY_FEE"]) / 0.003
        if t in BUYS and not hit and 25000 <= price <= 150000 and d <= cut:
            A[home(k)]["nonmarket"] += 1
            known[t] += 1
    # what "last deed only" loses, measured on sales we know happened: how many are no longer MPROP's last deed
    lost, by_year = Counter(), defaultdict(Counter)
    for pid, ss in sales.items():
        last = day(M[pid]["CONVEY_DATE"]) if pid in M else None
        for d, _ in ss:
            if last is None:
                lost["no parcel or date"] += 1
                continue
            y = by_year[d.year]
            y["sales"] += 1
            y["replaced"] += last > d + dt.timedelta(days=45)
    # the same loss applied to the non-market deeds MPROP still shows (homes, 2023 on): visible / (1 - loss) - visible
    vis, est = Counter(), Counter()
    for k in C.P:
        m = M.get(k)
        d = day(m["CONVEY_DATE"]) if m else None
        t = m["CONVEY_TYPE"] if m else ""
        if not d or d.year not in by_year or d > built or t in CD.MARKET_DEEDS:
            continue
        p = by_year[d.year]["replaced"] / by_year[d.year]["sales"]
        for g in ("all", "foreclosure") if t in CD.FORECLOSURE else ("all",):
            vis[g] += 1
            est[g] += p / (1 - p)
    sheriff = Counter(M[k]["CONVEY_DATE"][:4] for k in C.P if k in M and M[k]["CONVEY_TYPE"] in ("SD", "SH") and start <= (day(M[k]["CONVEY_DATE"]) or start - dt.timedelta(1)) <= built)
    areas = {}
    for a, c in A.items():
        n, k, x = c["market"], c["flipped"], c["nonmarket"]
        areas[a] = {"market_buys": n, "flipped": k, "rate": round(k / n, 4) if n else None, "grade": FT.grade(k / n, n) if n else "too few",
                    "nonmarket_buys_not_resold": x, "floor_rate": round(k / (n + x), 4) if n + x else None,
                    "floor_grade": FT.grade(k / (n + x), n + x) if n + x else "too few"}
    tot = {k: sum(c[k] for c in A.values()) for k in ("market", "flipped", "nonmarket")}
    s_all, s_rep = sum(y["sales"] for y in by_year.values()), sum(y["replaced"] for y in by_year.values())
    out = {"market": "milwaukee", "records_built": C.built, "window": [start.isoformat(), cut.isoformat()], "cheap_buy": "$25,000-150,000, homes of 1-4 units",
           "city": {**tot, "rate": round(tot["flipped"] / tot["market"], 4), "floor_rate": round(tot["flipped"] / (tot["market"] + tot["nonmarket"]), 4)},
           "nonmarket_buys_by_deed": dict(known.most_common()),
           "cutoffs": {k: RISK[k] for k in ("min_buys", "rare_rate", "good_rate")},
           "how_to_read": "rate = open-market buys only (use this one for the 'rarely flipped' warning). floor_rate adds the non-market buys "
                          "MPROP still shows; those were never deeded again, so none can be a flip and the rate can only fall.",
           "mprop_misses": {"known_sales": s_all, "no_longer_the_last_deed": s_rep, "share": round(s_rep / s_all, 4),
                            "by_year": {y: {**c, "share": round(c["replaced"] / c["sales"], 4)} for y, c in sorted(by_year.items())},
                            "nonmarket_deeds_shown_2023_on": vis["all"], "nonmarket_deeds_estimated_missing": round(est["all"]),
                            "foreclosure_deeds_shown_2023_on": vis["foreclosure"], "foreclosure_deeds_estimated_missing": round(est["foreclosure"]),
                            "sheriff_deeds_shown_by_year": dict(sorted(sheriff.items())),
                            "note": "Measured on the city's own sales file. The estimate assumes non-market deeds get replaced as fast as "
                                    "ordinary sales; foreclosed houses are normally resold sooner, so it is probably low: far more sheriff deeds show for the "
                                    "newest year than for earlier ones."},
           "deed_types_in_sales_file": {t: {**c, "share": round(c["in_sales_file"] / c["n"], 3)} for t, c in sorted(in_file.items(), key=lambda x: -x[1]["n"])},
           "areas": dict(sorted(areas.items(), key=lambda kv: -kv[1]["market_buys"]))}
    json.dump(out, open(D / "flip_rates.json", "w"), indent=1)
    print("flips:", json.dumps({k: out[k] for k in ("city", "nonmarket_buys_by_deed", "mprop_misses")}))
    print("  grades", Counter(v["grade"] for v in areas.values()), "floor", Counter(v["floor_grade"] for v in areas.values()))


# ---------------------------------------------------------------- neighborhoods side by side
def rank_corr(xs, ys, n=2000):
    """Spearman correlation with a bootstrap 95% interval."""
    import numpy as np
    from scipy.stats import rankdata
    x, y = np.array(xs, float), np.array(ys, float)

    def rho(a, b):
        a, b = rankdata(a), rankdata(b)
        return float(np.corrcoef(a, b)[0, 1]) if a.std() and b.std() else 0.0
    rng = np.random.default_rng(1)
    bs = [rho(x[i], y[i]) for i in (rng.integers(0, len(x), len(x)) for _ in range(n))]
    return {"rho": round(rho(x, y), 2), "ci95": [round(float(v), 2) for v in np.quantile(bs, [0.025, 0.975])], "neighborhoods": len(x)}


MIN_HOMES = 300


def areas():
    """Per neighborhood: vacancy, permits, back taxes, flips; and whether permits track flips."""
    C, pts, F = county_cache(), load_points(), CF.Flags()
    M = {m["TAXKEY"]: m for m in read("mprop")}
    rates = json.load(open(D / "flip_rates.json"))["areas"]
    score = {r["neighborhood"]: r["score"] for r in json.load(open(D / "crime_scores.json"))["rows"]}
    end = dt.date.fromisoformat(F.cat["building_permits"]["latest"])
    start = end.replace(year=end.year - 3) + dt.timedelta(days=1)  # three full years of permits
    hood = lambda k: (pts.get(k) or (0, 0, ""))[2]  # noqa: E731
    is_home = lambda k: k in M and M[k]["LAND_USE_GP"] in ("1", "2", "3", "4")  # noqa: E731
    A = defaultdict(Counter)
    for k, m in M.items():
        if is_home(k) and num(m["NR_UNITS"]) > 0:
            A[hood(k)]["homes"] += 1
    for k in F.vacant:
        A[hood(k)]["vacant_all"] += 1
        A[hood(k)]["vacant_homes"] += is_home(k)
    split, cost_split = Counter(), Counter()
    for p in F.all_permits:
        if not start.isoformat() <= p["date"] <= end.isoformat():
            continue
        split[p["type"]] += 1
        cost_split[p["type"]] += p["cost"]
        a = hood(p["keys"][0]) if p["keys"] else ""
        if not p["keys"]:
            split["(no parcel at the address)"] += 1
            cost_split["(no parcel at the address)"] += p["cost"]
        c = A[a]
        c["permits"] += 1
        c["spend"] += p["cost"]
        kind = {"Residential Alteration": "res_alteration", "Residential New Construction": "res_new", "Commercial Alteration": "com_alteration",
                "Commercial New Construction": "com_new"}[p["type"]]
        c[kind] += 1
        if kind == "res_new":
            c["res_new_spend"] += p["cost"]
    fl = [f for f in C.flips if start <= f["sale_d"] <= end]
    for f in fl:
        A[hood(f["pid"])]["flips"] += 1
    out = []
    for a, c in A.items():
        if not a:
            continue
        h = c["homes"]
        per = lambda v: round(v / h * 1000, 1) if h else None  # noqa: E731, B023
        out.append({"neighborhood": a, "homes": h, "registered_vacant": c["vacant_all"], "registered_vacant_homes": c["vacant_homes"],
                    "vacant_per_1000_homes": per(c["vacant_homes"]), "back_taxes": None, "permits": c["permits"], "permit_spend": round(c["spend"]),
                    "residential_alteration_permits": c["res_alteration"], "residential_new_permits": c["res_new"],
                    "residential_new_spend": round(c["res_new_spend"]), "commercial_permits": c["com_alteration"] + c["com_new"],
                    "alteration_permits_per_1000_homes": per(c["res_alteration"]), "flips": c["flips"], "flips_per_1000_homes": per(c["flips"]),
                    "cheap_buys": (rates.get(a) or {}).get("market_buys", 0), "cheap_buy_flip_rate": (rates.get(a) or {}).get("rate"),
                    "flip_grade": (rates.get(a) or {}).get("grade", "too few"), "crime_score_milwaukee_only": score.get(a)})
    out.sort(key=lambda r: -(r["registered_vacant_homes"]))
    big = [r for r in out if r["homes"] >= MIN_HOMES]
    col = lambda k, s=big: [r[k] or 0 for r in s]  # noqa: E731
    fr = [r for r in big if r["cheap_buys"] >= RISK["min_buys"]]
    corr = {
        "permit spend vs flips (counts)": rank_corr(col("permit_spend"), col("flips")),
        "permit spend per home vs flips per 1,000 homes": rank_corr([r["permit_spend"] / r["homes"] for r in big], col("flips_per_1000_homes")),
        "residential alteration permits vs flips, both per 1,000 homes": rank_corr(col("alteration_permits_per_1000_homes"), col("flips_per_1000_homes")),
        "residential alteration permits per 1,000 homes vs flip rate of cheap buys": rank_corr(col("alteration_permits_per_1000_homes", fr), col("cheap_buy_flip_rate", fr)),
        "vacant per 1,000 homes vs flips per 1,000 homes": rank_corr(col("vacant_per_1000_homes"), col("flips_per_1000_homes")),
        "vacant per 1,000 homes vs flip rate of cheap buys": rank_corr(col("vacant_per_1000_homes", fr), col("cheap_buy_flip_rate", fr)),
    }
    # house by house: did the flipped house pull a permit between purchase and resale? Compared with every home over the same length of time
    alt = "Residential Alteration"
    first = dt.date(2023, 1, 1)
    done = [f for f in C.flips if first <= f["buy_d"] and f["sale_d"] <= end]
    near = lambda f, t=None: [p for p in F.permits.get(f["pid"], []) if (f["buy_d"] - dt.timedelta(days=30)).isoformat() <= p["date"] <= f["sale_d"].isoformat()  # noqa: E731
                              and (t is None or p["type"] == t)]
    anyp, altp = sum(bool(near(f)) for f in done), sum(bool(near(f, alt)) for f in done)
    days = sum(f["days"] + 30 for f in done) / len(done)
    homes = [k for k in C.P]
    span = (end - first).days
    base = sum(sum(1 for p in F.permits.get(k, []) if p["date"] >= first.isoformat() and p["type"] == alt) for k in homes) / len(homes) * days / span
    # cheap buys that were not flipped, followed for the same time
    fk = {(f["pid"], f["buy_d"]) for f in C.flips}
    ctl = [(k, d) for k, d, price, _ in C.S if 25000 <= price <= 150000 and first <= d <= end - dt.timedelta(days=round(days)) and (k, d) not in fk]
    cp = sum(any((d - dt.timedelta(days=30)).isoformat() <= p["date"] <= (d + dt.timedelta(days=round(days) - 30)).isoformat() and p["type"] == alt
                 for p in F.permits.get(k, [])) for k, d in ctl)
    house = {"flips_checked": len(done), "with_any_permit": anyp, "with_residential_alteration_permit": altp, "share_any": round(anyp / len(done), 3),
             "median_days_held": sorted(f["days"] for f in done)[len(done) // 2], "expected_share_any_home": round(base, 4),
             "cheap_buys_not_flipped": len(ctl), "of_those_with_alteration_permit": cp, "share_not_flipped": round(cp / len(ctl), 4)}
    meta = {"built": dt.date.today().isoformat(), "records_built": C.built, "permit_years": [start.isoformat(), end.isoformat()],
            "vacant_as_of": F.cat["vacant_buildings"]["latest"], "min_homes_for_correlation": MIN_HOMES, "correlations": corr, "flipped_houses": house,
            "permits_by_type": dict(split), "permit_spend_by_type": {k: round(v) for k, v in cost_split.items()},
            "vacant_total": len(F.vacant), "vacant_homes": sum(r["registered_vacant_homes"] for r in out),
            "back_taxes": "not loaded: the city's delinquent-tax file was not among the files; MPROP no longer carries it",
            "listings": listing_counts()}
    json.dump({"meta": meta, "rows": out}, open(D / "neighborhoods.json", "w"), indent=1)
    with open(D / "neighborhoods.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print("areas:", json.dumps(meta, indent=1))


def listing_counts():
    L = [r for r in json.load(open(ROOT / "state/onmarket_milwaukee/listings.json"))["listings"].values() if r["status"] == "active"]
    x = [r.get("city_flags") or {} for r in L]
    return {"active": len(L), "with_flags": sum(bool(f) for f in x), "registered_vacant": sum(bool(f.get("registered_vacant")) for f in x),
            "with_permits_3y": sum(bool(f.get("permits_3y")) for f in x)}


JOBS = {"points": points, "crime": crime, "flips": flips, "areas": areas}
if __name__ == "__main__":
    import market
    if market.KEY != "milwaukee":
        sys.exit("run with MARKET=milwaukee")
    for j in sys.argv[1:]:
        JOBS[j]()
