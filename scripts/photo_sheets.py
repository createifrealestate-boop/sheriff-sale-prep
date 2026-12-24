"""Contact sheets of listing photos, one JPEG per house, for a Claude session to rate the condition from.

Needs m.cbhomes.com and m1.cbhomes.com to be reachable. Keep the sheets out of the repo (they are the brokers' photos).
Usage: python3 scripts/photo_sheets.py OUT_DIR (--calib | --city milwaukee|southbend) [--max 20]
  --calib  the 40 Pittsburgh houses in analysis/photo_condition/calibration_sample.json
  --city   active listings of that city not yet in its photo_condition.json
Writes OUT_DIR/<zpid>.jpg and OUT_DIR/index.json (photos used, description). Finished houses are skipped on a rerun.
"""
import argparse, io, json, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
COLS, W, H = 5, 300, 225


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return Image.open(io.BytesIO(r.read())).convert("RGB")


def spread(urls, n):
    """Up to n photos, evenly spread over the gallery, the first one always in."""
    return urls if len(urls) <= n else [urls[round(i * (len(urls) - 1) / (n - 1))] for i in range(n)]


def one(u):
    try:
        im = fetch(u)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise SystemExit(f"{u}: HTTP {e.code}, stopping")  # refused: do not keep asking
        return None
    except OSError:
        return None
    im.thumbnail((W, H))
    return im


def sheet(urls):
    with ThreadPoolExecutor(4) as ex:  # like a browser loading a gallery
        ims = [im for im in ex.map(one, urls) if im]
    time.sleep(0.5)
    if not ims:
        return None, 0
    out = Image.new("RGB", (COLS * W, -(-len(ims) // COLS) * H), "white")
    for i, im in enumerate(ims):
        out.paste(im, (i % COLS * W + (W - im.width) // 2, i // COLS * H + (H - im.height) // 2))
    return out, len(ims)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("out"); a.add_argument("--calib", action="store_true")
    a.add_argument("--city", choices=["milwaukee", "southbend"]); a.add_argument("--max", type=int, default=20)
    a = a.parse_args()
    if a.calib == bool(a.city):
        raise SystemExit("give --calib or --city")
    st = ROOT / "state" / ("onmarket" if a.calib else f"onmarket_{a.city}")
    L = json.load(open(st / "listings.json"))["listings"]
    if a.calib:
        todo = json.load(open(ROOT / "analysis" / "photo_condition" / "calibration_sample.json"))["zpids"]
    else:
        f = st / "photo_condition.json"
        done = json.load(open(f)) if f.exists() else {}
        todo = [z for z, r in L.items() if r.get("status") == "active" and r.get("broker_photo_urls") and z not in done]
        todo.sort(key=lambda z: not L[z].get("rehab_level"))  # listings with an ARV first: only they get a rehab level
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    ix = json.load(open(out / "index.json")) if (out / "index.json").exists() else {}
    for z in todo:
        if z in ix or not (L.get(z) or {}).get("broker_photo_urls"):
            continue
        im, n = sheet(spread(L[z]["broker_photo_urls"], a.max))
        if im:
            im.save(out / f"{z}.jpg", quality=82)
        # no county condition here, so the calibration stays blind
        ix[z] = {"photos": n, "address": L[z].get("line1"), "remarks": L[z].get("broker_remarks")}
        json.dump(ix, open(out / "index.json", "w"), indent=0)
    print(len(ix), "houses,", sum(1 for v in ix.values() if v["photos"]), "with a sheet")


if __name__ == "__main__":
    main()
