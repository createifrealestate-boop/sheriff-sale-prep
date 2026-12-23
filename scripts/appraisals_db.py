"""Appraisal database from Allegheny County tax-appeal evidence (user request 2026-12-23).

Data (state/appraisals/):
  appraisals.csv   one row per appraisal (the user's "Appraisals" tab, inputs only; no homeowner names)
  comps.csv        one row per comparable sale with every adjustment line (the "Comps" tab, inputs only)
  hearing_lists/   dated copies of the county's BPAAR hearing-list XLSX files (the county deletes old ones)
  pdf/             source appraisal PDFs, owner names redacted
  inbox/           files handed over for the next run (cleared after they are added)
  seen.json        appeal case numbers already looked at, with what was found (appraisal / none)
  pittsburgh-appraisal-adjustments.xlsx   rebuilt workbook (Summary, Appraisals, Comps), same layout as the user's

Commands:
  seed XLSX        one-time: load the user's workbook into the CSVs
  add JSON...      add appraisals extracted by a Claude run (schema in scripts/APPRAISALS_RUN.md); skips known cases
  build            rebuild the workbook from the CSVs (formulas recompute in Excel)
  check            validate the CSVs (every comp has an appraisal, adjusted totals, no name columns)
"""
import csv, json, os, sys
D = os.environ.get("APPRAISALS_DIR", "state/appraisals")
A_COLS = ["Appraisal", "Municipality", "Purpose", "Appraiser", "Value date", "Value", "Living sf", "Condition",
          "Living area $/sf used", "Full bath $", "Half bath $", "Garage space $", "Median miles to comps",
          "Farthest comp (mi)", "Notes", "County case", "Parcel", "Hearing date", "Source", "Added"]
C_COLS = ["Appraisal", "Comp", "Miles", "Sold", "Months before value date", "Sale price", "Subject sf", "Comp sf",
          "Subject rooms/beds/baths", "Comp rooms/beds/baths", "Subject condition", "Comp condition",
          "Concessions", "Time", "Site", "Quality", "Age", "Condition / upgrades", "Rooms and baths", "Living area",
          "Basement", "Garage", "Porch / deck", "Other (style, pool, etc.)", "Stated adjusted price"]
ADJ = C_COLS[12:24]
NUM_A = {"Value", "Living sf", "Living area $/sf used", "Full bath $", "Half bath $", "Garage space $",
         "Median miles to comps", "Farthest comp (mi)"}
NUM_C = {"Miles", "Months before value date", "Sale price", "Subject sf", "Comp sf", "Stated adjusted price", *ADJ}

def num(v):
    if v in (None, ""): return ""
    f = float(v); return int(f) if f == int(f) else f
def read(name, cols, nums):
    p = f"{D}/{name}"
    if not os.path.exists(p): return []
    with open(p, newline="") as f:
        return [{k: (num(r[k]) if k in nums else r[k]) for k in cols} for r in csv.DictReader(f)]
def write(name, cols, rows):
    with open(f"{D}/{name}", "w", newline="") as f:
        w = csv.DictWriter(f, cols); w.writeheader(); [w.writerow({k: r.get(k, "") for k in cols}) for r in rows]

def seed(xlsx):
    import openpyxl
    wb = openpyxl.load_workbook(xlsx)  # formulas, not cached values: only input cells are copied
    a = wb["Appraisals"]; hdr = [c.value for c in a[1]]
    apps = []
    for r in a.iter_rows(min_row=2, values_only=True):
        if not r[0]: continue
        d = dict(zip(hdr, r))
        row = {k: d.get(k) for k in A_COLS if k in d}
        row["County case"] = d.get("County case") or ""
        row["Source"] = "tax-appeal evidence, BPAAR hearing lists Dec 14 2026 to Jan 25 2027" if row["County case"] else "user's own appraisal"
        row["Added"] = "2026-12-23"
        apps.append({k: ("" if row.get(k) is None else row.get(k)) for k in A_COLS})
    c = wb["Comps"]; hdr = [x.value for x in c[1]]
    comps = []
    for r in c.iter_rows(min_row=2, values_only=True):
        if not r[0]: continue
        d = dict(zip(hdr, r)); row = {k: d.get(k) for k in C_COLS if k in d}
        comps.append({k: ("" if row.get(k) is None else row.get(k)) for k in C_COLS})
    write("appraisals.csv", A_COLS, apps); write("comps.csv", C_COLS, comps)
    seen = {a["County case"]: {"status": "appraisal", "appraisal": a["Appraisal"], "added": "2026-12-23"}
            for a in apps if a["County case"]}
    json.dump({"cases": seen}, open(f"{D}/seen.json", "w"), indent=1, sort_keys=True)
    print(f"seeded {len(apps)} appraisals, {len(comps)} comps")

