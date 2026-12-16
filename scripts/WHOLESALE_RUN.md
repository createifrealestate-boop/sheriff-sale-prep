# Wholesale run (the Claude scheduled task "Wholesale inbox read" follows this)

Schedule (user, 2026-12-16; wholesale deals go fast): every 1.5 hours 8:07am-5:07pm ET, every 3 hours the rest of the day
(two scheduled tasks share these steps). Runs are short when there is no new mail: still write the empty file.

Reads new wholesale deals from the **createifdeals@gmail.com** inbox and commits the facts to the repo. Claude only
reads (the Gmail connector is only reachable from a Claude session); GitHub Actions (`.github/workflows/wholesale.yml`,
`scripts/wholesale.py`) does the scoring, CRM update and alert. Nobody is watching: don't ask questions, make the
reasonable call, say what you did. **LLM reads, code computes:** write down only what the email says. Never work out
an ARV, rehab, score or offer, and never guess an address.

## 0. Setup
- Repo: if `/home/claude/sheriff-sale-prep/scripts/wholesale.py` is missing, `add_repo` (owner `createifrealestate-boop`,
  repo `sheriff-sale-prep`, access `push`) and clone once to `/home/claude/sheriff-sale-prep`.
- Gmail: use the connector whose tools say `Account address: createifdeals@gmail.com` (load its `search_threads` and
  `get_thread` with ToolSearch). If none is connected, say so and stop.
- Since: the `read_at` of the newest file in `state/wholesale/inbox/` (none yet: 14 days ago). Search
  `after:<since date, YYYY/MM/DD> -from:zillow.com -from:northeastmatrixmail.com -from:google.com` (page through
  every result). Skip messages already listed (by `message_id`) in an inbox file from the last 3 days.

## 1. Which emails
Wholesale senders (also when forwarded from createifrealestate@gmail.com; the sender shown is the original):
New Western (`@newwestern.com`), BuyBox HQ (`@buyboxhq.com`, `@deals.buyboxhq.com`), Logan Koch (`@logankochpgh.com`),
Kingdom Homes (`@thekingdomhomes.com`), InvestorLift (`@investorlift.com`), HouseCashin / Real Estate Bees
(`@realestatebees.com`), and any other person or company offering a property off-market (assignment, "wholesale",
"off-market", "cash buyers"). Ignore Zillow, MLS/agent searches (northeastmatrixmail), Google notices, newsletters
without a property, and "just sold" recaps of deals we never got (`kind: not_deal`, or leave them out).

Read each email in full (`get_thread`, PLAIN_TEXT). Several deals in one email (digests, packages) = several entries.

## 2. Write the facts
One file per run: `state/wholesale/inbox/<UTC date>T<HHMM>.json` (use the Write tool):
```json
{"read_at": "2026-12-17T12:05:00Z", "since": "2026-12-16T10:30:00Z", "emails": [
  {"message_id": "...", "thread_id": "...", "date": "<email date, ISO>", "sender": "brody.bartenstein@newwestern.com",
   "wholesaler": "New Western", "subject": "...", "kind": "deal | update | not_deal",
   "deals": [{
     "deal_name": "Beaver Flip", "address": "510 Jones St or null", "city": "Verona", "state": "PA", "zip": "15147",
     "county": "Allegheny (only if the email says it, or the town is plainly in another county) or null",
     "asking_price": 70000, "price_type": "asking | starting | buy_now", "buy_now_price": null,
     "beds": 3, "baths": 1.5, "sqft": 1224, "year_built": 1948, "units": 1,
     "wholesaler_arv": 215000, "wholesaler_rehab": 60000, "wholesaler_rent": null, "assignment_fee": null,
     "deadline": "2026-12-18T14:00:00-05:00 or null", "access": "lockbox / showing Wed 2pm / null",
     "occupancy": "vacant / tenant $725 / seller occupied / null", "package": false,
     "status": "available | coming_soon | showing | price_reduced | under_contract | sold",
     "deal_url": "the email's own deal link", "comps_url": null, "video_urls": [], "photo_urls": [],
     "condition_words": ["full rehab", "new roof 2021"],
     "description": "one or two sentences from the email"}]}]}
```
Rules:
- `address`: the street line only (house number + street), exactly as written. Not in the email (New Western,
  InvestorLift, BuyBox titles) → `null`. Never take it from comps, a map, or another email.
- Ranges ("ARV low to mid $200s", "rehab $55K to $65K") → the middle (215000, 60000).
- New Western bathrooms written "1.1" mean 1 full + 1 half = 1.5.
- Silent auctions ("starting price", "offers due") → `price_type: starting`; a buy-now price goes in `buy_now_price`.
- A two-house package → `package: true` and one entry per house if the email gives each house's facts, else one entry.
- "SOLD", "under contract", "pending" notices → the same deal facts with that `status` (`kind: update`).
- Price improvements → the new price, `status: price_reduced`.
- `condition_words`: the email's own words about the house's condition, copied as written, short phrases
  ("full rehab", "needs everything", "light cosmetic", "move-in ready", "new roof", "new furnace 2022", "fire damage",
  "foundation issues", "turnkey", "rent ready"). Leave out sales talk that says nothing about the house ("great deal",
  "won't last", "as-is", "cash only"). None given → `[]`. Code turns these into the rehab level
  (`reference/rehab_levels.json` wholesale_words); never pick a level or estimate yourself.
- `photo_urls`: image links of the house itself in the email (not logos or app badges); skip if none.
- Emails over ~1 MB (Kingdom Homes inline photos): read the text only.

## 3. Push
```bash
cd /home/claude/sheriff-sale-prep && git pull -q
python3 -c "import json,sys; json.load(open(sys.argv[1]))" state/wholesale/inbox/<file>.json
git add state/wholesale/inbox && git commit -m "Wholesale inbox <date>" && git push
```
(commit message ends with the attribution lines the session gives). The push starts the workflow. If there were no
new wholesale emails, still write the file with `"emails": []` so the next run knows where to start.

## 4. Report
Wait for the "Wholesale update" run (`gh run list --workflow wholesale.yml -L 1`, then `gh run watch <id>`), then
say: emails read, deals new / updated / gone, how many need an address, and whether an alert email went out.
