// Figure 4 of the report: scalability of the optimisers, drawn as SVG from the "scalability" rows of
// backend/benchmark_results.json (written by backend/benchmark.py). render.mjs turns it into SVG and PNG.

const FONT = 'Helvetica, Arial, sans-serif';
const INK = '#111827'; // titles
const TEXT = '#374151'; // axis labels and values
const GRID = '#E5E7EB';
const SERIES = {
  clarke_wright: { label: 'Clarke-Wright', color: '#6B7280', width: 2, markers: true },
  simulated_annealing: { label: 'Simulated annealing', color: '#1D8FE8', width: 2.5, markers: true },
  ortools: { label: 'OR-Tools', color: '#F47230', width: 2.5, markers: true },
  lower_bound: { label: 'Lower bound', color: '#1F2937', width: 1.5, markers: false, dash: '5 4' },
};

const W = 880;
const H = 388;
const TOP = 92;
const BOTTOM = 306;
const TICKS_X = [50, 100, 200, 300, 400, 500];

const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
const text = (x, y, s, { size = 12, anchor = 'middle', fill = TEXT, weight = 400, extra = '' } = {}) =>
  `<text x="${x}" y="${y}" font-family="${FONT}" font-size="${size}" font-weight="${weight}" fill="${fill}" text-anchor="${anchor}"${extra}>${esc(s)}</text>`;

/** Spread the end labels of one x so that no two are closer than `gap` pixels, keeping their order. */
function spread(items, gap = 13) {
  const sorted = [...items].sort((a, b) => a.y - b.y);
  for (let i = 1; i < sorted.length; i++) sorted[i].y = Math.max(sorted[i].y, sorted[i - 1].y + gap);
  return sorted;
}

/** One panel: axes, grid, the lines of `series` and selective value labels. */
function panel({ left, right, title, yTitle, yMax, yStep, xs, series, labels }) {
  const x = (v) => left + ((v - 30) / (520 - 30)) * (right - left);
  const y = (v) => BOTTOM - (v / yMax) * (BOTTOM - TOP);
  const out = [text((left + right) / 2, 30, title, { size: 15, fill: INK, weight: 600 })];
  for (let v = 0; v <= yMax; v += yStep) {
    out.push(`<line x1="${left}" x2="${right}" y1="${y(v)}" y2="${y(v)}" stroke="${GRID}" stroke-width="1"/>`);
    out.push(text(left - 8, y(v) + 4, v, { anchor: 'end' }));
  }
  out.push(`<line x1="${left}" x2="${right}" y1="${BOTTOM}" y2="${BOTTOM}" stroke="#9CA3AF" stroke-width="1"/>`);
  for (const v of TICKS_X) {
    out.push(`<line x1="${x(v)}" x2="${x(v)}" y1="${BOTTOM}" y2="${BOTTOM + 5}" stroke="#9CA3AF" stroke-width="1"/>`);
    out.push(text(x(v), BOTTOM + 19, v));
  }
  out.push(text((left + right) / 2, BOTTOM + 40, 'Orders', { size: 13 }));
  const cy = (TOP + BOTTOM) / 2;
  out.push(text(left - 44, cy, yTitle, { size: 13, extra: ` transform="rotate(-90 ${left - 44} ${cy})"` }));
  for (const { key, values } of series) {
    const s = SERIES[key];
    const points = values.map((v, i) => `${x(xs[i]).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
    out.push(`<polyline points="${points}" fill="none" stroke="${s.color}" stroke-width="${s.width}" stroke-linejoin="round" stroke-linecap="round"${s.dash ? ` stroke-dasharray="${s.dash}"` : ''}/>`);
    if (s.markers)
      for (const [i, v] of values.entries())
        out.push(`<circle cx="${x(xs[i])}" cy="${y(v)}" r="4" fill="${s.color}" stroke="white" stroke-width="2"/>`);
  }
  const end = spread(labels.filter((l) => !l.above).map((l) => ({ ...l, y: y(l.value) + 4 })));
  for (const l of end) out.push(text(x(l.at) + 9, l.y, l.text, { size: 11, anchor: 'start' }));
  for (const l of labels.filter((l) => l.above)) out.push(text(x(l.at), y(l.value) - 11, l.text, { size: 11 }));
  return out.join('\n');
}

/** Legend rows: a short line (with a marker when the series has them) and its name. */
function legend(left, top, rows) {
  const out = [];
  rows.forEach((keys, r) => {
    let at = left;
    const y = top + r * 18;
    for (const key of keys) {
      const s = SERIES[key];
      out.push(`<line x1="${at}" x2="${at + 22}" y1="${y}" y2="${y}" stroke="${s.color}" stroke-width="${s.width}"${s.dash ? ` stroke-dasharray="${s.dash}"` : ''}/>`);
      if (s.markers) out.push(`<circle cx="${at + 11}" cy="${y}" r="4" fill="${s.color}"/>`);
      out.push(text(at + 28, y + 4, s.label, { anchor: 'start' }));
      at += 150;
    }
  });
  return out.join('\n');
}

export function scalabilitySvg(results) {
  const rows = results.scalability;
  const xs = rows.map((r) => r.orders);
  const last = rows.at(-1);
  const ms = rows.map((r) => r.clarke_wright_seconds * 1000);
  const peak = ms.indexOf(Math.max(...ms));
  const trucks = panel({
    left: 78, right: 404, title: 'Trucks needed', yTitle: 'Trucks', yMax: 250, yStep: 50, xs,
    series: [
      { key: 'lower_bound', values: rows.map((r) => r.lower_bound) },
      { key: 'clarke_wright', values: rows.map((r) => r.clarke_wright_trucks) },
      { key: 'ortools', values: rows.map((r) => r.ortools_trucks) },
      { key: 'simulated_annealing', values: rows.map((r) => r.simulated_annealing_trucks) },
    ],
    labels: ['clarke_wright_trucks', 'simulated_annealing_trucks', 'ortools_trucks', 'lower_bound'].map((k) => ({
      at: last.orders, value: last[k], text: last[k],
    })),
  });
  const time = panel({
    left: 528, right: 854, title: 'Computation time of Clarke-Wright', yTitle: 'Time (ms)',
    yMax: Math.max(300, Math.ceil(Math.max(...ms) / 50) * 50), yStep: 50, xs,
    series: [{ key: 'clarke_wright', values: ms }],
    labels: [...new Set([peak, ms.length - 1])].map((i) => ({ at: xs[i], value: ms[i], text: `${Math.round(ms[i])} ms`, above: true })),
  });
  return [
    `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}">`,
    `<rect width="${W}" height="${H}" fill="white"/>`,
    trucks,
    legend(96, 52, [['clarke_wright', 'simulated_annealing'], ['ortools', 'lower_bound']]),
    time,
    text(W / 2, H - 8, 'Figure 4. Scalability of the optimisers (simulated annealing and OR-Tools limited to 20 s per run)', { size: 13, fill: INK }),
    '</svg>',
  ].join('\n');
}