def add(paths):
    apps = read("appraisals.csv", A_COLS, NUM_A); comps = read("comps.csv", C_COLS, NUM_C)
    known = {a["County case"] for a in apps if a["County case"]}; names = {a["Appraisal"] for a in apps}
    n = 0
    for p in paths:
        j = json.load(open(p))
        for item in (j if isinstance(j, list) else [j]):
            a = item["appraisal"]; case = str(a.get("County case", "")).strip()
            if case and case in known: print("skip known case", case); continue
            for bad in ("Owner", "Borrower", "Homeowner", "Client name"):
                if bad in a: raise SystemExit(f"{p}: has a '{bad}' field; names are never stored")
            if a["Appraisal"] in names: a["Appraisal"] = f'{a["Appraisal"]} ({case or "new"})'
            apps.append({k: a.get(k, "") for k in A_COLS})
            for cp in item.get("comps", []):
                cp["Appraisal"] = a["Appraisal"]; comps.append({k: cp.get(k, "") for k in C_COLS})
            known.add(case); names.add(a["Appraisal"]); n += 1
    write("appraisals.csv", A_COLS, apps); write("comps.csv", C_COLS, comps)
    print(f"added {n}; database now {len(apps)} appraisals, {len(comps)} comps")

def check():
    apps = read("appraisals.csv", A_COLS, NUM_A); comps = read("comps.csv", C_COLS, NUM_C)
    names = {a["Appraisal"] for a in apps}; bad = 0
    for c in comps:
        if c["Appraisal"] not in names: print("comp without appraisal:", c["Appraisal"], c["Comp"]); bad += 1
        if c["Stated adjusted price"] not in ("", None) and c["Sale price"] != "":
            calc = c["Sale price"] + sum(c[k] or 0 for k in ADJ)
            if abs(calc - c["Stated adjusted price"]) > 2:
                print(f'adjusted total differs: {c["Appraisal"]} / {c["Comp"]}: lines give {calc}, appraisal says {c["Stated adjusted price"]}')
    cases = [a["County case"] for a in apps if a["County case"]]
    if len(cases) != len(set(cases)): print("duplicate case numbers"); bad += 1
    print(f"{len(apps)} appraisals, {len(comps)} comps, {bad} problems"); return bad

