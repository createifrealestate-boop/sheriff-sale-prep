"""Our own compressed copies of listing photos for the comp tool (open-work item 21), because the broker's links can die.

For each house in the city's price range (PhotoCopySettings.bands in the CRM) whose listing had a real gallery (5+ photos):
pick up to 12 photos by room (photo_rooms.py), compress them (long side at most 1280 px, WebP quality 75; a photo that is
already small is kept as it is), put them in ONE zip and send it to the CRM function photoCopies, which stores it in
PRIVATE storage. One upload per house = 1 Base44 integration credit; the function stops at monthly_upload_cap.

The photos belong to the broker or photographer: internal comps only. This repo is PUBLIC, so nothing here may write a
photo into it: everything stays in memory.

Daily (after each broker sweep): houses that sold or left the market and aren't saved yet, plus the sale facts of houses
saved earlier. --all also saves pending and for-sale houses (used once, Dec 25 2026, to start with today's listings).
Order: sold, gone, pending, for sale. A for-sale gallery cut off at the old 30-photo limit waits for the sweep to read the
page again (basements and backs often come last), until WAIT_UNTIL.

Usage: MARKET=pittsburgh python3 scripts/photo_copies.py [--all] [--limit N] [--minutes 300] [--shard 0/4] [--dry]
Env: CRM_API_KEY.
"""
import datetime as dt, io, json, os, re, sys, time, urllib.error, urllib.request, uuid, zipfile, zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market  # noqa: E402
from broker_sweep import facts, load, load_photos, photo_url, short_url  # noqa: E402

URL = os.environ.get("CRM_PHOTOS_URL") or "https://create-if-crm.base44.app/api/apps/6a672f8ccee4376a8dfd5387/functions/photoCopies"
KEY = os.environ.get("CRM_API_KEY", "").strip()
MIN_GALLERY = 5          # one leftover photo on a sold page isn't worth an upload
LONG_SIDE, QUALITY = 1280, 75
OLD_CAP, WAIT_UNTIL = 30, "2026-12-29"
RANK = {"sold": 0, "gone": 1, "pending": 2, "active": 3}


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


# ------------------------------------------------------------------ CRM
class Stop(Exception):
    """The CRM said to save nothing more (paused, cap reached, out of credits)."""


def call(data, ctype, tries=5):
    for i in range(tries):
        req = urllib.request.Request(URL, data=data, method="POST", headers={"content-type": ctype, "x-api-key": KEY})
        try:
            with urllib.request.urlopen(req, timeout=240) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            msg = e.read()[:400].decode("utf-8", "replace")
            if e.code in (402, 409) or re.search(r"credit", msg, re.I):
                raise Stop(f"HTTP {e.code} {msg}")
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep((40 if e.code == 429 else 10) * (i + 1))
                continue
            raise RuntimeError(f"HTTP {e.code} {msg}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i == tries - 1:
                raise RuntimeError(str(e))
            time.sleep(15)


def post(body):
    return call(json.dumps(body).encode(), "application/json")


def send(meta, blob):
    b = uuid.uuid4().hex
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="meta"\r\n\r\n{json.dumps(meta)}\r\n'.encode()]
    if blob:
        parts += [f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="photos.zip"\r\nContent-Type: application/zip\r\n\r\n'.encode(), blob, b"\r\n"]
    return call(b"".join(parts + [f"--{b}--\r\n".encode()]), f"multipart/form-data; boundary={b}")


# ------------------------------------------------------------------ photos
def fetch(short, size):
    """-> bytes, None (link is dead) or raises after 3 tries (site trouble: not counted as dead)."""
    err = None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(photo_url(short, size), headers={"User-Agent": "Mozilla/5.0"}), timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                return None
            err = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            err = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"photo site: {err}")


def compress(raw):
    im = Image.open(io.BytesIO(raw))
    icc, fmt = im.info.get("icc_profile"), im.format
    im = ImageOps.exif_transpose(im)
    small = max(im.size) <= LONG_SIDE
    if icc:
        try:
            im = ImageCms.profileToProfile(im, ImageCms.ImageCmsProfile(io.BytesIO(icc)), ImageCms.createProfile("sRGB"), outputMode="RGB")
        except Exception:
            pass
    im = im.convert("RGB")
    im.thumbnail((LONG_SIDE, LONG_SIDE), Image.LANCZOS)
    o = io.BytesIO()
    im.save(o, "WEBP", quality=QUALITY, method=4)
    out = o.getvalue()
    if small and fmt == "WEBP" and len(raw) <= len(out) * 1.1:
        return raw, im.size      # compressing again would only lose detail
    return out, im.size


def pack(files):
    """[(name, webp bytes)] -> zip bytes (stored, not squeezed again) and where each photo sits inside it."""
    o = io.BytesIO()
    with zipfile.ZipFile(o, "w", zipfile.ZIP_STORED) as z:
        for name, data in files:
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), data)
        spots = [(i.header_offset + 30 + len(i.filename.encode()) + len(i.extra), i.file_size) for i in z.infolist()]
    return o.getvalue(), spots


