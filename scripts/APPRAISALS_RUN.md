# Tax-appeal appraisal database run (Claude follows this when new appeal files are handed to it)

Builds a growing database of appraisals filed as evidence in Allegheny County property tax appeals (BPAAR), so
Create-If can measure the adjustments local appraisers use (user request 2026-12-23). Data and workbook:
`state/appraisals/` (see the docstring of `scripts/appraisals_db.py`). Never store homeowner, borrower or appellant
names, anywhere: not in the CSVs, notes, commit messages or file names.

## Where the files come from (checked 2026-12-23)
- **Hearing lists:** the BPAAR page on www.alleghenycounty.us posts one XLSX per hearing week ("Week of Dec 14", ...),
  added whenever hearings are scheduled (residential notices go out at least 14 days ahead) and removed after the
  dates pass. The county's site refuses GitHub's servers and this Claude workspace (Access Denied), and the web
  fetch tool can't read XLSX, so a person downloads them and hands them over.
- **Appraisals:** the county Document Portal (documents.alleghenycounty.us, custom query "BPAAR Appeals Evidence")
  holds the evidence. Its search needs an appeal's case number and parcel ID together, one appeal at a time.
  GitHub's servers can reach it; this workspace can't. Automated searching is not set up: a test search for one
  known appeal returned no documents, and further testing waits for the user's OK. Until then, appraisal PDFs are
  handed over by a person too.

## 0. Setup
- If `/home/claude/sheriff-sale-prep/scripts/appraisals_db.py` is missing: `add_repo` (owner
  `createifrealestate-boop`, repo `sheriff-sale-prep`, access `push`) and clone to `/home/claude/sheriff-sale-prep`.
- Put each handed-over file in `state/appraisals/inbox/` under a plain name (no owner names).

## 1. Hearing lists (XLSX)
- Save a copy as `state/appraisals/hearing_lists/<hearing week, YYYY-MM-DD>-hearing-list.xlsx` (keep every copy:
  the county deletes them). Note in your report how many residential appeals each list has.
- Don't copy owner-name columns anywhere else.

## 2. Appraisals (PDF)
For each appraisal PDF in the inbox:
1. `pdftotext -layout FILE out.txt` and read the sales comparison grid, the addenda that explain adjustments, the
   effective date, the intended use, the appraiser's name and the case number (if the file or its list gives one).
   A scanned page with no text: read it by eye from a page image and say so in Notes.
2. Skip it if `state/appraisals/seen.json` already has its case number, or `appraisals.csv` already has the same
   address and effective date.
3. Write one JSON file (outside the repo) per appraisal, in this shape, with numbers as plain numbers and
   adjustments signed as the grid shows them (blank = no line):
```json
{"appraisal": {"Appraisal": "12 Main St", "Municipality": "Shaler", "Purpose": "Tax appeal|Lender|Restricted use|...",
   "Appraiser": "J. Smith", "Value date": "2026-11-03", "Value": 170000, "Living sf": 1560, "Condition": "C4",
   "Living area $/sf used": 25, "Full bath $": 10000, "Half bath $": 5000, "Garage space $": "",
   "Median miles to comps": 0.99, "Farthest comp (mi)": 1.43,
   "Notes": "stated rates and anything unusual, one or two sentences", "County case": "0000282938",
   "Parcel": "", "Hearing date": "2027-01-12", "Source": "tax-appeal evidence, hearing list week of Jan 11 2027",
   "Added": "<today>"},
 "comps": [{"Comp": "1533 Staunton Dr", "Miles": 0.5, "Sold": "2025-10", "Months before value date": 5,
   "Sale price": 560000, "Subject sf": 2470, "Comp sf": 2676, "Subject rooms/beds/baths": "8 4 2.1",
   "Comp rooms/beds/baths": "7 4 3.1", "Subject condition": "C1", "Comp condition": "C3", "Concessions": -16800,
   "Time": 0, "Site": 0, "Quality": -7500, "Age": 7500, "Condition / upgrades": 0, "Rooms and baths": -6000,
   "Living area": -11500, "Basement": 0, "Garage": 0, "Porch / deck": -5000, "Other (style, pool, etc.)": -7500,
   "Stated adjusted price": 513200}]}
```
   "Living area $/sf used" is the rate the appraiser states, or the living-area line divided by the size gap.
   "Condition / upgrades" holds the condition line; put style, view, location, pool and anything else in "Other".
4. `python3 -I scripts/appraisals_db.py add /tmp/a1.json /tmp/a2.json ...`
5. Add each case to `seen.json` (`"status": "appraisal"`, or `"none"` when an appeal had no appraisal).

## 3. Rebuild, check, save
```bash
python3 -I scripts/appraisals_db.py check    # every comp's lines must add up to the appraisal's own total
python3 -I scripts/appraisals_db.py build    # state/appraisals/pittsburgh-appraisal-adjustments.xlsx
```
Fix any total the check flags (a misread line), then commit `state/appraisals` (not the inbox PDFs with names;
redact or leave them out) with a message like "Appraisal database: +3 (now 30)" ending with the attribution lines
the session gives, and push to main.

## 4. Report
One or two sentences: how many appraisals were added and the new total, any file that couldn't be read, and whether
the medians in the Summary moved noticeably (living area $/sf, full bath, garage).
