"""Room labels for sold houses whose photos we don't save (below the CRM's saving band), so the photo rating game can use them.

The game (/rate-photos, open-work item 19) loads sold houses from the CRM table SavedPhotos, which already carries a room per
photo. Houses sold under that band (Pittsburgh: under $130,000) are never saved, so this gives each one the same labels and
the same up-to-12 pick (photo_rooms.py) and writes state/room_labels/<market>.json. Only short links and room names are
written: this repo is public, no photo goes into it. The CRM function photoGame reads the file from GitHub.

One entry per house, newest sale first. A house that has an entry is never labeled again.
Usage: MARKET=pittsburgh python3 scripts/room_labels.py [--under 130000] [--limit N] [--minutes 60]
"""
import datetime as dt, io, json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402
from broker_sweep import load  # noqa: E402
from photo_copies import MIN_GALLERY, arg, fetch, house_rows  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "state" / "room_labels" / f"{market.KEY}.json"
KEEP_DAYS = 730
TYPES = {"SingleFamilyResidence", "House"}


def main():
    today, t0 = dt.date.today(), time.time()
    under, limit, minutes = arg("--under", 130000), arg("--limit", 10 ** 9), arg("--minutes", 60)
    old = {h["pid"]: h for h in json.load(open(OUT))["houses"]} if OUT.exists() else {}
    since = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    L, todo = load(), []
    for c in house_rows(today.isoformat()):
        pid = c["key"][3:]
        if c["status"] != "sold" or pid in old or len(c["photos"]) < MIN_GALLERY or not 0 < (c["price"] or 0) < under:
            continue
        if L[pid].get("type") not in TYPES or (c["end_date"] or "") < since:
            continue
        todo.append((pid, c))
    todo.sort(key=lambda x: x[1]["end_date"], reverse=True)
    print(f"{market.KEY}: {len(old)} houses labeled before, {len(todo)} to label")
    new, failed = [], 0
    if todo:
        from photo_rooms import Rooms, pick
        rooms = Rooms()
        with ThreadPoolExecutor(6) as pool:
            for pid, c in todo[:limit]:
                if (time.time() - t0) / 60 > minutes or failed >= 8:
                    break
                try:
                    ims, src = [], []
                    for s, raw in zip(c["photos"], pool.map(lambda s: fetch(s, "pdm23tp"), c["photos"])):
                        if raw:
                            ims.append(Image.open(io.BytesIO(raw)).convert("RGB"))
                            src.append(s)
                    if not ims:
                        continue
                    chosen, _ = pick(*rooms(ims))
                except Exception as e:
                    failed += 1
                    print(f"  failed {c['address']}: {str(e)[:120]}")
                    continue
                new.append({"pid": pid, "address": c["address"], "city": c["city"], "zip": c["zip"], "price": c["price"],
                            "end_date": c["end_date"], "url": L[pid].get("url"), "photos": [[src[i], room] for i, room in chosen]})
    houses = sorted([h for h in old.values() if h["end_date"] >= since] + new, key=lambda h: (h["end_date"], h["pid"]), reverse=True)
    both = sum({"kitchen", "bathroom"} <= {r for _, r in h["photos"]} for h in houses)
    print(f"{len(new)} labeled now, {failed} failed; {len(houses)} in the file, {both} with a kitchen and a bath")
    if new:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        body = ",\n".join(json.dumps(h, separators=(",", ":")) for h in houses)
        OUT.write_text('{"market":"%s","houses":[\n%s\n]}\n' % (market.KEY, body))


if __name__ == "__main__":
    main()
