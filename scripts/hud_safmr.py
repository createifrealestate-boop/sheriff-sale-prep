"""Get HUD's Small Area Fair Market Rents (SAFMR: rent by ZIP code and bedroom count) for the Pittsburgh metro and save
them to state/onmarket/hud_safmr.json, used by scripts/onmarket_update.py for each listing's HUD rent.

The CRM holds the HUD User API key (secret HUD_API_KEY), so this asks the CRM's backend function hudSafmrTable for the
table (auth: CRM_API_KEY, the key push_onmarket.py uses). SAFMR = HUD's 40th-percentile gross rent (rent + utilities)
for standard units, by ZIP; the Section 8 payment standard is 90-110% of it. HUD publishes once a year (FY starts Oct 1).
Run by .github/workflows/onmarket.yml; refreshes when the file is missing or 30+ days old.
Usage: python3 scripts/hud_safmr.py [--force]
"""
import datetime as dt, json, os, sys, urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402

OUT = market.STATE_DIR / "hud_safmr.json"
FILE = market.ROOT / "reference" / "hud_safmr_fy2027.json"  # HUD's yearly SAFMR file: every metro ZIP, not only HUD's SAFMR areas
METRO = market.M["hud_metro"]
URL = os.environ.get("CRM_HUD_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/hudSafmrTable"


def main():
    today = dt.date.today()
    have = json.load(open(OUT)) if OUT.exists() else {}
    if have.get("built") and (today - dt.date.fromisoformat(have["built"])).days < 30 and "--force" not in sys.argv:
        print(f"HUD SAFMR FY{have.get('fy')} checked {have['built']}; next check after 30 days")
        return
    key = os.environ.get("CRM_API_KEY", "").strip()
    if not key:
        print("::warning::CRM_API_KEY not set; cannot get HUD rents")
        return
    req = urllib.request.Request(URL, data=json.dumps({"metro": METRO}).encode(), method="POST", headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            d = json.loads(r.read())
    except Exception as e:  # noqa: BLE001
        msg = getattr(e, "read", lambda: b"")()[:300]
        print(f"::warning::HUD rents not refreshed: {e} {msg!r}; keeping FY{have.get('fy', 'none')}")
        return
    if METRO not in (d.get("area_name") or "").lower():
        # a CRM function without the metro option answers with Pittsburgh: never save that as another city's rents
        print(f"::warning::HUD rents: asked for {METRO!r}, got {d.get('area_name')!r}; keeping FY{have.get('fy', 'none')}")
        return
    zips = {z: v for z, v in (d.get("zips") or {}).items() if len(v) == 5 and all(v)}
    metro = d.get("metro") if len(d.get("metro") or []) == 5 and all(d["metro"]) else None
    source = "HUD User API via CRM hudSafmrTable"
    ref = json.load(open(FILE)) if FILE.exists() else {}
    fz = ((ref.get("areas") or {}).get(d.get("cbsa")) or {}).get("zips") or {}
    if len(zips) < market.M.get("hud_min_zips", 30) and fz and str(ref.get("fy")) == str(d.get("year") or ref.get("fy")):
        # the API gives only a metro-wide table for areas that aren't HUD SAFMR areas; HUD's yearly file still has their ZIPs
        zips, source = fz, f"{ref.get('source')} (metro table from the HUD User API)"
    if len(zips) < market.M.get("hud_min_zips", 30) and "hud_min_zips" in market.M and metro and str(d.get("smallarea_status")) != "1":
        zips = {}  # HUD publishes this metro as one table (no ZIP rents): keep the metro rents
    elif len(zips) < market.M.get("hud_min_zips", 30):
        print(f"::warning::HUD returned {len(zips)} ZIP rents (smallarea_status {d.get('smallarea_status')}, metro {d.get('metro')}); "
              f"keeping FY{have.get('fy', 'none')}")
        return
    fy = d.get("year") or (today.year + 1 if today.month >= 10 else today.year)  # HUD's year starts Oct 1
    json.dump({"fy": fy, "built": today.isoformat(), "source": source,
               "area": d.get("area_name"), "cbsa": d.get("cbsa"), "metro": d.get("metro"),
               "note": "HUD Small Area Fair Market Rents: gross rent (incl. utilities) by ZIP for 0-4 bedrooms.",
               "zips": dict(sorted(zips.items()))}, open(OUT, "w"), indent=0)
    print(f"HUD rents FY{fy}: {len(zips)} ZIPs{'' if zips else ' (one table for the metro)'} in {d.get('area_name')}")


if __name__ == "__main__":
    main()
