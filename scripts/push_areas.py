"""Send an area model to the CRM (Base44 function ingestAreaInsights): every area row (AreaInsight, upsert by area_key;
areas no longer in the model are removed) and the run summary (AreaInsightRun). Chunks of 90 rows a minute apart
(Base44 allows 140 record writes a minute). Env: CRM_API_KEY.
  push_areas.py                      Pittsburgh: state/areas/ (.github/workflows/area-insights.yml)
  push_areas.py --market milwaukee   state/areas_milwaukee/ (or southbend; comps-cities.yml). Only that city's rows change.
A city is sent only when "areas" is on in reference/markets.json and the live CRM function knows the city.
--dry-run prints the rows' count and the first row, and sends nothing."""
import json, os, sys, time, urllib.error, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
URL = os.environ.get("CRM_AREAS_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/ingestAreaInsights"
IO = "interest-only"


def nz(x, nd=None):
    return None if x is None else round(x, nd) if isinstance(x, float) else x


def city_row(r, label):
    """An area_cities.py row in AreaInsight's fields. What the city model doesn't have (class, census, crime, school,
    BRRRR detail, duplex) is left out, so it stays blank in the CRM."""
    a = r["area"]
    town = not a.startswith("South Bend: ") if r["market"] == "southbend" else False
    fixed = r.get("refi_fixed")
    if fixed is None:  # rows built before refi_fixed existed: known only when the refi fails or the best loan is a fixed one
        fixed = False if not r["refi_ok"] else True if IO not in (r.get("refi_loan") or IO) else None
    rent, tax = r.get("rent3"), r.get("tax_med")
    sweep = bool(r.get("sweep_sold_6m") or r.get("sweep_open"))
    return {
        "area_key": a, "name": a.replace("South Bend: ", ""), "kind": "Municipality" if town else f"{label} neighborhood",
        "verdict": r["verdict"], "refi_any": r["refi_ok"], "refi_fixed": fixed,
        "low_buy": nz(r["low_buy"]), "low_buy_src": r["low_buy_src"], "sale_p20": nz(r["sale_p20"]), "sale_med": nz(r["sale_med"]),
        "sale_p75": nz(r["sale_p75"]), "arv": nz(r["arv"]), "arv_src": r["arv_src"], "sqft_med": nz(r["sqft_med"]),
        "rent3": rent, "safmr3": r.get("hud3"), "tax_med": nz(tax),
        "tax_to_rent": round(tax / 12 / rent, 4) if tax and rent else None, "rent_to_arv": round(rent / r["arv"], 4) if rent and r["arv"] else None,
        "rent_to_sale": round(rent / r["sale_med"], 4) if rent and r["sale_med"] else None,
        "cf_refi": r.get("cash_flow"), "max_any_med": r.get("max_buy") if r["refi_ok"] else None, "max_fixed_med": r.get("max_buy_fixed"),
        "sales_12m": r["sales_12m"], "sold_under_max_12m": r["sold_under_max_12m"], "sales_30m": r["sales_30m"],
        "flips_n": r["flips_n"], "flip_buy_med": nz(r["flip_buy_med"]), "flip_sale_med": nz(r["flip_sale_med"]),
        "cb_sold": r["sweep_sold_6m"] if sweep else None, "cb_sale_to_ask": r["sweep_sale_to_ask"], "cb_days": r["sweep_days"],
        "cb_active": r.get("sweep_active") if sweep else None,
        "cb_pending": r["sweep_open"] - r["sweep_active"] if sweep and r.get("sweep_active") is not None else None,
        "months_supply": r["months_supply"],
        "owner_occ": r["owner_occ"], "multi_share": r["multi_share"], "year_built": nz(r["year_built"]), "homes": r["homes"],
    }


def load(mk, label):
    if mk == "pittsburgh":
        return json.load(open(ROOT / "state/areas/areas.json")), json.load(open(ROOT / "state/areas/summary.json"))
    d = json.load(open(ROOT / f"state/areas_{mk}/areas.json"))
    m, rows = d["meta"], [city_row(r, label) for r in d["areas"]]
    if len({r["area_key"] for r in rows}) != len(rows):
        sys.exit("two areas share a key; nothing sent")
    return rows, {"run_date": m["built"], "county_data": m["records"], "areas": len(rows), "zillow_rent_cal": m["zillow_to_hud"],
                  "sweep_sold": sum(r["sweep_sold_6m"] for r in d["areas"]),
                  "windows": {"county_sales_from": m["windows"]["sales_from"], "flips_from": m["windows"]["flips_from"]}}


def post(body, key):
    req = urllib.request.Request(URL, data=json.dumps(body, default=str).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        sys.exit(f"CRM update failed: HTTP {e.code} {e.read()[:500]!r}")


def main():
    mk = sys.argv[sys.argv.index("--market") + 1] if "--market" in sys.argv else "pittsburgh"
    M = json.load(open(ROOT / "reference/markets.json")).get(mk)
    if mk.startswith("_") or not M:
        sys.exit(f"unknown market {mk!r}")
    rows, summary = load(mk, M["label"])
    if "--dry-run" in sys.argv:
        return print(len(rows), json.dumps(rows[0]), json.dumps(summary)[:600])
    if not M["areas"]:
        return print(f"::notice::areas are not switched on for {M['label']} (reference/markets.json); nothing sent")
    key = os.environ.get("CRM_API_KEY", "").strip()
    if not key:
        return print("::notice::CRM_API_KEY secret not set; skipping the CRM update.")
    scope = {} if mk == "pittsburgh" else {"market": mk}
    if scope and mk not in (post({**scope, "areas": []}, key).get("markets") or []):
        # an older CRM function would file these rows under Pittsburgh
        return print(f"::warning::the CRM is not ready for {M['label']} areas yet; nothing sent")
    tot = {"created": 0, "updated": 0, "removed": 0}
    chunks = [rows[i:i + 90] for i in range(0, len(rows), 90)]
    for i, ch in enumerate(chunks):
        last = i == len(chunks) - 1
        if i:
            time.sleep(62)
        res = post({**scope, "run_date": summary["run_date"], "areas": ch,
                    **({"summary": summary, "keep_keys": [r["area_key"] for r in rows]} if last else {})}, key)
        if not res.get("ok"):
            sys.exit(f"CRM update failed: {res}")
        for k in tot:
            tot[k] += res.get(k) or 0
    print("CRM area update:", json.dumps({"market": mk, "sent": len(rows), **tot}))


if __name__ == "__main__":
    main()
