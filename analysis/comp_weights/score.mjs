// The new points as a drop-in for compScore: same inputs, one points table (points.py). Not used live.
export const APPR = { mile: 7.5, month: 1, size: 40, bed: 5, bath: 5, decade: 4, style: 7, muni: 20, school: 12 }; // the 18-appraisal points (comp-picking-test)
const gap = (a, b, d) => (a == null || b == null ? d : Math.abs(a - b));
export function lerp(t, x) { if (x == null) return null; for (let i = 1; i < t.length; i++) if (x <= t[i][0]) return t[i - 1][1] + ((x - t[i - 1][0]) / (t[i][0] - t[i - 1][0])) * (t[i][1] - t[i - 1][1]); return t[t.length - 1][1]; }
const step = (t, n) => { const a = Math.min(Math.abs(n), t.length - 1), i = Math.floor(a); return i >= t.length - 1 ? t[t.length - 1] : t[i] + (a - i) * (t[i + 1] - t[i]); };
const streetOf = (a) => String(a || "").toLowerCase().replace(/^[\d\s\-a-z]*?\d+[a-z]?\s+/, "").replace(/\s+(unit|apt|#).*$/, "").trim();
/** differences between comp r and subject s; x = { d miles, mo months, area: areaDiff(r, s) } */
export function physical(T, r, s, x) {
  const P = s.city ? T.city : T.suburb, o = {};
  o.beds = r.beds == null || s.beds == null ? step(P.bed, 1) : step(P.bed, r.beds - s.beds);
  if (r.fb != null && s.fb != null) { o.full = step(P.fb, r.fb - s.fb); o.half = step(P.hb, (r.hb || 0) - (s.hb || 0)); }
  else { const b = gap(r.baths, s.baths, 1), f = Math.floor(b); o.full = step(P.fb, f); o.half = b - f ? step(P.hb, 1) : 0; }
  o.size = r.sqft && s.sqft ? lerp(P.size, Math.exp(Math.abs(Math.log(r.sqft / s.sqft))) - 1) : lerp(P.size, .2);
  o.distance = lerp(P.mi, x.d ?? 1); o.age = lerp(P.age, r.year && s.year ? Math.abs(r.year - s.year) : 20);
  o.style = P.style * (r.style && s.style ? +(r.style !== s.style) : .5);
  o.area = s.city ? P.outside * +!!(x.area.school || x.area.muni) : P.school * +!!x.area.school + P.muni * +!!x.area.muni;
  o.street = streetOf(r.address) && streetOf(r.address) === streetOf(s.address) ? P.street : 0;
  o.recency = lerp(P.mo, x.mo ?? 12); return o;
}
/** c = conditionOf(r, tag, ctx). Measured: flip resale, no label, as-is buy, county Fair / Poor, price against assessed. The other levels are stand-ins. */
export function condition(T, r, c, { county = true, guess = true } = {}) {
  const K = T.cond, LV = { renovated: 0, high_end: K.unknown * .55, average: K.unknown, needs_work: K.unknown + K.fair_add, distressed: K.asis };
  if (c.level && !c.guessed) return LV[c.level] ?? K.unknown;
  if (c.source === "listing description") return ((LV[c.level] ?? K.unknown) + K.unknown) / 2;
  let v = K.unknown; const cc = String(r.county_cond || "").toUpperCase();
  if (county) v += cc === "FAIR" ? K.fair_add : /POOR|UNSOUND/.test(cc) ? K.poor_add : 0;
  if (guess && c.level) v += c.level === "renovated" ? K.guess_hi : K.guess_lo;
  return Math.max(0, Math.min(v, K.asis));
}
export const sum = (o) => Object.values(o).reduce((a, b) => a + b, 0);
export function appraisal(r, s, x) { const W = APPR; return W.mile * Math.min(x.d, 3) + W.month * x.mo + W.size * Math.min(Math.abs(Math.log((r.sqft || s.sqft) / s.sqft)), .7) + W.bed * Math.min(gap(r.beds, s.beds, 1), 3) + W.bath * Math.min(gap(r.baths, s.baths, 1), 3)
  + W.decade * Math.min(gap(r.year, s.year, 20), 60) / 10 + W.style * (r.style && s.style ? +(r.style !== s.style) : .5) + W.muni * +!!x.area.muni + W.school * +!!x.area.school; }