def build(out=f"{D}/pittsburgh-appraisal-adjustments.xlsx"):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter as L
    apps = read("appraisals.csv", A_COLS, NUM_A); comps = read("comps.csv", C_COLS, NUM_C)
    na, nc = len(apps), len(comps); ea, ec = na + 1, nc + 1
    HF = Font(bold=True, color="FFFFFF", size=10); HFILL = PatternFill("solid", fgColor="1F3E5A"[:6])
    HFILL = PatternFill("solid", fgColor="001F3E")
    BLUE = Font(color="0000FF", size=10); BLACK = Font(size=10)
    wb = openpyxl.Workbook(); S = wb.active; S.title = "Summary"
    # Appraisals tab: same columns and formulas as the user's sheet, two extra source columns at the end
    A = wb.create_sheet("Appraisals")
    ah = ["Appraisal", "Municipality", "Purpose", "Appraiser", "Value date", "Value", "Living sf", "Value per sf",
          "Condition", "Comps", "Living area $/sf used", "As % of value per sf", "Full bath $", "Half bath $",
          "Garage space $", "Median miles to comps", "Farthest comp (mi)", "Notes", "County case", "Parcel",
          "Hearing date", "Source", "Added"]
    fmt = {"F": "$#,##0", "G": "#,##0", "H": "$#,##0", "K": "$#,##0", "L": "0%", "M": "$#,##0", "N": "$#,##0",
           "O": "$#,##0", "P": "0.00", "Q": "0.00"}
    blue = set("FGKMNOPQ")
    A.append(ah)
    for i, a in enumerate(apps, start=2):
        A.append([a["Appraisal"], a["Municipality"], a["Purpose"], a["Appraiser"], a["Value date"], a["Value"],
                  a["Living sf"], f"=F{i}/G{i}", a["Condition"], f"=COUNTIF(Comps!A$2:A${ec},A{i})",
                  a["Living area $/sf used"], f'=IF(K{i}="","",K{i}/H{i})', a["Full bath $"], a["Half bath $"],
                  a["Garage space $"], a["Median miles to comps"], a["Farthest comp (mi)"], a["Notes"],
                  a["County case"], a["Parcel"], a["Hearing date"], a["Source"], a["Added"]])
        for col, f in fmt.items(): A[f"{col}{i}"].number_format = f
        for col in "ABCDEFGHIJKLMNOPQRSTUVW": A[f"{col}{i}"].font = BLUE if col in blue else BLACK
    widths = [24, 18, 17, 20, 11, 11, 9, 10, 12, 7, 11, 10, 10, 10, 10, 10, 10, 60, 12, 16, 11, 30, 10]
    # Comps tab
    C = wb.create_sheet("Comps")
    ch = C_COLS[:24] + ["Net adj $", "Adjusted price", "Net %", "Gross %", "Living area $/sf used"]
    C.append(ch)
    for i, c in enumerate(comps, start=2):
        C.append([c[k] for k in C_COLS[:24]] + [f"=SUM(M{i}:X{i})", f"=F{i}+Y{i}", f"=Y{i}/F{i}",
                  f"=SUMPRODUCT(ABS(M{i}:X{i}))/F{i}", f'=IF(AND(T{i}<>0,G{i}<>H{i}),T{i}/(G{i}-H{i}),"")'])
        for j in range(1, 30):
            col = L(j); cell = C[f"{col}{i}"]
            cell.font = BLUE if col in ("C", "E", "F", "G", "H") or 13 <= j <= 24 else BLACK
            if j == 6 or 13 <= j <= 26: cell.number_format = "#,##0;(#,##0);-"
            if col in ("G", "H"): cell.number_format = "#,##0"
            if col in ("AA", "AB"): cell.number_format = "0.0%"
            if col == "AC": cell.number_format = "$#,##0"
    for ws, hdr, w in ((A, ah, widths), (C, ch, [24, 26, 7, 10, 10, 11] + [10] * 23)):
        for j, _ in enumerate(hdr, start=1):
            cell = ws.cell(1, j); cell.font = HF; cell.fill = HFILL
            cell.alignment = Alignment(wrap_text=True, vertical="center")
            ws.column_dimensions[L(j)].width = w[j - 1] if j - 1 < len(w) else 10
        ws.row_dimensions[1].height = 44
    A.freeze_panes = "B2"; C.freeze_panes = "C2"
    A.auto_filter.ref = f"A1:{L(len(ah))}{ea}"; C.auto_filter.ref = f"A1:AC{ec}"
    # Summary
    appeal = [a for a in apps if a["County case"]]
    first = min((a["Hearing date"] for a in appeal if a["Hearing date"]), default="")
    S["A1"] = "What Pittsburgh-area appraisers use for adjustments"; S["A1"].font = Font(bold=True, size=14)
    own = na - len(appeal)
    S["A2"] = (f"Source: {len(appeal)} appraisals filed as evidence in Allegheny County tax appeals "
               f"(BPAAR hearing lists from Dec 14, 2026; database updated {max(a['Added'] for a in apps)})"
               + ((" plus your own appraisal" if own == 1 else f" plus {own} of your own appraisals") if own else "")
               + ". Homeowner names left out. Blue = read from the appraisal; black = calculated.")
    S.merge_cells("A2:F2"); S["A2"].alignment = Alignment(wrap_text=True); S.row_dimensions[2].height = 42
    def head(r, vals):
        for j, v in enumerate(vals, start=1):
            c = S.cell(r, j, v); c.font = HF; c.fill = HFILL; c.alignment = Alignment(wrap_text=True)
    def stat(r, label, col, f, note):
        rng = f"Appraisals!{col}$2:{col}${ea}"
        S.cell(r, 1, label); S.cell(r, 6, note)
        for j, fn in enumerate(["MEDIAN", "MIN", "MAX", "COUNT"], start=2):
            S.cell(r, j, f"={fn}({rng})").number_format = f if j < 5 else "General"
    head(4, ["Feature", "Median", "Lowest", "Highest", "Appraisals", "Note"])
    stat(5, "Living area, $ per sf", "K", "$#,##0", "Rises with price: see the table below")
    stat(6, "Living area rate as % of the house's own value per sf", "L", "0%", "Our comp tool: 74%")
    stat(7, "Full bath", "M", "$#,##0", "Our cap: 8% of the area median, $3,000 to $20,000")
    stat(8, "Half bath", "N", "$#,##0", "Our cap: 4%, $1,500 to $8,000")
    stat(9, "Garage space", "O", "$#,##0", "Our cap: 6%, up to $15,000")
    head(11, ["How comps were chosen", "Median", "Share", None, "Comps", "Note"])
    for r, (lab, col, cond, f, note) in enumerate([
            ("Distance (miles); share within 0.5 mi", "C", "<=0.5", "0.00", "Our default search: 0.5 mi"),
            ("Months since sale; share within 6 months", "E", "<=6", "General", "Our default search: 6 months"),
            ("Gross adjustment; share at 10% or less", "AB", "<=0.1", "0.0%", "Our supercomp rule: under 10%")], start=12):
        rng = f"Comps!{col}$2:{col}${ec}"
        S.cell(r, 1, lab); S.cell(r, 2, f"=MEDIAN({rng})").number_format = f
        S.cell(r, 3, f'=COUNTIF({rng},"{cond}")/COUNT({rng})').number_format = "0%"
        S.cell(r, 5, f"=COUNT({rng})"); S.cell(r, 6, note)
    head(16, ["By appraised value", "Median $/sf used", "Median % of value per sf", "Median full bath", "Appraisals", "Note"])
    bands = [("Under $250,000", 0, 250000), ("$250,000 to $450,000", 250000, 450000),
             ("$450,000 to $750,000", 450000, 750000), ("Over $750,000", 750000, 10**12)]
    for r, (lab, lo, hi) in enumerate(bands, start=17):
        rows = [i for i, a in enumerate(apps, start=2) if a["Value"] != "" and lo <= a["Value"] < hi]
        S.cell(r, 1, lab); S.cell(r, 5, len(rows))
        S.cell(r, 6, "Small groups: treat as a guide only" if len(rows) < 15 else "")
        for j, (col, f) in enumerate([("K", "$#,##0"), ("L", "0%"), ("M", "$#,##0")], start=2):
            refs = ",".join(f"Appraisals!{col}{i}" for i in rows)
            S.cell(r, j, f'=IFERROR(MEDIAN({refs}),"-")' if rows else "-").number_format = f
    S["A22"] = "Read this with care:"; S["A22"].font = Font(bold=True, size=10)
    city = sum(1 for a in apps if a["Municipality"].strip().lower() in ("pittsburgh", "city of pittsburgh"))
    under = sum(1 for a in apps if a["Value"] != "" and a["Value"] < 250000)
    by = {}
    for a in apps: by[a["Appraiser"]] = by.get(a["Appraiser"], 0) + 1
    top, topn = max(by.items(), key=lambda x: x[1])
    notes = [f"{city} of {na} houses are in the city of Pittsburgh, and {under} are valued under $250,000.",
             "Many were written for a tax appeal by the owner, so values may lean low. The adjustment rates should be less affected.",
             f"{top} wrote {topn} of the {na}, so check the medians without that appraiser before leaning on one person's habits.",
             "Where an appraisal left a comp's adjusted total blank, the adjusted price here is calculated from its lines."]
    for r, t in enumerate(notes, start=23):
        S.cell(r, 1, t).font = Font(size=10); S.merge_cells(f"A{r}:F{r}"); S.cell(r, 1).alignment = Alignment(wrap_text=True)
    S.column_dimensions["A"].width = 52
    for col in "BCDEF": S.column_dimensions[col].width = 15
    S.column_dimensions["F"].width = 40
    for r in range(5, 21):
        for j in range(1, 7):
            if S.cell(r, j).font.color is None or not S.cell(r, j).font.b: S.cell(r, j).font = Font(size=10)
    for r in (4, 11, 16):
        for j in range(1, 7): S.cell(r, j).font = HF
    wb.save(out); print(f"built {out}: {na} appraisals, {nc} comps")

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "seed": seed(sys.argv[2])
    elif cmd == "add": add(sys.argv[2:])
    elif cmd == "check": sys.exit(1 if check() else 0)
    else: build()
