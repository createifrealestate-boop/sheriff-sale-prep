"""Safety scores for the CRM: Pittsburgh neighborhoods (police data on WPRDC, monthly) and suburbs (state/crime/ucr.json
from crime_ucr.py). Score = 100 - 0.8 person - 0.3 property - 0.2 society, each a yearly rate per 1,000 people, over three
12-month windows (50/30/20, newest first). Settings: reference/crime_config.json. Out: state/crime/scores.json, history.csv.
Usage: crime_scores.py end      print the last quarter end the city data fully covers
       crime_scores.py score    write the scores (needs ucr.json for the same end date)"""
import collections, csv, datetime as dt, io, json, statistics, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from crime_ucr import CFG, OUT, by_year, months, windows  # noqa: E402

CITY = "https://data.wprdc.org/datastore/dump/bd41992a-987a-4cca-8798-fbe1cd946b07"
POP = "https://data.wprdc.org/datastore/dump/a8414ed5-c50f-417e-bb67-82b734660da6"  # 2020 census, by neighborhood
W = CFG["weights"]
# names in the police data / census table -> names in the CRM
NAMES = {"Mount Oliver": "Mt. Oliver", "Mt. Washington": "Mount Washington", "Arlington Heights": "Arlington",
         "Spring Hill-City": "Spring Hill-City View",
         "Arlington - Arlington Heights (Combined)": "Arlington", "Central Business District (Downtown)": "Central Business District"}


def crm_name(n):
    n = (n or "").replace("\u2013", "-").strip()
    return NAMES.get(n, n)


def table(url):
    with urllib.request.urlopen(url, timeout=300) as f:
        return list(csv.DictReader(io.StringIO(f.read().decode("utf-8-sig"))))


