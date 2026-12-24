"""Sheriff sale results against our numbers, and what the buyers' resales say about them.

fetch   read the Sheriff's results page, download result PDFs we don't have (or that were revised), parse them with
        scripts/parse_listing.py into analysis/results/<name>.json + .meta.json.
rows    one row per case per sale -> state/sheriff_results/rows.json, sent to the CRM by scripts/push_sheriff_results.py:
        outcome and price; whether the win held (deed recorded / came back at a later sale / waiting); our numbers REBUILT
        from county records as of the sale date (nothing sold on or after that day is used); the house's resale.
        Also state/sheriff_results/research.json + research.md: are our numbers off, or are buyers overpaying?
due     exit 0 when a sale has happened whose results we don't have yet, else 1.

The numbers we really had before a sale (Zillow based, plus the team's own max bid) live in the CRM's SheriffProperty and are
frozen onto the row by the CRM function, not here: this repo is public.

Rebuilt numbers: county ARV v2 as of the sale date with the On-Market confidence factors, rehab level x sqft from the county
condition, HUD rent x RENT_CAL, scripts/deal.py underwriting. Mild hindsight remains: assessments, condition, size, millage and
HUD rents are today's.

Resale test. R = the house's last market resale 60 days to 30 months after the sale
(county labels in RESALE_OK). At our own cost rules, the buyer's
"rehab room" = the rehab budget that still leaves $30k profit after paying the auction price P and selling at R:
  good        $30k+ profit even at our rehab estimate + contingency
  cheap_rehab room covers a cosmetic job ($25/sqft) but not our estimate: only worked if the rehab cost less than we assume
  thin        room under a cosmetic job: short of our $30k
  asis        sold again at a small markup (under 1.4x or $25k), so probably no real rehab: a quick resale, not a flip
  loss        a loss even with $0 rehab
Limits: only houses that resold can be judged; the real rehab spend is not public.

Usage: python3 scripts/sheriff_results.py fetch|rows|due [--work DIR]   (rows needs the county cache, scripts/county.py build)
"""
import csv, datetime as dt, html, json, re, statistics as st, subprocess, sys, urllib.request
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from auction import parid, sale_date  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES, OUT = ROOT / "analysis" / "results", ROOT / "state" / "sheriff_results"
PAGE = "https://sheriffalleghenycounty.com/sheriff-sale-results/"
UA = {"User-Agent": "Mozilla/5.0 (sheriff-sale-prep)"}
RENT_CAL = 0.92            # Zillow rent / HUD SAFMR here (scripts/area_insights.py, Dec 2026)
RESALE_MIN, RESALE_MAX = 60, 913  # days
TARGET = 30000


def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90) as r:
        return r.read()


# ------------------------------------------------------------------ fetch
def posted():
    """Result PDF links, newest first. The page fills its table from a data address that is written in the page."""
    page = get(PAGE).decode("utf-8", "replace")
    m = re.search(r'"data_request_url":"([^"]+)"', page)
    if not m:
        sys.exit("results page: no table address found (the page layout changed)")
    url = html.unescape(json.loads(f'"{m.group(1)}"'))
    if not url.startswith("https://sheriffalleghenycounty.com/"):
        sys.exit("results page: table address is on another site")
    links = re.findall(r'https://sheriffalleghenycounty\.com/wp-content/uploads/[\w./-]+?\.pdf', get(url).decode("utf-8", "replace").replace("\\/", "/"))
    links = [u for u in dict.fromkeys(links) if "result" in u.lower()]
    if len(links) < 12:
        sys.exit(f"results page: only {len(links)} result links; changing nothing")
    return links


def month_key(name):
    m = re.match(r"([A-Za-z]{3})[a-z]*-(\d{4})", name)
    return f"{m.group(2)}-{dt.datetime.strptime(m.group(1).title(), '%b').month:02d}" if m else None


