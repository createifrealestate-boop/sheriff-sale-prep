"""Milwaukee city records on a listing: registered vacant, building permits in the last 3 years, back taxes.

Reads the files scripts/citydata.py saves in state/citydata/milwaukee/ (standard library only). onmarket_update.py puts the
result on every active Milwaukee listing in state/onmarket_milwaukee/listings.json as `city_flags`; it is left out of crm.json,
so nothing of it reaches the CRM. Other cities never load this.

flags(r) -> {"parid", "parid_from", "registered_vacant", "vacant_since", "permits_3y", "permits_3y_cost", "permits_3y_no_cost",
             "permits_3y_latest", "permits_3y_types", "owes_back_taxes", "back_tax_years", "notes": [...]}
None = not known (never a guess); owes_back_taxes stays None until the city's delinquent-tax file is loaded.
Usage (a summary): python3 scripts/city_flags.py
"""
import csv, datetime as dt, gzip, json, re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "state" / "citydata" / "milwaukee"
YEARS = 3
SUFFIX = {"STREET": "ST", "AVENUE": "AV", "AVE": "AV", "BOULEVARD": "BL", "BLVD": "BL", "BI": "BL", "COURT": "CT", "DRIVE": "DR", "LANE": "LA", "LN": "LA",
          "PLACE": "PL", "ROAD": "RD", "TERRACE": "TR", "TER": "TR", "TERR": "TR", "TRCE": "TR", "CIRCLE": "CR", "CIR": "CR", "PARKWAY": "PK", "PKWY": "PK",
          "WAY": "WA", "WY": "WA"}
DIRS = {"NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W"}