def do_house(c, rooms, pool, max_photos):
    thumbs = list(pool.map(lambda s: fetch(s, "pdm23tp"), c["photos"]))
    ims, src, dead = [], [], 0
    for s, raw in zip(c["photos"], thumbs):
        if raw is None:
            dead += 1
            continue
        try:
            ims.append(Image.open(io.BytesIO(raw)).convert("RGB"))
            src.append(s)
        except Exception:
            dead += 1
    meta = {k: c[k] for k in ("key", "market", "mls_key", "address", "city", "zip", "status", "end_date", "price")}
    meta.update(gallery_n=len(c["photos"]), dead_links=dead, photos=[], missing=[], replace=False)
    if not ims:
        return meta, None
    P, F = rooms(ims)
    from photo_rooms import pick
    chosen, meta["missing"] = pick(P, F, max_photos)
    files, kept = [], []
    for (i, room), raw in zip(chosen, pool.map(lambda x: fetch(src[x[0]], "full"), chosen)):
        if raw is None:
            meta["dead_links"] += 1
            continue
        data, (w, h) = compress(raw)
        files.append((f"{len(files) + 1:02d}_{room}.webp", data))
        kept.append({"src": src[i], "room": room, "w": w, "h": h})
    if not files:
        return meta, None
    blob, spots = pack(files)
    for k, (at, n) in zip(kept, spots):
        k.update(at=at, len=n)
    meta["photos"] = kept
    return meta, blob


# ------------------------------------------------------------------ which houses
def status_of(r):
    s = ((r.get("log") or [{}])[-1].get("s") or "")
    if s == "Sold":
        return "sold"
    if s == "Off market":
        return "gone"
    return "pending" if re.search(r"pending|contingent|contract", s, re.I) else "active" if s else None


def on_market_galleries():
    """The On Market reader keeps longer galleries than the sweep did: MLS number -> short links."""
    f = market.STATE_DIR / "broker.json"
    out = {}
    if f.exists():
        for b in json.load(open(f)).values():
            u = [short_url(x) for x in (((b or {}).get("detail") or {}).get("photo_urls") or []) if "not-available" not in x]
            u = [x for x in u if not x.startswith("http")]
            if u:
                k = "/".join(u[0].split("/")[1:3])
                if len(u) > len(out.get(k) or []):
                    out[k] = u
    return out


def house_rows(today):
    L, P, extra = load(), load_photos(), on_market_galleries()
    for pid, r in L.items():
        st = status_of(r)
        if not st:
            continue
        ph = P.get(pid) or {}
        g = [short_url(u) for u in (ph.get("photos") or [])]
        g = [re.sub(r"^https://(\w+)\.cbhomes\.com/p/(\d+)/(\d+)/(\w+)/.*$", r"\1/\2/\3/\4", u) for u in g]
        g = [u for u in g if re.match(r"^\w+/\d+/\d+/\w+$", u)]
        mk = "/".join(g[0].split("/")[1:3]) if g else None
        capped = len(g) == OLD_CAP and (ph.get("cap") or OLD_CAP) <= OLD_CAP
        if mk and len(extra.get(mk) or []) > len(g):
            g, capped = extra[mk], False
        end = price = None
        if st == "sold":
            f = facts(r, today)
            end, price = f.get("sold_date") or r.get("sold_seen"), f.get("sold_price") or r.get("sold_price")
        else:
            price = r.get("price")
            end = r.get("off_market") if st == "gone" else None
        yield {"key": f"cb:{pid}", "market": market.KEY, "mls_key": mk, "address": r.get("line1"), "city": r.get("city"), "zip": (r.get("zip") or "")[:5],
               "status": st, "end_date": end, "price": price, "photos": g, "capped": capped}


def keep_from(today, months):
    y, m = divmod(int(today[:4]) * 12 + int(today[5:7]) - 1 - int(months), 12)
    return f"{y:04d}-{m + 1:02d}-{today[8:10]}"