def fetch(work):
    work.mkdir(parents=True, exist_ok=True)
    have = {month_key(f.name): f for f in RES.glob("*.json") if not f.name.endswith(".meta.json")}
    new = []
    for u in posted():
        name = u.rsplit("/", 1)[1][:-4]
        k = month_key(name)
        old = have.get(k)
        if not k or (old and old.stem == name):
            continue
        pdf = work / f"{name}.pdf"
        pdf.write_bytes(get(u))
        if not pdf.read_bytes().startswith(b"%PDF"):
            sys.exit(f"{u} is not a PDF")
        out = work / f"{name}.json"
        r = subprocess.run([sys.executable, "-I", str(ROOT / "scripts/parse_listing.py"), str(pdf), str(out)], capture_output=True, text=True)
        meta_p = work / f"{name}.meta.json"
        meta = json.load(open(meta_p)) if meta_p.exists() else {}
        n = (meta.get("summary_count") or {}).get("total")
        if r.returncode or not meta.get("cases_parsed") or (n and n != meta["cases_parsed"]):
            sys.exit(f"{name}: parse check failed\n{r.stdout[-800:]}{r.stderr[-400:]}")
        if not sale_date(meta, out):
            sys.exit(f"{name}: no sale date")
        if old:
            old.unlink(); old.with_name(old.stem + ".meta.json").unlink(missing_ok=True)
        for f in (out, meta_p):
            (RES / f.name).write_bytes(f.read_bytes())
        new.append(name)
    print(json.dumps({"new_results": new}))


def first_monday(y, m):
    d = dt.date(y, m, 1)
    d += dt.timedelta((7 - d.weekday()) % 7)
    return d + dt.timedelta(1) if m == 9 else d  # September: the Tuesday after Labor Day


def due(today=None):
    today = today or dt.datetime.now(dt.timezone.utc).date()
    last = max(sale_date(json.load(open(f)), f) for f in RES.glob("*.meta.json"))
    y, m = (last.year, last.month + 1) if last.month < 12 else (last.year + 1, 1)
    nxt = first_monday(y, m)
    print(f"latest results: {last}; next sale about {nxt}")
    return today > nxt


# ------------------------------------------------------------------ rows
def outcome(status):
    s = (status or "").strip()
    m = re.match(r"(.*?)\s*-\s*\$([\d,]+(?:\.\d+)?)", s)
    amt = float(m.group(2).replace(",", "")) if m else None
    k = (m.group(1) if m else s).strip()
    if k.startswith("Third Party") or k == "Party":
        return "third_party", amt
    if k.startswith(("Overbid", "Cost & Tax", "PLTF Cost")):
        return "plaintiff", amt
    if "Postponed" in k or "PP Generally" in k or "(Waived)" in k:
        return "postponed", None
    if k.startswith("Stayed"):
        return "stayed", None
    if k.startswith("Money Made"):
        return "paid", None
    if k.startswith("Unsold"):
        return "unsold", None
    return "other", None


def deal_label(c):
    from crm_payload import deal_type
    return deal_type(c)[0]


def rebuild(C, c, pid, when, hud, area):
    """Our numbers as the county records would have given them the day before the sale."""
    from deal import underwrite, property_tax
    from rehab_level import level as rehab_level
    from risk import danger
    cfg = json.load(open(ROOT / "reference/onmarket_config.json"))
    p = C.P.get(pid)
    if not p or not p["sqft"]:
        return {}
    a = C.arv(pid, when=when)
    if not a.get("county_arv"):
        return {}
    conf = a["county_arv_conf"]
    arv = round(a["county_arv"] * {"high": 1.0, "medium": FACT[1], "low": FACT[0]}[conf])
    z = hud["zips"].get(p["zip"] or "")
    rent = None
    if z and p["beds"]:
        b = max(0, round(p["beds"] / p["units"]))
        rent = round((z[b] if b <= 4 else z[4] * (1 + 0.15 * (b - 4))) * p["units"] * RENT_CAL)
    rec = C.assessed_rec(pid)
    tax, note = property_tax(rec)
    lvl, _, _ = rehab_level(p["cond"], None, None, None, p["yr"])
    u = underwrite(0, arv, p["sqft"], rent, p["fmv"], None, tax, note, level=lvl)
    return {"rb_arv": arv, "rb_arv_conf": conf, "rb_rehab": u["rehab_est"], "rb_rehab_level": lvl, "rb_rent": rent,
            "rb_mao_flip": u["mao_flip_30k"], "rb_mao_brrrr": u.get("mao_brrrr_0k"), "rb_danger": danger(rec, area)[0],
            "sqft": p["sqft"], "beds": p["beds"], "year_built": p["yr"], "condition": p["cond"] or None, "assessed": p["fmv"], "units": p["units"]}


