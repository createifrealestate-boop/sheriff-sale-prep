"""House alerts on Telegram, as they come up (Yomi, 2026-12-29). Run by .github/workflows/house-alerts.yml after
every On-Market, Wholesale and Email workbook run. Sends facts to the CRM function sendHouseAlert, which words them.

  python3 scripts/house_alerts.py [--dry-run]     --dry-run prints the messages; sends and saves nothing

Listings: on-market (Pittsburgh) and wholesale houses that pass deal_watch.outstanding (our max offer at least 90% of
asking, high or medium ARV confidence, $40k+, no danger points of -15 or worse, not pending). Sent once per asking price;
a price cut sends it again, and one that stops qualifying is forgotten, so it is sent again if it comes back.
Sheriff: new free & clear / decree / High sell odds houses (state/hot_<sale date>.json), in the last 7 days before the
sale. Ones already on the list before that week are only noted, not sent.
State: state/deal_watch/telegram.json {"listing": {key: price}, "sheriff": {sale_date: [sale_id|bucket]}}. A house is
noted only after it reached someone. The emails are separate and unchanged. Env: CRM_API_KEY.
"""
import datetime as dt, json, os, sys, urllib.error, urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deal_watch  # noqa: E402
from hot import why  # noqa: E402
from should_run import next_sale  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state/deal_watch/telegram.json"
URL = "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/sendHouseAlert"
FINAL_DAYS = 7
FACTS = ("key", "address", "city", "asking", "max_offer", "arv", "arv_confidence", "rehab", "rehab_level", "danger",
         "tax_risk", "source", "wholesaler", "deadline", "url")


def load(p, default):
    return json.load(open(p)) if Path(p).exists() else default


def new_listings(rows, sent):
    """(items to send, the kept part of `sent`)."""
    hits = [deal_watch.brief(x) for x in rows if deal_watch.outstanding(x)]
    kept = {k: v for k, v in sent.items() if k in {h["key"] for h in hits}}
    new = [{**{f: h.get(f) for f in FACTS}, "asking_before": kept.get(h["key"])}
           for h in hits if h["key"] not in kept or h["asking"] < kept[h["key"]]]
    return sorted(new, key=lambda h: -(h["max_offer"] / h["asking"])), kept


def new_sheriff(seen, sent, cases, days):
    """(items to send, keys to note without sending)."""
    fresh = [k for k in seen if k not in sent]
    if not 0 <= days <= FINAL_DAYS:
        return [], fresh
    items = []
    for k in fresh:
        sale_id, bucket = k.split("|")
        c = cases.get(sale_id)
        if c:  # one the full list doesn't have yet waits for the next update
            items.append({"key": k, "sale_id": sale_id, "bucket": bucket, "address": c.get("address"), "municipality": c.get("municipality"),
                          "opening_bid": c.get("opening_bid"), "why": c.get("why") or why(c)})
    return items, []


def send(body):
    """True when it reached someone (or there was nobody left to tell), False to try again next run."""
    if "--dry-run" in sys.argv:
        print(json.dumps(body, indent=1)); return False
    key = os.environ.get("CRM_API_KEY", "").strip()
    if not key:
        print("::notice::CRM_API_KEY not set; nothing sent"); return False
    req = urllib.request.Request(URL, data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            res = json.load(r)
    except urllib.error.HTTPError as e:
        print(f"::warning::Telegram alert not sent, next run tries again: HTTP {e.code} {e.read()[:300]!r}"); return False
    except (OSError, ValueError) as e:
        print(f"::warning::Telegram alert not sent, next run tries again: {type(e).__name__}: {e}"); return False
    print(f"{body['kind']}: {res}")
    return bool(res.get("ok"))


def main():
    state = load(STATE, {"listing": {}, "sheriff": {}})
    before = json.dumps(state, sort_keys=True)

    rows = [x for x in load(ROOT / "state/onmarket/crm.json", {}).get("listings", []) if not x.get("market")]
    rows += load(ROOT / "state/wholesale/crm.json", {}).get("listings", [])
    if rows:  # an empty file is a failed run, not "every house stopped qualifying"
        new, state["listing"] = new_listings(rows, state["listing"])
        print(f"listings: {len(rows)} checked, {len(new)} to send")
        if new and send({"kind": "listing", "items": new}):
            state["listing"].update({h["key"]: h["asking"] for h in new})

    today = dt.datetime.now(ZoneInfo("America/New_York")).date()
    sale = next_sale(today)
    day = sale.isoformat()
    hot = load(ROOT / f"state/hot_{day}.json", {"seen": []})["seen"]
    crm = load(ROOT / "state/crm.json", {})
    cases = {str(p["sale_id"]): p for p in crm.get("properties", [])} if (crm.get("sale") or {}).get("sale_date") == day else {}
    al = load(ROOT / "state/alert_email.json", {})  # final-week checks find houses before the full list has them
    if al.get("sale_date") == day:
        cases = {**{str(h["sale_id"]): h for h in al.get("hot", [])}, **cases}
    done = state["sheriff"].get(day, [])
    new, noted = new_sheriff(hot, done, cases, (sale - today).days)
    print(f"sheriff {day}: {len(hot)} on the list, {len(new)} to send, {len(noted)} noted")
    if new and send({"kind": "sheriff", "sale_date": day, "items": new}):
        noted = [h["key"] for h in new]
    state["sheriff"] = {day: sorted({*done, *noted})} if done or noted else {}

    if "--dry-run" not in sys.argv and json.dumps(state, sort_keys=True) != before:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        json.dump(state, open(STATE, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