def quarter_end(rows):
    last = max(r["ReportedDate"] for r in rows)
    y, m = int(last[:4]), int(last[5:7])
    q = m // 3 * 3 if (dt.date.fromisoformat(last) + dt.timedelta(days=4)).month != m else (m - 1) // 3 * 3
    y, q = (y, q) if q else (y - 1, 12)
    return (dt.date(y, q, 28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)


def blend(parts):
    """parts: [(weight, penalty per 1,000 a year)] -> score; weights rescaled when a window is missing."""
    return round(100 - sum(w * p for w, p in parts) / sum(w for w, _ in parts), 2)


def city(rows, wins, old):
    pop = {}
    for p in table(POP):
        pop[crm_name(p["Neighborhood"])] = float(p["2020_Total_Population"].replace(",", ""))
    n = [collections.defaultdict(collections.Counter) for _ in wins]
    tot = [0] * len(wins)
    for r in rows:
        kind = r["NIBRS_Crime_Against"]
        if kind not in W:
            continue
        for i, (a, b) in enumerate(wins):
            if a.isoformat() <= r["ReportedDate"] <= b.isoformat():
                n[i][crm_name(r["Neighborhood"])][kind] += 1
                tot[i] += 1
    yrs = [len(list(months(a, b))) / 12 for a, b in wins]
    if any(tot[i] / yrs[i] < 0.7 * tot[-1] / yrs[-1] for i in range(len(wins))):
        sys.exit(f"City data looks incomplete: {tot} incidents in {yrs} years")
    out, missing = [], [k for k in old if k not in pop]
    if missing:
        sys.exit(f"No population for {missing}")
    for name in old:
        win = [sum(W[k] * n[i][name][k] for k in W) / yrs[i] * 1000 / pop[name] for i in range(len(wins))]
        row = {"name": name, "location_type": "Pittsburgh Neighborhood", "population": int(pop[name]), "estimated": False,
               "windows": [round(100 - x, 2) for x in win],
               "source": f"Pittsburgh police incidents (WPRDC), {wins[-1][0]:%b %Y} - {wins[0][1]:%b %Y}, newest 12 months count half", "notes": None}
        if pop[name] < CFG["min_population"]:
            row.update(score=None, notes=f"Not scored: only {int(pop[name])} residents, so a per-person rate means nothing.")
        else:
            row["score"] = blend(list(zip(CFG["newest_first"], win)))
            if pop[name] < CFG["small_population"]:
                row["notes"] = f"Small area ({int(pop[name])} residents): a few incidents move this score a lot."
        if name == "Arlington":
            row["notes"] = "Includes Arlington Heights (the census reports them together)."
        out.append(row)
    ranked = sorted((r for r in out if r["score"] is not None), key=lambda r: -r["score"])
    for i, r in enumerate(ranked):
        r["rank"] = i + 1
    return out


def suburbs(ucr, wins, old):
    out = []
    for name, ori in {**CFG["agencies"], **CFG["not_in_crm_yet"]}.items():
        prev = old.get(name)
        mon, parts, rep, pens = ucr["months"].get(ori, {}), [], [], []
        known = [v for v in mon.values() if v is not None]
        med = statistics.median(known) if known else 0
        # a month counts as reported if it is there and not far below the department's normal month
        good = lambda v: v is not None and not (med >= 10 and v < 0.35 * med)
        popu = None
        for i, (a, b) in enumerate(wins):
            c = [x for x in ucr["counts"].get(ori, []) if x["window"] == i]
            g = sum(good(mon.get(f"{y}-{m:02d}")) for y, m in months(a, b))
            rep.append(g)
            need = CFG["min_months"]
            if len(c) != len(by_year(a, b)) or g < need or not c[-1].get("population"):
                pens.append(None)
                continue
            popu = popu or c[-1]["population"]
            p = sum(W[k] * x[k] for x in c for k in W) / (g / 12) * 1000 / popu
            pens.append(p)
            parts.append((CFG["newest_first"][i], p))
        row = {"name": name, "location_type": "Municipality", "population": popu, "windows": [None if p is None else round(100 - p, 2) for p in pens],
               "months_reported": rep, "in_crm": name in old}
        if pens and pens[0] is not None:
            shared = CFG["shared_departments"].get(ori)
            n = [f"{shared} reports its towns together, so they share this score."] if shared else []
            total = [len(list(months(a, b))) for a, b in wins]
            if rep != total:
                n.append(f"Months reported, newest 12 first: {', '.join(f'{r} of {t}' for r, t in zip(rep, total))}; yearly rates use only those months.")
            row.update(score=blend(parts), estimated=False, notes=" ".join(n) or None,
                       source=f"PA UCR Offense and Arrest Summary Report, {wins[-1][0]:%b %Y} - {wins[0][1]:%b %Y}, newest 12 months count half")
        elif prev and prev.get("crime_ranking_score") is not None and prev.get("score_is_estimated"):
            row.update(score=prev["crime_ranking_score"], estimated=True, source=prev["data_source"], notes="Police department doesn't report to the state system; estimate kept.")
        else:
            row.update(score=None, estimated=False, source="No data", notes="Police department doesn't report to the state system.")
        out.append(row)
    return out


def main():
    rows = table(CITY)
    end = quarter_end(rows)
    if sys.argv[1] == "end":
        return print(end)
    ucr = json.load(open(OUT / "ucr.json"))
    if ucr["end"] != end.isoformat():
        sys.exit(f"ucr.json ends {ucr['end']}, city data {end}: run crime_ucr.py {end} first")
    if ucr["errors"]:
        sys.exit(f"Suburb pull had errors, scores not updated: {ucr['errors'][:5]}")
    wins = windows(end, len(CFG["newest_first"]))
    f = OUT / "scores.json"
    base = json.load(open(OUT / "before_2026-12.json"))["rows"]
    old = {r["neighborhood_name"]: r for r in base}
    res = city(rows, wins, [r["neighborhood_name"] for r in base if r["location_type"] != "Municipality"])
    res += suburbs(ucr, wins, {k: v for k, v in old.items() if v["location_type"] == "Municipality"})
    last = {r["name"]: r["score"] for r in json.load(open(f))["rows"]} if f.exists() else {}
    jumps = [(r["name"], last[r["name"]], r["score"]) for r in res if None not in (r["score"], last.get(r["name"]))
             and abs(r["score"] - last[r["name"]]) > 20 and (r["population"] or 0) >= 500]
    json.dump({"end": end.isoformat(), "windows": [[a.isoformat(), b.isoformat()] for a, b in wins], "weights": CFG["newest_first"],
               "built": dt.date.today().isoformat(), "big_moves": jumps, "rows": res}, open(f, "w"), indent=1, ensure_ascii=False)
    h = OUT / "history.csv"
    keep = [r for r in csv.reader(open(h))][1:] if h.exists() else []
    keep = [r for r in keep if r[0] != end.isoformat()] + [[end.isoformat(), r["name"], r["location_type"], r["score"], r["estimated"]] for r in res]
    with open(h, "w", newline="") as fh:
        csv.writer(fh).writerows([["end", "name", "type", "score", "estimated"], *keep])
    print(f"{len(res)} areas, through {end}; moved 20+ points since the last run: {jumps}")


if __name__ == "__main__":
    main()