# County sale labels that hold up as real market sales. Checked against MLS sales, deeds Jul-mid Nov 2026 at $20k+: VALID 94-96% on the
# MLS, OTHER INVALID 90-94%, DUPLICATE (= a second sale of the parcel within about a year, unless the deed itself is a corrective
# deed) 69-82%, NOT ANALYZED (too recent) 73-75%, CORPORATION TRANSFER 45-55%. TIME ON MARKET is 5-8%: off-market deals.
RESALE_OK = {"VALID SALE", "OTHER INVALID SALES INDICATED", "CORRECTIVE DEED / DUPLICATE SALE", "SALE NOT ANALYZED", "CORPORATION TRANSFER"}
NOT_A_SALE = {"LOVE AND AFFECTION SALE", "MULTI-PARCEL SALE", "QUIT CLAIM", "NOT APPLICABLE", "SHERIFF SALE"}


def deeds(work):
    """{parcel: [(date, price, label, deed type)]} from the county's own yearly files (2025 on; years found by name)."""
    from county import _download
    work.mkdir(parents=True, exist_ok=True)
    pkg = json.loads(get("https://data.wprdc.org/api/3/action/package_show?id=real-estate-sales"))["result"]["resources"]
    years = {}
    for r in pkg:
        m = re.search(r"\b(20\d\d)\b", r["name"] or "")
        if m and int(m.group(1)) >= 2025 and (r.get("format") or "").upper() == "CSV" and r.get("datastore_active"):
            years[int(m.group(1))] = r["id"]
    if not {2025, 2026} <= set(years):
        sys.exit(f"county sales files not found (got {sorted(years)})")
    D, seen = defaultdict(list), set()
    for y, rid in sorted(years.items()):
        dest = work / f"deeds_{y}_{dt.date.today()}.csv"
        _download(f"https://data.wprdc.org/datastore/dump/{rid}", dest)
        for r in csv.DictReader(open(dest, newline="", encoding="utf-8", errors="replace")):
            try:
                rec = (dt.date.fromisoformat(r["SALEDATE"][:10]), float(r["PRICE"]), r["SALEDESC"], r["INSTRTYPDESC"])
            except ValueError:
                continue
            k = (r["PARID"], *rec)
            if k not in seen:
                seen.add(k); D[r["PARID"]].append(rec)
    for v in D.values():
        v.sort()
    return D


def judge(D, pid, d, price, deed, sqft, rehab):
    """The house's market resale and the buyer's rehab room at our cost rules."""
    from deal import flip_at, flip_maos, rehab_for, contingency_for
    after = [s for s in D.get(pid, []) if s[0] > (deed or d) and s[1] >= 1000 and s[2] not in NOT_A_SALE
             and "CORRECTIVE" not in s[3] and "SHERIFF" not in s[3] and "QUIT" not in s[3]]
    if not after:
        return {}
    first = after[0]
    out = {"next_sale_date": first[0].isoformat(), "next_sale_price": first[1], "next_sale_type": first[2]}
    good = [s for s in after if s[2] in RESALE_OK and RESALE_MIN <= (s[0] - d).days <= RESALE_MAX]
    if not good or not sqft:
        return out
    R = good[-1]
    out.update({"resale_date": R[0].isoformat(), "resale_price": R[1], "resale_days": (R[0] - d).days, "resale_type": R[2],
                "sales_after": len(after), "redone": R[1] >= 1.4 * price and R[1] - price >= 25000 and R[1] >= 50000})
    base = flip_at(price, R[1], 0, None)["profit"]  # profit with no rehab at all
    H = json.load(open(ROOT / "reference/deal_model.json"))["hard_money"]
    per = 1 + H["rehab_ltv"] * (H["points_pct"] / 100 + H["rate_pct"] / 1200 * H["hold_months"])  # each rehab dollar + its loan cost
    room = (base - TARGET) / per  # rehab incl. contingency that still leaves $30k
    light = rehab_for(sqft, R[1], "Cosmetic")
    out.update({"profit_no_rehab": round(base), "rehab_room": round(room), "rehab_room_sqft": round(room / sqft, 1)})
    if rehab:
        out["profit_our_rehab"] = round(flip_at(price, R[1], rehab, None)["profit"])
        out["mao_at_resale"] = flip_maos(R[1], rehab, None)[0]["mao"]
    out["verdict"] = ("loss" if base < 0 else "asis" if not out["redone"] else "good" if out.get("profit_our_rehab", -1) >= TARGET else "cheap_rehab" if room >= light else "thin")
    return out


def q(xs, f):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(f * len(xs)))]


