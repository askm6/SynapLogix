// Renders the figures of the report to SVG and PNG (2x), with no system install:
//   cd frontend && npm install --no-save @viz-js/viz && node ../docs/diagrams/render.mjs
// Figures 1 to 3 are every docs/diagrams/*.dot, laid out by Graphviz running as WebAssembly (@viz-js/viz);
// figure 4 is drawn from backend/benchmark_results.json (fig4-scalability.mjs). The PNG is taken with the
// Playwright Chromium the frontend tests already use.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { scalabilitySvg } from './fig4-scalability.mjs';

const here = dirname(fileURLToPath(import.meta.url));
// The packages live in frontend/node_modules, not next to this script.
const fromFrontend = createRequire(join(here, '..', '..', 'frontend', 'package.json'));
const load = (name) => import(pathToFileURL(fromFrontend.resolve(name)).href);
// CommonJS packages expose their exports under `default` when imported this way.
const named = (mod) => ({ ...mod.default, ...mod });
const { instance } = named(await load('@viz-js/viz'));
const { chromium } = named(await load('@playwright/test'));
const viz = await instance();
const browser = await chromium.launch();
const page = await browser.newPage({ deviceScaleFactor: 2 });

async function save(name, svg) {
  const base = join(here, name);
  writeFileSync(`${base}.svg`, svg);
  await page.setContent(`<html><body style="margin:0;background:white">${svg}</body></html>`);
  await page.locator('svg').screenshot({ path: `${base}.png` });
  console.log(`rendered ${name}`);
}

for (const file of readdirSync(here).filter((f) => f.endsWith('.dot'))) {
  const source = readFileSync(join(here, file), 'utf8');
  // A figure laid out by hand says so with layout=neato (fixed positions); the others are laid out by dot.
  const engine = /layout\s*=\s*"?neato/.test(source) ? 'neato' : 'dot';
  await save(file.replace(/\.dot$/, ''), viz.renderString(source, { format: 'svg', engine }));
}
const benchmark = JSON.parse(readFileSync(join(here, '..', '..', 'backend', 'benchmark_results.json'), 'utf8'));
await save('fig4-scalability', scalabilitySvg(benchmark));
await browser.close();