def rows(name):
    p = D / f"{name}.csv.gz"
    if not p.exists():
        return []
    with gzip.open(p, "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def split(address):
    """'2770 N Grant BOULEVARD #2' -> (2770, 'N GRANT', 'BL')"""
    a = re.sub(r"\s*(?:#|\s(?:APT|UNIT|STE|SUITE|LOWR|UPPR|LOWER|UPPER)\b).*$", "", (address or "").split(",")[0].upper().replace(".", ""))
    m = re.match(r"\s*(\d+)(?:\s*[-/]\s*\d+)?\s+(?:-?[A-Z]\s+(?=[NSEW]\s))?(.+)$", a)
    if not m:
        return None
    w = m.group(2).split()
    w = [DIRS.get(w[0], w[0])] + w[1:] if len(w) > 1 else w
    suf = SUFFIX.get(w[-1], w[-1])
    if len(w) > 1 and suf in {"ST", "AV", "BL", "CT", "DR", "LA", "PL", "RD", "TR", "CR", "PK", "WA"}:
        return int(m.group(1)), " ".join(w[:-1]), suf
    return int(m.group(1)), " ".join(w), ""


class Parcels:
    """Address -> tax key, from MPROP. A parcel covers its house-number range on its own side of the street only."""

    def __init__(self):
        self.by = defaultdict(list)  # (number, street) -> [(taxkey, street suffix, zip, house letter)]
        self.keys = set()
        for m in rows("mprop"):
            try:
                lo = int(float(m["HOUSE_NR_LO"] or 0))
                hi = int(float(m["HOUSE_NR_HI"] or 0)) or lo
            except ValueError:
                continue
            self.keys.add(m["TAXKEY"])
            street = " ".join(x for x in (m["SDIR"], m["STREET"].upper()) if x)
            for n in range(lo, min(hi, lo + 400) + 1, 2):
                self.by[n, street].append((m["TAXKEY"], m["STTYPE"], (m["GEO_ZIP_CODE"] or "")[:5], (m["HOUSE_NR_SFX"] or "").strip("- ")))

    def find(self, address, zip5=None):
        """Tax keys at an address: one, or several when condos or split parcels share it; [] when none."""
        s = split(address)
        if not s:
            return []
        n, street, suf = s
        c = self.by.get((n, street)) or []
        if not c and street[:2] not in ("N ", "S ", "E ", "W "):  # written without its direction
            c = [x for d in "NSEW" for x in self.by.get((n, f"{d} {street}")) or []]
        for i, v in ((1, suf), (2, zip5)):
            if v and any(x[i] == v for x in c):
                c = [x for x in c if x[i] == v]
            elif v and i == 1 and any(x[1] for x in c):
                return []  # the street exists only with another suffix: a different street
        if len({x[0] for x in c}) > 1:  # two houses on one number: "#A" is the lettered one, "926 ... #928" the one that also covers 928
            m = re.search(r"#\s*(\w+)\s*$", (address or "").split(", MILW")[0]) or re.match(r"\s*\d+\s+-?([A-Z])\s+[NSEW]\s", address or "")
            unit = m.group(1).upper() if m else ""
            also = {x[0] for x in self.by.get((int(unit), street)) or []} if unit.isdigit() and abs(int(unit) - n) <= 20 else set()
            for good in ([x for x in c if unit and x[3] == unit], [x for x in c if x[0] in also], [x for x in c if not x[3]]):
                if good:
                    c = good
                    break
        return sorted({x[0] for x in c})


class Flags:
    def __init__(self, today=None):
        self.today = today or dt.date.today()
        self.cat = json.load(open(D / "catalog.json"))
        self.P = Parcels()
        self.vacant = {r["PARCELNBR"]: r["DATEOPENED"][:10] for r in rows("vacant_buildings")}
        self.since = self.today.replace(year=self.today.year - YEARS) if (self.today.month, self.today.day) != (2, 29) else self.today - dt.timedelta(days=365 * YEARS)
        self.permits, self.unplaced, seen = defaultdict(list), 0, {}
        for r in rows("building_permits"):
            d = r["Date Issued"][:10]
            k = r["Record ID"]
            if k in seen:  # the same permit issued in stages: one permit, its latest date
                seen[k]["date"] = max(seen[k]["date"], d)
                continue
            z = re.search(r"WI (\d{5})", r["Address"])
            keys = self.P.find(r["Address"], z and z.group(1))
            seen[k] = p = {"date": d, "cost": float(r["Construction Total Cost"] or 0), "type": r["Permit Type"].replace(" Permit", ""),
                           "id": k, "use": r.get("Use of Building"), "keys": keys, "address": r["Address"]}
            self.unplaced += not keys
            for t in keys:
                self.permits[t].append(p)
        self.all_permits = list(seen.values())
        self.tax = None
        t = rows("delinquent_taxes")
        if t:
            kc = next(c for c in t[0] if re.search(r"tax.?(key|acc)|parcel", c, re.I))
            yc = next((c for c in t[0] if re.search(r"levy|year", c, re.I)), None)
            self.tax = defaultdict(list)
            for r in t:
                self.tax[re.sub(r"\D", "", r[kc] or "").zfill(10)[:10]].append(r.get(yc) if yc else None)

    def flags(self, r):
        pid, src, notes = r.get("parid"), "listing", []
        if not pid:
            ks = self.P.find(r.get("line1"), str(r.get("zip") or "")[:5])
            if len(ks) == 1:
                pid, src = ks[0], "address (city parcel file)"
        out = {"parid": pid, "parid_from": src if pid else None, "registered_vacant": None, "vacant_since": None, "permits_3y": None,
               "permits_3y_cost": None, "permits_3y_no_cost": None, "permits_3y_latest": None, "permits_3y_types": None,
               "owes_back_taxes": None, "back_tax_years": None, "notes": notes}
        if not pid:
            notes.append("no single city parcel at this address, so nothing could be checked")
            return out
        if self.vacant:
            out["registered_vacant"] = pid in self.vacant
            out["vacant_since"] = self.vacant.get(pid)
        if self.permits:
            ps = [p for p in self.permits.get(pid, []) if p["date"] >= self.since.isoformat()]
            paid = [p for p in ps if p["cost"] > 0]
            out.update(permits_3y=len(ps), permits_3y_cost=round(sum(p["cost"] for p in paid)) if paid else None if ps else 0, permits_3y_no_cost=len(ps) - len(paid),
                       permits_3y_latest=max((p["date"] for p in ps), default=None),
                       permits_3y_types=dict(Counter(p["type"] for p in ps)) or None)
            notes.append(f"permits through {self.cat['building_permits']['latest']}")
            if len(ps) > len(paid):
                notes.append(f"{len(ps) - len(paid)} permit{'s' if len(ps) - len(paid) > 1 else ''} with no cost given (the city records none on "
                             "residential alterations)")
            if any(len(p["keys"]) > 1 for p in ps):
                notes.append("a permit's address covers more than one parcel")
        if self.tax is not None:
            y = self.tax.get(pid)
            out["owes_back_taxes"] = bool(y)
            out["back_tax_years"] = sorted({str(v) for v in y if v}) if y else None
        else:
            notes.append("back taxes not checked: the city's delinquent-tax file is not loaded")
        return out


def load():
    """Flags(), or None when the city files are missing or unreadable (the daily update must not stop for this)."""
    try:
        return Flags()
    except Exception as e:  # noqa: BLE001
        print(f"::warning::city flags not added: {e!r}")
        return None


if __name__ == "__main__":
    F = Flags()
    L = [r for r in json.load(open(ROOT / "state/onmarket_milwaukee/listings.json"))["listings"].values() if r["status"] == "active"]
    X = [(r, F.flags(r)) for r in L]
    print(f"{len(F.all_permits)} permits, {F.unplaced} without a parcel, {sum(len(p['keys']) > 1 for p in F.all_permits)} with several; window from {F.since}")
    print(json.dumps({"active": len(L), "with a parcel": sum(bool(x["parid"]) for _, x in X), "parcel found by address": sum(x["parid_from"] not in (None, "listing") for _, x in X),
                      "registered vacant": sum(bool(x["registered_vacant"]) for _, x in X), "permits in 3 years": sum(bool(x["permits_3y"]) for _, x in X),
                      "of those with a cost": sum(bool(x["permits_3y_cost"]) for _, x in X),
                      "owes back taxes": None if F.tax is None else sum(bool(x["owes_back_taxes"]) for _, x in X)}))