def spearman(a, b):
    def rk(x):
        o = sorted(range(len(x)), key=lambda i: x[i]); r = [0.0] * len(x); i = 0
        while i < len(o):
            j = i
            while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2
            i = j + 1
        return r
    x, y = rk(a), rk(b)
    mx, my = st.fmean(x), st.fmean(y)
    sx, sy = sum((i - mx) ** 2 for i in x) ** .5, sum((i - my) ** 2 for i in y) ** .5
    return round(sum((i - mx) * (j - my) for i, j in zip(x, y)) / (sx * sy), 2) if sx and sy else None


def rows(work):
    from county import County
    import classify as K
    global FACT
    cfg = json.load(open(ROOT / "reference/onmarket_config.json"))
    FACT = (find(cfg, "low_conf_factor"), find(cfg, "medium_conf_factor"))
    hud = json.load(open(ROOT / "state/onmarket/hud_safmr.json"))
    area_p = ROOT / "state/area_flip_rates.json"
    area = json.load(open(area_p)) if area_p.exists() else {}
    C = County()
    D = deeds(work)
    mapping = json.load(open(ROOT / "reference/muni_map.json"))
    names = [m["municipality"] for m in json.load(open(ROOT / "reference/transfer_tax.json"))["municipalities"]]
    listed = {}
    for r in json.load(open(ROOT / "state/onmarket/listings.json"))["listings"].values():
        if r.get("status") == "active" and r.get("parid"):
            listed[r["parid"]] = r["price"]
    sales = []
    for f in sorted(RES.glob("*.json")):
        if f.name.endswith(".meta.json"):
            continue
        meta = json.load(open(f.with_name(f.stem + ".meta.json")))
        sales.append((sale_date(meta, f), meta, json.load(open(f))))
    sales.sort(key=lambda s: s[0])
    seen_on = defaultdict(set)
    for d, _, cs in sales:
        for c in cs:
            seen_on[c["case_no"]].add(d)
    latest = sales[-1][0]
    out = []
    for d, meta, cs in sales:
        for c in cs:
            c = dict(c)
            kind, price = outcome(c["status"])
            raw = c["status"]
            c["status"] = "Active" if kind in ("third_party", "plaintiff", "unsold") else raw
            K.classify(c, d, mapping, names)
            pids = [x for x in (parid(p) for p in re.split(r"\s*;\s*", c.get("parcels") or "")) if x]
            r = {"key": f"{d}|{c['sale_id']}", "sale_date": d.isoformat(), "sale_id": c["sale_id"], "case_no": c["case_no"],
                 "address": c["address"], "city": c["city"], "zip": c["zip"], "municipality": c["municipality"], "parid": pids[0] if pids else None,
                 "parcels_n": len(pids), "residential": c["residential"], "plaintiff": c["plaintiff"], "sale_category": c["sale_category"],
                 "deal_type": deal_label(c), "outcome": kind, "price": price, "status_raw": raw, "postponed_to": c.get("postponed_to"),
                 "opening_bid": c.get("opening_bid")}
            if kind in ("third_party", "plaintiff"):
                later = sorted(x for x in seen_on[c["case_no"]] if x > d)
                deed = next(((x, p) for pid in pids for x, p, t, i in D.get(pid, []) if "SHERIFF" in t + i and d <= x <= d + dt.timedelta(400)), None)
                r["held"] = "fell_through" if later else "deeded" if deed else "waiting"
                if later:
                    r["back_on"] = later[0].isoformat()
                if deed:
                    r.update({"deed_date": deed[0].isoformat(), "deed_price": deed[1]})
                if len(pids) == 1 and c["residential"]:
                    r.update(rebuild(C, c, pids[0], d, hud, area))
                    if kind == "third_party" and not later and price:
                        r.update(judge(D, pids[0], d, price, deed and deed[0], r.get("sqft"), r.get("rb_rehab")))
                        if pids[0] in listed and not r.get("resale_price"):
                            r["listed_now"] = listed[pids[0]]
            out.append({k: v for k, v in r.items() if v is not None})
    OUT.mkdir(parents=True, exist_ok=True)
    built = {"county_data": C.built, "latest_sale": latest.isoformat(), "sales": len(sales), "rows": len(out)}
    (OUT / "rows.json").write_text("{\"meta\": " + json.dumps(built) + ",\n\"rows\": [\n" + ",\n".join(json.dumps(r) for r in out) + "\n]}\n")
    res = research(out, built)
    json.dump(res, open(OUT / "research.json", "w"), indent=1)
    (OUT / "research.md").write_text(report(res))
    print(json.dumps(built)); print(report(res))


