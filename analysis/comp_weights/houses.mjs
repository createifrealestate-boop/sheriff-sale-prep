// Step 4: today's top 5 against the new one for our own houses, as of today, with the team's condition tags; and where the comps we picked ourselves rank.
// Usage: node houses.mjs <live dir> <bt dir> <points.json> <houses_in.json> <out.json>
import fs from "fs"; import { pathToFileURL } from "url"; import path from "path";
import { appraisal, condition, physical, sum } from "./score.mjs";
const [live, bt, ptsF, inF, outF] = process.argv.slice(2), RealDate = Date; let NOW = RealDate.now();
globalThis.Date = class extends RealDate { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
const L = await import(pathToFileURL(path.resolve(live, "comps.js"))); const { areaDiff, muniName } = await import(pathToFileURL(path.resolve(live, "districts.js")));
const HIST = JSON.parse(fs.readFileSync(path.join(live, "historic.json"))).districts, T = JSON.parse(fs.readFileSync(ptsF)), model = JSON.parse(fs.readFileSync("state/comps/model.json"));
const rows = JSON.parse(fs.readFileSync(path.join(bt, "rows.json"))), I = JSON.parse(fs.readFileSync(inF)), out = [], K6 = T.new.cond.unknown / 1.5;
const tagOf = (r) => (I.tags.find(([k, p, d]) => k === r.key || (p && p === r.parid && Math.abs(new RealDate(d) - new RealDate(r.date)) < 120 * 864e5)) || [])[3] || null;
for (const h of I.sets) {
  const hist = L.historicDistrict(h.subject.lat, h.subject.lon, HIST), S = { ...h.subject, historic: hist, condition: "renovated", market: "pittsburgh", city: muniName(h.subject.muni) === "Pittsburgh" }, o = { title: h.title, status: h.status, city: S.city, lists: {} };
  const run = (day, F) => {
    NOW = +new RealDate(`${day}T12:00:00`);
    const near = rows.filter((r) => r.date <= day && r.parid !== S.parid && L.miles(r, S) <= 2 && L.monthsAgo(r.date) <= 24.1).map((r) => ({ ...r, historic: L.historicDistrict(r.lat, r.lon, HIST)?.name || null })), tags = {};
    for (const r of near) { const t = tagOf(r); if (t) tags[r.key] = t; }
    const ceil = L.priceCeiling(near, S, tags, new Date())?.price ?? null, rs = L.applyFilters(near, S, F, tags, new Date()), med = L.medianPrice(rs), vals = L.areaValues(model, S.area_key, { market: "pittsburgh", median: med }), ctx = L.conditionContext(rs, vals, model);
    const it = rs.map((r) => { const tag = tags[r.key] || null, c = L.conditionOf(r, tag, ctx), x = { d: r.dist, mo: Math.max(0, L.monthsAgo(r.date)), area: areaDiff(r, S) }, t = L.compScore(r, S, tag, ctx), pp = physical(T.new, r, S, x), ph = sum(pp);
      return { r, tag, c, pp, today: t, adj: L.adjustLines(r, S, vals, model, tag, {}, { ceiling: ceil }), v: { today: t.score, "new": ph + condition(T.new, r, c), gentle: ph + t.parts.condition * K6, appr: appraisal(r, S, x) } }; });
    const res = { n: it.length }; for (const n of ["today", "new", "gentle", "appr"]) {
      const s = [...it].sort((a, b) => a.v[n] - b.v[n]), pk = s.filter((z) => !z.c.noFactor).slice(0, 5), v = L.suggestArv(pk.map((z) => ({ comp: z.r, adj: z.adj, super: L.superStatus(z.r, S, z.adj, z.tag, null).on })), S);
      res[n] = { arv: v?.value ?? null, rank: Object.fromEntries(h.picked.map((k) => { const i = s.findIndex((z) => z.r.key === k || k.includes(z.r.parid + ":" + z.r.date)); return [k, i < 0 ? null : i + 1]; })),
        top: pk.map((z) => ({ address: z.r.address, price: z.r.price, date: z.r.date, mi: +z.r.dist.toFixed(2), beds: z.r.beds, fb: z.r.fb, hb: z.r.hb, baths: z.r.baths, sqft: z.r.sqft, year: z.r.year, style: z.r.style, muni: z.r.muni, cond: z.tag ? `tag ${z.tag}` : z.c.level ? `${z.c.source}: ${z.c.level}` : "no info", county: z.r.county_cond, adjusted: Math.round(z.adj.adjusted), pts: +z.v[n].toFixed(1) })) };
    } return res; };
  const today = "2026-12-27", D = L.defaultFilters(S);
  o.lists.page = run(today, D); o.lists.wide = run(today, { ...D, radius: 1, months: 12 }); if (h.filters) o.saved = run(h.saved, h.filters);
  out.push(o);
}
fs.writeFileSync(outF, JSON.stringify(out, null, 1));
for (const o of out) { console.log(`\n=== ${o.title} ${o.city ? "(city)" : ""} ${o.status || ""}`);
  if (o.saved) console.log("   saved list", o.saved.n, "ranks of our picks:", ["today", "new", "gentle", "appr"].map((n) => `${n} ${Object.values(o.saved[n].rank).join(",")}`).join(" | "));
  for (const p of ["page", "wide"]) { console.log(` -- ${p}: ${o.lists[p].n} comps`); if (p === "page" && o.lists[p].n <= 5) { console.log("    5 or fewer: same comps either way", ["today", "new", "gentle"].map((n) => o.lists[p][n].arv)); }
    for (const n of ["today", "new", "gentle"]) { console.log(`   ${n}: ARV ${o.lists[p][n].arv}`); for (const t of o.lists[p][n].top) console.log(`      ${String(t.pts).padStart(5)}  ${t.address}, $${t.price} -> ${t.adjusted}, ${t.date}, ${t.mi} mi, ${t.beds}/${t.fb ?? "?"}.${t.hb ?? "?"}, ${t.sqft} sf, ${t.year}, ${t.style}, ${t.cond}, county ${t.county}`); } } }
