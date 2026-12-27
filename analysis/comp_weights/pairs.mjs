// Step 1 input: pairs of ordinary county sales (subject = the later one, comp = an earlier one nearby), each comp adjusted to the
// subject with the live Comps page code. Test only, nothing here is used live. Sales through END only (2025-12-31).
// Usage: node pairs.mjs <live dir: comps.js, districts.js, historic.json> <bt dir with rows.json> <out dir>
import fs from "fs"; import { pathToFileURL } from "url"; import path from "path";
const [live, bt, outDir] = process.argv.slice(2); fs.mkdirSync(outDir, { recursive: true });
const END = process.env.END || "2025-12-31", START = process.env.START || "2024-01-01";
const RealDate = Date; let NOW = RealDate.now();
globalThis.Date = class extends RealDate { constructor(...a) { a.length ? super(...a) : super(NOW); } static now() { return NOW; } };
const L = await import(pathToFileURL(path.resolve(live, "comps.js")));
const { muniName, schoolName, sameMuni } = await import(pathToFileURL(path.resolve(live, "districts.js")));
const model0 = JSON.parse(fs.readFileSync(process.env.MODEL || "state/comps/model.json"));
const all = JSON.parse(fs.readFileSync(path.join(bt, "rows.json")));
const COND = ["UNSOUND", "VERY POOR", "POOR", "FAIR", "AVERAGE", "GOOD", "VERY GOOD", "EXCELLENT"];
const rows = [];
for (const r of all) {
  if (r.date > END || r.source === "mls") continue;
  r.mn = muniName(r.muni); r.sn = schoolName(r.school); r.cl = COND.indexOf(String(r.county_cond || "").toUpperCase());
  r.st = L.saleTypeOf(r); r.ts = +new RealDate(`${r.date}T12:00:00`); r.id = rows.length; rows.push(r);
}
const clean = (r) => r.st === "valid" && /^valid sale$/i.test(r.sale_desc) && r.price >= 20000 && r.units === 1 && r.sqft >= 400 && r.beds != null && r.fb != null && r.year && r.fmv >= 10000;
// a renovated subject: a flip resale by today's label or the wider one (arv-label-test); a lot bought and a house built is not one
const reno = (r) => (r.flip === "flip_resale" || r.wide) && r.st !== "offmarket" && r.units === 1 && r.sqft >= 400 && r.beds != null && r.fb != null && r.year && r.price >= 50000 && +r.date.slice(0, 4) - r.year > 2;
const G = new Map(), gk = (a, b) => a * 10000 + b;
for (const r of rows) { const k = gk(Math.floor(r.lat / .01), Math.floor(-r.lon / .013)); if (!G.has(k)) G.set(k, []); G.get(k).push(r); }
function around(s, R) { const n = Math.ceil(R / .68), a = Math.floor(s.lat / .01), b = Math.floor(-s.lon / .013), o = [];
  for (let i = a - n; i <= a + n; i++) for (let j = b - n; j <= b + n; j++) for (const r of G.get(gk(i, j)) || []) { const d = L.miles(r, s); if (d <= R) o.push([r, d]); } return o; }