def find(o, k):
    if isinstance(o, dict):
        if k in o:
            return o[k]
        for v in o.values():
            x = find(v, k)
            if x is not None:
                return x


def best_max(r):
    return max(r["rb_mao_flip"], r.get("rb_mao_brrrr") if r.get("rb_mao_brrrr") is not None else -9e9)


SCENARIOS = [("Our rules today", 30000, 1.0, False), ("$20k profit target", 20000, 1.0, False), ("$15k profit target", 15000, 1.0, False),
             ("Rehab 25% cheaper", 30000, .75, False), ("Cash, no hard money", 30000, 1.0, True), ("Cash and $15k target", 15000, 1.0, True),
             ("Cash, $15k and rehab 25% cheaper", 15000, .75, True)]


def scenarios(W):
    """How many of these houses the flip max would have covered under other rules, and what the resold ones would really have made
    (paying the price it sold for, selling at the real resale price)."""
    import copy
    import deal
    base = copy.deepcopy(deal.M)
    out = []
    try:
        for name, target, rf, cash in SCENARIOS:
            deal.M["hard_money"].update({"points_pct": 0, "rate_pct": 0} if cash else base["hard_money"])
            deal.M["targets"]["flip_profit"] = [target]
            won = [r for r in W if deal.flip_maos(r["rb_arv"], r["rb_rehab"] * rf, None)[0]["mao"] >= r["price"]]
            pr = [deal.flip_at(r["price"], r["resale_price"], r["rb_rehab"] * rf, None)["profit"] for r in won if r.get("redone")]
            out.append({"name": name, "won": len(won), "of": len(W), "resold": len(pr), "median_profit": round(st.median(pr)) if pr else None,
                        "lost_money": sum(x < 0 for x in pr), "met_target": sum(x >= target for x in pr)})
    finally:
        deal.M.clear(); deal.M.update(base)
    return out


def research(R, meta):
    W = [r for r in R if r["outcome"] == "third_party" and r.get("held") != "fell_through" and r.get("rb_arv") and r.get("price")]
    J = [r for r in W if r.get("verdict")]
    beat = [r for r in W if best_max(r) >= r["price"]]
    lost = [r for r in J if best_max(r) < r["price"]]
    def split(rs):
        n = Counter(r["verdict"] for r in rs)
        return {"n": len(rs), **{k: n.get(k, 0) for k in ("good", "cheap_rehab", "thin", "asis", "loss")}}
    redone = [r for r in J if r["redone"]]
    err = [r["rb_arv"] / r["resale_price"] - 1 for r in redone]
    fac = {}
    for k, lab in (("rb_arv", "ARV"), ("assessed", "County assessed value"), ("rb_mao_flip", "Flip max bid"), ("rb_mao_brrrr", "BRRRR max bid"),
                   ("rb_rehab", "Rehab estimate"), ("rb_rent", "Rent"), ("sqft", "Living area"), ("rb_danger", "Danger points"), ("opening_bid", "Opening bid"),
                   ("year_built", "Year built")):
        x = [(r[k], r["price"]) for r in W if r.get(k) is not None]
        if len(x) >= 20:
            fac[lab] = {"n": len(x), "rank_corr": spearman([a for a, _ in x], [b for _, b in x])}
    old = [r for r in W if (dt.date.fromisoformat(meta["county_data"]) - dt.date.fromisoformat(r["sale_date"])).days >= 365]
    def bands():
        o = {}
        for lab, lo, hi in (("under $50k", 0, 5e4), ("$50-100k", 5e4, 1e5), ("$100-200k", 1e5, 2e5), ("$200k+", 2e5, 9e9)):
            rs = [r for r in J if lo <= r["price"] < hi]
            if rs:
                o[lab] = split(rs)
        return o
    return {**meta, "wins_valued": len(W), "flip_max_beats": sum(r["rb_mao_flip"] >= r["price"] for r in W),
            "brrrr_max_beats": sum((r.get("rb_mao_brrrr") or -9e9) >= r["price"] for r in W), "either_beats": len(beat),
            "gap_median": round(st.median(best_max(r) - r["price"] for r in W)), "price_to_arv_median": round(st.median(r["price"] / r["rb_arv"] for r in W), 3),
            "redone": {"all": split(redone), "lost": split([r for r in redone if best_max(r) < r["price"]])},
            "flip_max_at_resale_beats": {"n": len(J), "ours": sum(best_max(r) >= r["price"] for r in J), "with_true_resale": sum(r.get("mao_at_resale", -9e9) >= r["price"] for r in J)},
            "by_sale": {d: dict(Counter(r["outcome"] for r in R if r["sale_date"] == d)) for d in sorted({r["sale_date"] for r in R})},
            "scenarios": scenarios(W),
            "judged": split(J), "judged_lost": split(lost), "judged_beat": split([r for r in J if best_max(r) >= r["price"]]), "by_price": bands(),
            "year_old": {"n": len(old), "resold": sum(1 for r in old if r.get("verdict"))},
            "arv_check": {"n": len(err), "median_bias": round(st.median(err), 3), "median_miss": round(st.median(map(abs, err)), 3),
                          "over_10": round(sum(e > .1 for e in err) / len(err), 3), "under_10": round(sum(e < -.1 for e in err) / len(err), 3)} if err else None,
            "room_sqft": {"median": st.median(r["rehab_room_sqft"] for r in J), "p25": q([r["rehab_room_sqft"] for r in J], .25), "p75": q([r["rehab_room_sqft"] for r in J], .75)} if J else None,
            "our_rehab_sqft_median": round(st.median((r["rb_rehab"] + max(.1 * r["rb_rehab"], 10000)) / r["sqft"] for r in J), 1) if J else None,
            "factors": dict(sorted(fac.items(), key=lambda kv: -abs(kv[1]["rank_corr"] or 0)))}


