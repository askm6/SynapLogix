/// <reference lib="dom" />
/// <reference lib="dom.iterable" />
/**
 * Responsive layout of every screen, from a small phone to a wide desktop: nothing may stick out of the window
 * (no sideways scrolling of the page) and nothing may stick out of its box (cards, panes, buttons, links).
 * Tables and other scrolling areas may scroll inside their box; that is what they are for.
 */
import { expect, test, type Page } from '@playwright/test';

const SIZES = [
  { width: 320, height: 640 },
  { width: 375, height: 812 },
  { width: 768, height: 1024 },
  { width: 1280, height: 800 },
  { width: 1536, height: 900 },
];

const SCREENS = [
  '/',
  '/datos',
  '/datos#Importar',
  '/datos#Catálogo',
  '/flota',
  '/optimizacion',
  '/resultados',
  '/mapa',
  '/comparar',
  '/metodo',
];

/** Elements outside the window or outside the box that contains them, described for the failure message. */
function layoutProblems(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const problems: string[] = [];
    const describe = (el: Element) =>
      `${el.tagName.toLowerCase()} "${(el.textContent ?? '').trim().replace(/\s+/g, ' ').slice(0, 40)}"`;
    const visible = (el: Element) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== 'hidden';
    };
    const scrollsOrClips = (el: Element) => /(auto|scroll|hidden|clip)/.test(getComputedStyle(el).overflow);
    /** Whether something between the element and the box (the box included) scrolls or clips it. */
    const contained = (el: Element, box: Element) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        if (scrollsOrClips(p)) return true;
        if (p === box) return false;
      }
      return false;
    };
    const width = document.documentElement.clientWidth;
    if (document.documentElement.scrollWidth > width)
      problems.push(`the page is ${document.documentElement.scrollWidth - width}px wider than the window`);
    for (const box of document.querySelectorAll('.glass, .glass-subtle, .glass-strong, button, a')) {
      if (!visible(box) || box.classList.contains('sr-only')) continue;
      const b = box.getBoundingClientRect();
      for (const el of box.querySelectorAll('*')) {
        if (!visible(el) || contained(el, box)) continue;
        if (['absolute', 'fixed'].includes(getComputedStyle(el).position)) continue;
        const r = el.getBoundingClientRect();
        if (
          r.left < b.left - 1.5 ||
          r.right > b.right + 1.5 ||
          r.top < b.top - 1.5 ||
          r.bottom > b.bottom + 1.5
        ) {
          problems.push(`${describe(el)} sticks out of ${describe(box)}`);
          break;
        }
      }
    }
    return problems;
  });
}

test('every screen fits the window and its boxes, from 320 px to 1536 px', async ({ page }) => {
  test.setTimeout(180_000);
  // One run, so Results, Map and Compare show their real content.
  await page.goto('/optimizacion');
  await page.getByRole('radio', { name: /^Clarke-Wright/ }).check();
  await page.getByRole('button', { name: 'Optimizar' }).click();
  await expect(page.getByText('Optimización terminada.')).toBeVisible({ timeout: 40_000 });

  const found: string[] = [];
  for (const size of SIZES) {
    await page.setViewportSize(size);
    for (const screen of SCREENS) {
      const [path, tab] = screen.split('#');
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
      if (tab) await page.getByRole('tab', { name: tab }).click();
      await page.waitForTimeout(400);
      for (const problem of await layoutProblems(page)) found.push(`${size.width}px ${screen}: ${problem}`);
    }
  }
  expect(found).toEqual([]);
});