def main():
    if not KEY and "--dry" not in sys.argv:
        print("::notice::CRM_API_KEY secret not set; nothing saved.")
        return
    t0, today = time.time(), dt.date.today().isoformat()
    minutes, limit = arg("--minutes", 300), arg("--limit", 10 ** 9)
    si, sn = (int(x) for x in arg("--shard", "0/1").split("/"))
    idx = post({"action": "index", "market": market.KEY}) if KEY else {"settings": json.loads(os.environ.get("TEST_SETTINGS", "{}")), "rows": [], "used": 0}
    s, have = idx["settings"], {r["key"]: r for r in idx["rows"]}
    band, oldest = s["bands"][market.KEY], keep_from(today, s["keep_months"])
    waiting, todo, facts_now, tally = 0, [], [], Counter()
    for c in house_rows(today):
        h = have.get(c["key"])
        if h:
            if not h.get("expired") and (h["status"], h.get("end_date"), h.get("price")) != (c["status"], c["end_date"], c["price"]):
                facts_now.append({k: c[k] for k in ("key", "status", "end_date", "price")})
            continue
        if not (band["min"] <= (c["price"] or 0) <= band["max"]) or len(c["photos"]) < MIN_GALLERY:
            continue
        if (c["end_date"] or today) < oldest or (c["status"] in ("pending", "active") and "--all" not in sys.argv):
            continue
        if zlib.crc32(c["key"].encode()) % sn != si:
            continue
        if c["capped"] and c["status"] in ("pending", "active") and today < WAIT_UNTIL:
            waiting += 1
            continue
        tally[c["status"]] += 1
        todo.append(c)
    todo.sort(key=lambda c: (RANK[c["status"]], c["key"]))
    print(f"{market.KEY} {si + 1}/{sn}: {len(have)} houses saved before, {idx['used']} uploads this month; to save now {dict(tally)}; "
          f"{waiting} wait for their full gallery; {len(facts_now)} status or sale updates")
    if si == 0 and KEY:
        for i in range(0, len(facts_now), 100):
            post({"action": "update", "rows": facts_now[i:i + 100]})
    out = {"at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "houses": 0, "photos": 0, "bytes": 0, "dead_links": 0,
           "all_dead": 0, "failed": [], "waiting": waiting, "left": 0, "stopped": None}
    todo, more = todo[:limit], max(0, len(todo) - limit)
    if todo and not s.get("paused"):
        from photo_rooms import Rooms
        rooms, trouble = Rooms(os.environ.get("ROOM_MODEL") or "laion400m_e32"), 0
        with ThreadPoolExecutor(6) as pool:
            for n, c in enumerate(todo):
                if (time.time() - t0) / 60 > minutes:
                    out["stopped"], out["left"] = "time budget used", len(todo) - n
                    break
                try:
                    meta, blob = do_house(c, rooms, pool, s["max_photos"])
                    if KEY and "--dry" not in sys.argv:
                        send(meta, blob)
                    out["dead_links"] += meta["dead_links"]
                    if blob:
                        out["houses"] += 1
                        out["photos"] += len(meta["photos"])
                        out["bytes"] += len(blob)
                    else:
                        out["all_dead"] += 1
                    trouble = 0
                    if limit <= 20:
                        print(f"  {c['status']:7} {c['address']}: {len(meta['photos'])} of {len(c['photos'])} photos, {len(blob or b'') / 1e6:.2f} MB; "
                              f"{', '.join(p['room'] for p in meta['photos'])}; short of: {', '.join(meta['missing']) or 'nothing'}")
                except Stop as e:
                    out["stopped"], out["left"] = str(e)[:200], len(todo) - n
                    print(f"::warning::saving stopped: {e}")
                    break
                except Exception as e:
                    out["failed"].append({"key": c["key"], "address": c["address"], "error": str(e)[:160]})
                    trouble += 1
                    if trouble >= 8:     # the site or the CRM is down, or we are being blocked: stop asking
                        out["stopped"], out["left"] = "8 failures in a row", len(todo) - n - 1
                        break
                if n % 50 == 49:
                    print(f"  {n + 1}/{len(todo)} houses, {out['bytes'] / 1e9:.2f} GB, {(time.time() - t0) / 60:.0f} min", flush=True)
    out["left"] += more
    out["failed_n"], out["failed"] = len(out["failed"]), out["failed"][:20]
    out["minutes"] = round((time.time() - t0) / 60, 1)
    if KEY and "--dry" not in sys.argv:
        post({"action": "report", "name": f"{market.KEY} {si + 1}/{sn}", "report": out})
    print("PHOTO COPIES", json.dumps(out))


if __name__ == "__main__":
    main()