def report(x):
    s = lambda d: f"{d['n']}: good {d['good']}, cheap rehab {d['cheap_rehab']}, thin {d['thin']}, as-is resale {d['asis']}, loss {d['loss']}"
    L = [f"# Sheriff sale research ({x['county_data']} county data, {x['sales']} sales to {x['latest_sale']})", "",
         f"Outside-buyer wins that held and could be valued from county records: {x['wins_valued']}. Our rebuilt max was at or above the price on: flip {x['flip_max_beats']}, BRRRR {x['brrrr_max_beats']}, either {x['either_beats']}.",
         f"Median better max minus price: ${x['gap_median']:,}. Median price / ARV: {x['price_to_arv_median']:.0%}.", "",
         f"- Resold and judged: {s(x['judged'])}", f"- Of those we would have lost: {s(x['judged_lost'])}", f"- Of those we would have won: {s(x['judged_beat'])}",
         f"- Of those that look renovated (1.4x+ and $25k+ over the auction): {s(x['redone']['all'])}; that we would have lost: {s(x['redone']['lost'])}",
         f"- Our max covered the price on {x['flip_max_at_resale_beats']['ours']} of {x['flip_max_at_resale_beats']['n']}; with the true resale price as ARV: {x['flip_max_at_resale_beats']['with_true_resale']}",
         f"- Sales 12+ months old: {x['year_old']['resold']} of {x['year_old']['n']} resold on the market", f"- ARV vs renovated resales: {x['arv_check']}",
         f"- Rehab room per sqft: {x['room_sqft']}; our estimate incl. contingency {x['our_rehab_sqft_median']}", "", "| price | n | good | cheap rehab | thin | as-is | loss |", "|---|---|---|---|---|---|---|"]
    L += [f"| {k} | {d['n']} | {d['good']} | {d['cheap_rehab']} | {d['thin']} | {d['asis']} | {d['loss']} |" for k, d in x["by_price"].items()]
    L += ["", "| factor | n | rank correlation with price |", "|---|---|---|"] + [f"| {k} | {v['n']} | {v['rank_corr']} |" for k, v in x["factors"].items()]
    L += ["", "| rules | would win | resold after a rehab | median real profit | met target | lost money |", "|---|---|---|---|---|---|"]
    L += [f"| {c['name']} | {c['won']} of {c['of']} | {c['resold']} | {c['median_profit']} | {c['met_target']} | {c['lost_money']} |" for c in x["scenarios"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    work = Path(sys.argv[sys.argv.index("--work") + 1]) if "--work" in sys.argv else Path("/tmp/sheriff_results")
    if cmd == "fetch":
        fetch(work)
    elif cmd == "rows":
        rows(work)
    elif cmd == "due":
        sys.exit(0 if due() else 1)
    else:
        sys.exit(__doc__)
