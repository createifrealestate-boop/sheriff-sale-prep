"""School district scores for Milwaukee and South Bend: a percentile WITHIN each district's own state. The three states test
differently, so a 40 in Wisconsin, a 40 in Indiana and a 40 in Pennsylvania are not the same thing; every score carries its
state's scale in words, and nothing here compares states.

Wisconsin (state/citydata/milwaukee/): the state report card's overall district score (0-100), three years. Per year: points
  above or below the average district; newest three years at 50/30/20 (as in school_scores.py); then percent of districts beaten.
Indiana (state/citydata/southbend/): 2026 ILEARN grades 3-8, share proficient in English and math weighted by students tested
  (one year only: the 2026 cut scores can't be compared with earlier years); then percent of districts beaten.
Ranked against public school districts with their own territory; charter networks (Indiana corporation ids from 9000, Wisconsin
agency types other than "Public school district") are neither scored nor counted, because a house isn't zoned to them.
The districts scored are the ones in the city's raw file (schools_report_cards.json, schools_test_results.json); the ranking
uses every district in the state (schools_statewide.json). Both come from scripts/citydata.py schools.
Out: state/schools_<market>/scores.json, sent by scripts/push_schools.py --market <market>.
Usage: python3 scripts/school_scores_cities.py [milwaukee] [southbend]"""
import bisect, datetime as dt, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "state" / "citydata"
WEIGHTS = [0.5, 0.3, 0.2]  # newest year first


def pct(d):
    o = sorted(d.values())
    return {k: 50 * (bisect.bisect_left(o, v) + bisect.bisect_right(o, v)) / len(o) for k, v in d.items()}


def number(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def wisconsin():
    raw, state = (json.load(open(RAW / "milwaukee" / f)) for f in ("schools_report_cards.json", "schools_statewide.json"))
    years = sorted(state, reverse=True)
    if len(years) != 3:
        sys.exit(f"Wisconsin: need three years, have {years}")
    dev, name, points = {}, {}, {}
    for y in years:
        v = {str(r["code"]): number(r["score"]) for r in state[y] if r["type"] == "Public school district"}
        v = {k: x for k, x in v.items() if x is not None}
        if len(v) < 350:
            sys.exit(f"Wisconsin {y}: only {len(v)} districts with a score")
        name.update({str(r["code"]): r["name"] for r in state[y] if str(r["code"]) in v and str(r["code"]) not in name})
        mean = sum(v.values()) / len(v)
        dev[y], points[y] = {k: x - mean for k, x in v.items()}, v
    W = dict(zip(years, WEIGHTS))
    blend = {}
    for k in dev[years[0]]:
        have = [y for y in years if k in dev[y]]
        blend[k] = sum(W[y] * dev[y][k] for y in have) / sum(W[y] for y in have)
    score, local = pct(blend), {str(r["District Code"]) for r in raw[years[0]]["district"]["rows"]}
    rows = [{"name": name[k], "score": round(score[k], 1), "raw": {y: points[y].get(k) for y in years}} for k in sorted(local & set(blend), key=lambda k: name[k])]
    return rows, len(blend), f"Wisconsin only: percent of {len(blend)} Wisconsin districts it beats", \
        f"Wisconsin DPI school report cards {years[2]} to {years[0]}, newest year counts half"


def indiana():
    raw, state = (json.load(open(RAW / "southbend" / f)) for f in ("schools_test_results.json", "schools_statewide.json"))
    share, corps = {}, state["corporations"]
    for k, c in corps.items():
        if int(k) < 9000 and c.get("ela_tested") and c.get("math_tested"):
            share[k] = 100 * (c["ela_proficient"] + c["math_proficient"]) / (c["ela_tested"] + c["math_tested"])
    if not 250 <= len(share) <= 320:
        sys.exit(f"Indiana: {len(share)} districts with results, expected about 290")
    score = pct(share)
    rows = [{"name": corps[k]["name"], "score": round(score[k], 1), "raw": {str(state["year"]): round(share[k], 1)}}
            for k in sorted(set(raw["corporations"]) & set(share), key=lambda k: corps[k]["name"])]
    return rows, len(share), f"Indiana only: percent of {len(share)} Indiana districts it beats", \
        f"Indiana Department of Education ILEARN {state['year']}, grades 3-8, English and math"


def main():
    for mk in sys.argv[1:] or ["milwaukee", "southbend"]:
        rows, n, scale, src = {"milwaukee": wisconsin, "southbend": indiana}[mk]()
        if not rows:
            sys.exit(f"{mk}: no local district matched")
        out = ROOT / "state" / f"schools_{mk}"
        out.mkdir(parents=True, exist_ok=True)
        json.dump({"market": mk, "built": dt.date.today().isoformat(), "districts_ranked": n, "scale": scale, "source": src, "rows": rows},
                  open(out / "scores.json", "w"), indent=1)
        print(mk, f"({scale})", [(r["name"], r["score"], r["raw"]) for r in rows])


if __name__ == "__main__":
    main()
