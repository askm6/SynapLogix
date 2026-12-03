// Renders every docs/diagrams/*.dot to SVG and PNG (2x), with no system install:
//   cd frontend && npm install --no-save @viz-js/viz && node ../docs/diagrams/render.mjs
// Graphviz runs as WebAssembly (@viz-js/viz); the PNG is taken with the Playwright Chromium the
// frontend tests already use.
import { readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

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

for (const file of readdirSync(here).filter((f) => f.endsWith('.dot'))) {
  const svg = viz.renderString(readFileSync(join(here, file), 'utf8'), { format: 'svg', engine: 'dot' });
  const base = join(here, file.replace(/\.dot$/, ''));
  writeFileSync(`${base}.svg`, svg);
  await page.setContent(`<html><body style="margin:0;background:white">${svg}</body></html>`);
  await page.locator('svg').screenshot({ path: `${base}.png` });
  console.log(`rendered ${file}`);
}
await browser.close();
