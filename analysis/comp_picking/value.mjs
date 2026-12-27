// Step 4: values every flip house with the live Comps page code (b) and with the new picking rules (c, d), as of the day
// before its resale. Same adjustments, weights and area ceiling as the page: only the PICKING differs.
// Usage: node value.mjs <folder with the live comps.js + districts.js + historic.json> <bt dir>
import fs from "fs"; import { pathToFileURL } from "url"; import path from "path";
const [live, bt] = process.argv.slice(2);
const RealDate = Date; let NOW = RealDate.now();
globalThis.Date = class extends RealDate { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
const L = await import(pathToFileURL(path.resolve(live, "comps.js")));
const { muniName, schoolName } = await import(pathToFileURL(path.resolve(live, "districts.js")));
const HIST = JSON.parse(fs.readFileSync(path.join(live, "historic.json"))).districts;
const model0 = JSON.parse(fs.readFileSync(process.env.MODEL || "state/comps/model.json"));
const rows = JSON.parse(fs.readFileSync(path.join(bt, "rows.json"))), subs = JSON.parse(fs.readFileSync(path.join(bt, "subs.json")));
const G = new Map(), gk = (a, b) => a * 10000 + b;
for (const r of rows) { r.hd = L.historicDistrict(r.lat, r.lon, HIST)?.name || null; r.mn = muniName(r.muni); r.sn = schoolName(r.school);
  const k = gk(Math.floor(r.lat / .01), Math.floor(-r.lon / .013)); if (!G.has(k)) G.set(k, []); G.get(k).push(r); }
function around(s, R) { const n = Math.ceil(R / .68), a = Math.floor(s.lat / .01), b = Math.floor(-s.lon / .013), o = [];
  for (let i = a - n; i <= a + n; i++) for (let j = b - n; j <= b + n; j++) for (const r of G.get(gk(i, j)) || []) { const d = L.miles(r, s); if (d <= R) o.push([r, d]); } return o; }
const months = Object.keys(model0.time_index).sort();
function modelAt(day) { const m0 = months.filter((m) => m < day.slice(0, 7)).pop(), t = {}; for (const m of months) if (m <= m0) t[m] = model0.time_index[m] / model0.time_index[m0]; return { ...model0, time_index: t, time_index_month: m0 }; }
const gap = (a, b, d) => (a == null || b == null ? d : Math.abs(a - b));
// points: 1 = one month older
export const FIT = { mile: 7.5, month: 1, size: 40, bed: 5, bath: 5, decade: 4, style: 7, muni: 20 };
const CLEV = { mile: 9.2, month: 1, size: 44, bed: 5, bath: 5, decade: 0, style: 0, muni: 0 };   // each at its Cleveland 80% limit = 10 points
const PAGEISH = { mile: 10, month: 1, size: 60, bed: 70, bath: 90, decade: 0, style: 0, muni: 5 }; // the page's own weights, without condition
export function points(c, s, W) {
  return W.mile * Math.min(c.d, 3) + W.month * c.mo + W.size * Math.min(Math.abs(Math.log(c.r.sqft / s.sqft)), .7) + W.bed * Math.min(gap(c.r.beds, s.beds, 1), 3) + W.bath * Math.min(gap(c.r.baths, s.baths, 1), 3)
    + W.decade * Math.min(gap(c.r.year, s.year, 20), 60) / 10 + W.style * (c.r.style && s.style ? +(c.r.style !== s.style) : .5) + W.muni * (c.r.mn && s.mn ? +(c.r.mn !== s.mn) : .5);
}
function finish(picks, S, model, ceil, median) {
  if (!picks.length) return null;
  const vals = L.areaValues(model, S.area_key, { market: "pittsburgh", median });
  const items = picks.map((c) => { const comp = { ...c.r, dist: c.d }; const adj = L.adjustLines(comp, S, vals, model, null, {}, { ceiling: ceil }); return { comp, adj, super: L.superStatus(comp, S, adj, null, null).on }; });
  const v = L.suggestArv(items, S); return v ? [v.value, v.n] : null;
}
const hn = (a) => String(a || "").match(/\d+/)?.[0]; // an MLS sale without a parcel, same house number within 0.1 mi: the house itself
const CONF = {};
for (const [wn, W] of [["fit", FIT], ["clev", CLEV], ["page", PAGEISH]]) for (const k of [3, 5, 8]) for (const pool of ["all", "flip", "wide"]) for (const [ln, mi, mo] of [["near", 1, 12], ["std", 2, 24]]) CONF[`${pool}|${wn}|${k}|${ln}`] = { W, k, pool, mi, mo };
const out = []; const t0 = RealDate.now(); let n = 0;
for (const s of subs) {
  NOW = +new RealDate(`${s.when}T12:00:00`) - 864e5;
  const model = modelAt(s.when), hist = L.historicDistrict(s.lat, s.lon, HIST);
  const S = { ...s, historic: hist, condition: "renovated", market: "pittsburgh", mn: muniName(s.muni), sn: schoolName(s.school) };
  // the page's rows: 2 miles, 24 months, sold before the day, never the house's own sales; a later flip isn't known yet
  const near = around(S, 2).filter(([r, d]) => r.date < s.when && r.parid !== s.parid && !(!r.parid && d < .1 && hn(r.address) === hn(s.address)) && L.monthsAgo(r.date) <= 24.1)
    .map(([r, d]) => ({ ...r, d0: d, historic: r.hd, flip: r.flip === "asis_buy" && !(r.resold < s.when) ? "" : r.flip }));
  const f = L.defaultFilters(S), filtered = L.applyFilters(near, S, f, {}, new Date());
  const med = L.medianPrice(filtered), vals = L.areaValues(model, S.area_key, { market: "pittsburgh", median: med });
  const shown = L.sortRows(filtered, "match", S, f, {}, vals, model), ctx = L.conditionContext(shown, vals, model);
  const top = shown.filter((r) => !L.conditionOf(r, null, ctx).noFactor).slice(0, 5).map((r) => ({ r, d: r.dist }));
  const ceil = L.priceCeiling(near, S, {}, new Date())?.price ?? null;
  const o = { parid: s.parid, when: s.when, b: finish(top, S, model, ceil, med), ceil };
  // new rules: same school district always, same number of units, no off-market deeds, size within 30% (90% of picks), beds and baths within 1... then points
  const cand = near.filter((r) => r.sqft && s.sqft && (r.units || 1) === (s.units || 1) && Math.abs(r.sqft / s.sqft - 1) <= .3 && r.sn && S.sn && r.sn === S.sn && r.price >= 20000
      && gap(r.beds, s.beds, 0) <= 1 && gap(r.baths, s.baths, 0) <= 1)
    .map((r) => ({ r, d: r.d0, mo: Math.max(0, L.monthsAgo(r.date)), st: L.saleTypeOf(r) }));
  const ok = (c) => c.st === "valid" || c.st === "unverified";
  const P = { all: cand.filter(ok), flip: cand.filter((c) => (ok(c) && c.r.flip === "flip_resale") || (ok(c) && c.r.cond_hint === "renovated")), wide: cand.filter((c) => (c.r.wide && c.st !== "offmarket") || (ok(c) && (c.r.flip === "flip_resale" || c.r.cond_hint === "renovated"))) };
  for (const [name, c] of Object.entries(CONF)) {
    const pk = P[c.pool].filter((x) => x.d <= c.mi && x.mo <= c.mo).map((x) => [points(x, S, c.W), x]).sort((a, b) => a[0] - b[0]).slice(0, c.k).map((x) => x[1]);
    const p = pk.map((x) => x.r.price).sort((a, b) => a - b);
    o[name] = finish(pk, S, model, ceil, p.length ? p[p.length >> 1] : null);
  }
  out.push(o); if (++n % 300 === 0) console.log(n, ((RealDate.now() - t0) / 1000).toFixed(0) + "s");
}
fs.writeFileSync(path.join(bt, "values.json"), JSON.stringify(out)); console.log(out.length, "houses valued", Object.keys(CONF).length + 1, "ways");
