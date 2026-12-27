// Step 3: values every flip house with the live Comps page code; only the ORDER of the comps differs between versions.
// Usage: node value.mjs <live dir> <bt dir> <points.json> <out.json> [from date] [to date]
import fs from "fs"; import { pathToFileURL } from "url"; import path from "path";
import { appraisal, condition, physical, sum } from "./score.mjs";
const [live, bt, ptsF, outF, from = "2025-01-01", to = "2099"] = process.argv.slice(2);
const RealDate = Date; let NOW = RealDate.now();
globalThis.Date = class extends RealDate { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
const L = await import(pathToFileURL(path.resolve(live, "comps.js"))); const { areaDiff, muniName } = await import(pathToFileURL(path.resolve(live, "districts.js")));
const HIST = JSON.parse(fs.readFileSync(path.join(live, "historic.json"))).districts, T = JSON.parse(fs.readFileSync(ptsF)), MIX = +process.env.MIX || T.mix || 0;
const model0 = JSON.parse(fs.readFileSync(process.env.MODEL || "state/comps/model.json"));
const rows = JSON.parse(fs.readFileSync(path.join(bt, "rows.json"))), subs = JSON.parse(fs.readFileSync(path.join(bt, "subs.json"))).filter((s) => s.when >= from && s.when <= to);
const G = new Map(), gk = (a, b) => a * 10000 + b;
for (const r of rows) { r.hd = L.historicDistrict(r.lat, r.lon, HIST)?.name || null; const k = gk(Math.floor(r.lat / .01), Math.floor(-r.lon / .013)); if (!G.has(k)) G.set(k, []); G.get(k).push(r); }
function around(s, R) { const n = Math.ceil(R / .68), a = Math.floor(s.lat / .01), b = Math.floor(-s.lon / .013), o = [];
  for (let i = a - n; i <= a + n; i++) for (let j = b - n; j <= b + n; j++) for (const r of G.get(gk(i, j)) || []) { const d = L.miles(r, s); if (d <= R) o.push([r, d]); } return o; }
const months = Object.keys(model0.time_index).sort();
function modelAt(day) { const m0 = months.filter((m) => m < day.slice(0, 7)).pop(), t = {}; for (const m of months) if (m <= m0) t[m] = model0.time_index[m] / model0.time_index[m0]; return { ...model0, time_index: t, time_index_month: m0 }; }
const hn = (a) => String(a || "").match(/\d+/)?.[0];
const POOLS = { page: [.5, 6], wide: [1, 12] }, out = [];
for (const s of subs) {
  NOW = +new RealDate(`${s.when}T12:00:00`) - 864e5; const model = modelAt(s.when), hist = L.historicDistrict(s.lat, s.lon, HIST);
  const S = { ...s, historic: hist, condition: "renovated", market: "pittsburgh", city: muniName(s.muni) === "Pittsburgh" };
  const near = around(S, 2).filter(([r, d]) => r.date < s.when && r.parid !== s.parid && !(!r.parid && d < .1 && hn(r.address) === hn(s.address)) && L.monthsAgo(r.date) <= 24.1)
    .map(([r]) => ({ ...r, historic: r.hd, flip: r.flip === "asis_buy" && !(r.resold < s.when) ? "" : r.flip }));
  const ceil = L.priceCeiling(near, S, {}, new Date())?.price ?? null, o = { parid: s.parid, when: s.when, sale: s.sale, city: S.city, set: s.set, om: s.om };
  for (const [pn, [radius, mo]] of Object.entries(POOLS)) {
    const rs = L.applyFilters(near, S, { ...L.defaultFilters(S), radius, months: mo }, {}, new Date()), med = L.medianPrice(rs), vals = L.areaValues(model, S.area_key, { market: "pittsburgh", median: med });
    const ctx = L.conditionContext(rs, vals, model);
    const it = rs.map((r) => { const c = L.conditionOf(r, null, ctx), x = { d: r.dist, mo: Math.max(0, L.monthsAgo(r.date)), area: areaDiff(r, S) }, t = L.compScore(r, S, null, ctx), adj = L.adjustLines(r, S, vals, model, null, {}, { ceiling: ceil });
      const ph = sum(physical(T.new, r, S, x)), ap = appraisal(r, S, x), cN = condition(T.new, r, c), pm = t.poorMatch ? T.new_poor.cond.poor : 0, k6 = T.new.cond.unknown / 1.5;
      const v = { today: t.score, appr: ap, new: ph + cN, mix: cN + .5 * ph + .5 * MIX * ap, "new, no condition": ph, "new, today's condition x scale": ph + t.parts.condition * k6, "new, flips only": ph + condition(T.new, r, c, { county: false, guess: false }),
        "new, no price guess": ph + condition(T.new_noguess, r, c, { guess: false }), "new + poor match": sum(physical(T.new_poor, r, S, x)) + condition(T.new_poor, r, c) + pm, "appr + new condition": MIX * ap + cN };
      return { r, c, v, adj, ph, ap }; }).filter((z) => !z.c.noFactor);
    const p = (o[pn] = { n: it.length }); if (process.env.SD) p.sd = it.map((z) => [z.ph, z.ap]);
    for (const n of Object.keys(it[0]?.v || {})) {
      const pk = [...it].sort((a, b) => a.v[n] - b.v[n]).slice(0, 5), v = L.suggestArv(pk.map((z) => ({ comp: z.r, adj: z.adj, super: L.superStatus(z.r, S, z.adj, null, null).on })), S);
      p[n] = v ? v.value : null; if (process.env.KEYS) (p.keys ??= {})[n] = pk.map((z) => z.r.key); (p.flips ??= {})[n] = pk.filter((z) => z.r.flip === "flip_resale").length; (p.gap ??= {})[n] = pk.reduce((a, z) => a + Math.min(1, Math.abs(Math.log(Math.max(1, z.adj.adjusted) / s.sale))), 0) / pk.length;
    }
  }
  out.push(o);
}
fs.writeFileSync(outF, JSON.stringify(out)); console.log(out.length, "houses");