const months = Object.keys(model0.time_index).sort(), mcache = {};
function modelAt(day) { const m0 = months.filter((m) => m < day.slice(0, 7)).pop(); if (mcache[m0]) return mcache[m0]; const t = {}; for (const m of months) if (m <= m0) t[m] = model0.time_index[m] / model0.time_index[m0]; return (mcache[m0] = { ...model0, time_index: t, time_index_month: m0 }); }
let seed = 7; const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const RINGS = [0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3], PER = +process.env.PER || 10;
const street = (a) => String(a || "").toLowerCase().replace(/^[\d\s\-a-z]*?\d+[a-z]?\s+/, "").replace(/\s+(unit|apt|#).*$/, "").trim();
const COLS = ["s", "c", "gap", "raw", "mi", "mo", "lsz", "bed", "fb", "hb", "age", "style", "school", "muni", "cstep", "ccond", "cflip", "sflip", "city", "med", "sprice", "poor", "guess", "street", "cell", "ptot", "dgrade"];
const buf = []; let nS = 0; const t0 = RealDate.now();
const GR = ["POOR", "BELOW AVERAGE", "AVERAGE", "GOOD", "VERY GOOD", "EXCELLENT", "HIGHEST COST"];
const grade = (g) => { const u = String(g || "").toUpperCase().trim(), i = GR.indexOf(u.replace(/[+\- ]+$/, "")); return i < 0 ? NaN : i + (u.endsWith("+") ? .33 : u.endsWith("-") ? -.33 : 0); };
for (const s of rows) {
  if (s.date < START) continue;
  const isR = reno(s); if (!isR && !clean(s)) continue;
  NOW = s.ts - 864e5;
  const model = modelAt(s.date), S = { ...s, historic: null, condition: "renovated", market: "pittsburgh" };
  const near = around(s, 3).filter(([r]) => r.date < s.date && r.parid !== s.parid && s.ts - r.ts <= 24 * 30.44 * 864e5);
  // the page's own list (its default filters) sets the bath/garage amounts and the price-vs-assessed quarters
  const f = L.defaultFilters(S), half = near.filter(([, d]) => d <= .5).map(([r]) => ({ ...r, flip: r.flip === "asis_buy" && !(r.resold < s.date) ? "" : r.flip }));
  const page = L.applyFilters(half, S, f, {}, new Date());
  let med = L.medianPrice(page);
  if (med == null) { const p = near.filter(([r, d]) => d <= 1 && clean(r) && Math.abs(r.sqft / s.sqft - 1) <= .3).map(([r]) => r.price).sort((a, b) => a - b); med = p.length ? p[p.length >> 1] : null; }
  if (med == null) continue;
  const ctx = L.conditionContext(page), vals = L.areaValues(model, s.area_key, { market: "pittsburgh", median: med });
  const by = RINGS.map(() => []);
  for (const [r, d] of near) {
    if (!clean(r) || Math.abs(Math.log(r.sqft / s.sqft)) > .5 || Math.abs(r.beds - s.beds) > 3 || Math.abs(r.fb - s.fb) > 2 || Math.abs((r.hb || 0) - (s.hb || 0)) > 2) continue;
    let i = 0; while (i < RINGS.length - 2 && d > RINGS[i + 1]) i++; by[i].push([r, d]);
  }
  let any = 0;
  for (const ring of by) {
    for (let i = 0; i < Math.min(PER, ring.length); i++) { const j = i + Math.floor(rnd() * (ring.length - i)); [ring[i], ring[j]] = [ring[j], ring[i]]; }
    for (const [r, d] of ring.slice(0, PER)) {
      const adj = L.adjustLines({ ...r, dist: d }, S, vals, model, null); if (!(adj.adjusted > 0)) continue;
      const known = r.flip === "asis_buy" ? (r.resold < s.date ? 2 : 3) : r.flip === "flip_resale" || r.wide ? 1 : 0;
      const x = r.price / r.fmv, g = ctx.hi == null ? NaN : x >= ctx.hi ? 1 : x <= ctx.lo ? -1 : 0;
      buf.push(s.id, r.id, Math.log(adj.adjusted / s.price), Math.log(r.price / s.price), d, (s.ts - r.ts) / (30.44 * 864e5), Math.log(r.sqft / s.sqft), r.beds - s.beds, r.fb - s.fb, (r.hb || 0) - (s.hb || 0),
        r.year - s.year, r.style && s.style ? +(r.style !== s.style) : NaN, r.sn && s.sn ? +(r.sn !== s.sn) : NaN, r.mn && s.mn ? +(sameMuni(r.muni, s.muni) === false) : NaN,
        r.cl >= 0 && s.cl >= 0 ? r.cl - s.cl : NaN, r.cl, known, isR ? (s.flip === "flip_resale" ? 1 : 2) : 0, +(s.mn === "Pittsburgh"), med, s.price, +adj.poorMatch, g, +(street(r.address) === street(s.address)),
        Math.floor(s.lat * 69 / 2) * 1000 + Math.floor(-s.lon * 52.6 / 2) % 1000, adj.propPct, grade(r.grade) - grade(s.grade)); any = 1;
    }
  }
  nS += any; if (nS % 4000 === 0 && any) console.log(nS, buf.length / COLS.length, ((RealDate.now() - t0) / 1000).toFixed(0) + "s");
}
fs.writeFileSync(path.join(outDir, "pairs.f64"), Buffer.from(Float64Array.from(buf).buffer)); fs.writeFileSync(path.join(outDir, "cols.json"), JSON.stringify(COLS));
console.log("houses", nS, "pairs", buf.length / COLS.length);
