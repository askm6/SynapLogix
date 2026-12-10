/**
 * Every screen and every action of the interface, in mock mode, the way a planner uses them (CU-01 to
 * CU-08). Each test also fails if the page logs an error or throws, so a broken screen cannot pass.
 */
import { expect, test, type Page } from '@playwright/test';

function watchErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(`pageerror: ${e.message}`));
  page.on('console', (m) => {
    // The public routing service may be unreachable from a test machine; the app handles that itself.
    if (
      m.type() === 'error' &&
      !/routing\.openstreetmap|project-osrm|ERR_|Failed to load resource/.test(m.text())
    )
      errors.push(`console: ${m.text()}`);
  });
  page.on('dialog', (d) => void d.accept());
  return errors;
}

const csv = (name: string, text: string) => ({ name, mimeType: 'text/csv', buffer: Buffer.from(text) });

async function optimize(page: Page, algorithm: RegExp) {
  await page.goto('/optimizacion');
  await page.getByRole('radio', { name: algorithm }).check();
  await page.getByRole('button', { name: 'Optimizar' }).click();
  await expect(page.getByText('Optimización terminada.')).toBeVisible({ timeout: 40_000 });
}

test('navigation, language and theme on every screen', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Panel de control' })).toBeVisible();
  await expect(page.getByText(/a toda la España peninsular/)).toBeVisible();
  // Mataró's time in the header (CET or CEST) and the fuel prices of Mataró on Home.
  await expect(
    page.getByRole('link', { name: /Hora de Mataró: \d{2}:\d{2}:\d{2} · horario de (invierno|verano)/ }),
  ).toBeVisible();
  await expect(page.getByText('Combustible en Mataró')).toBeVisible();
  await expect(page.getByRole('listitem').filter({ hasText: 'Gasóleo A' })).toBeVisible();
  await expect(page.locator('footer')).toContainText(
    'Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet',
  );
  const screens: [string, string][] = [
    ['Datos', 'Datos'],
    ['Flota', 'Flota'],
    ['Optimización', 'Optimización'],
    ['Resultados', 'Resultados'],
    ['Mapa', 'Mapa y simulador'],
    ['Comparar', 'Comparar'],
    ['Método', 'Cómo se calculan las rutas'],
    ['Inicio', 'Panel de control'],
  ];
  for (const [link, title] of screens) {
    await page.getByRole('navigation').getByRole('link', { name: link, exact: true }).click();
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
  }
  await page.getByRole('button', { name: 'en', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await page.getByRole('button', { name: 'es', exact: true }).click();
  await expect(page.locator('html')).toHaveClass(/dark/);
  await page.getByRole('button', { name: 'Cambiar a modo claro' }).click();
  await expect(page.locator('html')).not.toHaveClass(/dark/);
  await page.getByRole('button', { name: 'Cambiar a modo oscuro' }).click();
  await expect(page.locator('html')).toHaveClass(/dark/);
  // An unknown address keeps the app shell and offers the way back.
  await page.goto('/esta-pagina-no-existe');
  await expect(page.getByRole('heading', { name: 'Página no encontrada' })).toBeVisible();
  await page.getByRole('link', { name: 'Volver al inicio' }).click();
  await expect(page.getByRole('heading', { name: 'Panel de control' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('Data: scenarios, orders, generator, catalog and file import (CU-01, CU-02)', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/datos');
  await expect(page.getByRole('cell', { name: 'S1 Pequeño' }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Ver pedidos S1 Pequeño' }).click();
  await expect(page.getByText('Pedidos de S1 Pequeño')).toBeVisible();
  await expect(page.getByText('50 filas')).toBeVisible();

  // Generator: S2 template, same seed and parameters always give the same scenario.
  await page.getByRole('button', { name: 'Generar escenario' }).click();
  await expect(page.getByText('Escenario «S2 Mediano» generado: 200 pedidos.')).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.getByRole('cell', { name: 'S2 Mediano' }).first()).toBeVisible();
  await page.getByRole('button', { name: 'Eliminar S2 Mediano' }).click();
  await expect(page.getByRole('cell', { name: 'S2 Mediano' })).toHaveCount(0);

  // Catalog: only mainland Spain.
  await page.getByRole('tab', { name: 'Catálogo' }).click();
  const destinationSearch = page.getByPlaceholder('Buscar…').nth(1);
  await expect(page.getByText('48 filas', { exact: true })).toBeVisible(); // Mataró and the 47 destinations
  await destinationSearch.fill('Zaragoza');
  await expect(page.getByRole('cell', { name: 'Zaragoza' })).toBeVisible();
  for (const outside of ['Lisboa', 'Porto', 'Andorra']) {
    await destinationSearch.fill(outside);
    await expect(page.getByText('0 filas', { exact: true })).toBeVisible();
  }

  // Import: a valid products file.
  await page.getByRole('tab', { name: 'Importar' }).click();
  await page.getByRole('tab', { name: 'Productos' }).click();
  await page
    .locator('input[type=file]')
    .first()
    .setInputFiles(
      csv(
        'products.csv',
        'product_id;name;sale_price;manufacturing_days;shelf_life_days\nP901;Kefir;2.5;1;10\nP902;Gazpacho;3.1;1;7\n',
      ),
    );
  await expect(page.getByText('2 filas válidas')).toBeVisible();
  await page.getByRole('button', { name: 'Importar', exact: true }).click();
  await expect(page.getByText('Importación completada: 2 registros.')).toBeVisible();

  // Import: a destinations file with a bad number is rejected row by row.
  await page.getByRole('tab', { name: 'Destinos' }).click();
  await page
    .locator('input[type=file]')
    .first()
    .setInputFiles(
      csv('destinations.csv', 'destination_id;name;latitude;longitude\nD900;Teruel Norte;forty;-1.1\n'),
    );
  await expect(page.getByText('No es un número válido')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Importar', exact: true })).toHaveCount(0);

  // Import: orders and lines that reference the catalog become a new scenario.
  await page.getByRole('tab', { name: 'Pedidos y líneas' }).click();
  const inputs = page.locator('input[type=file]');
  await inputs
    .nth(0)
    .setInputFiles(
      csv(
        'orders.csv',
        'order_id;order_date;customer_id;destination_id\nX1;2026-11-12;C001;D026\nX2;2026-11-12;C002;D047\n',
      ),
    );
  await inputs
    .nth(1)
    .setInputFiles(csv('lines.csv', 'order_id;product_id;quantity\nX1;P001;100\nX2;P002;50\n'));
  await expect(page.getByText('4 filas válidas')).toBeVisible(); // 2 orders and their 2 lines
  await page.getByLabel('Nombre del escenario').fill('Pedidos de prueba');
  await page.getByRole('button', { name: 'Importar', exact: true }).click();
  await expect(page.getByText('Importación completada: 2 registros.')).toBeVisible();
  await page.getByRole('tab', { name: 'Escenarios' }).click();
  await expect(page.getByRole('cell', { name: 'Pedidos de prueba' }).first()).toBeVisible();
  expect(errors).toEqual([]);
});

test('Fleet: validation, test fleet and saved configurations (CU-04)', async ({ page }) => {
  const errors = watchErrors(page);
  await page.goto('/flota');
  const capacity = page.getByLabel('Capacidad del camión');
  await capacity.fill('0');
  await page.getByRole('button', { name: 'Guardar configuración' }).click();
  await expect(page.getByText('Debe ser mayor que 0')).toBeVisible();
  const consumption = page.getByLabel('Consumo de gasóleo');
  await consumption.fill('150');
  await page.getByRole('button', { name: 'Guardar configuración' }).click();
  await expect(page.getByText('Debe ser como máximo 100')).toBeVisible();
  await page.getByRole('button', { name: 'Usar flota de prueba de la memoria' }).click();
  await expect(capacity).toHaveValue('60000');
  await expect(consumption).toHaveValue('32');
  await expect(page.getByText(/por km con el gasóleo a/)).toBeVisible();
  await page.getByRole('checkbox').check();
  await page.getByLabel('Horas máximas de conducción al día').fill('9');
  await page.getByRole('button', { name: 'Guardar configuración' }).click();
  await expect(page.getByText('Configuración guardada y activa.')).toBeVisible();
  await expect(page.getByRole('cell', { name: 'F002' })).toBeVisible();
  expect(errors).toEqual([]);
});

test('Optimization, Results, Map and Compare (CU-05 to CU-08)', async ({ page }) => {
  test.setTimeout(150_000);
  const errors = watchErrors(page);
  await optimize(page, /^Clarke-Wright/);
  await optimize(page, /^Metaheurística/);

  // Results: KPIs, validator, routes with their stops, infeasible orders and both CSV exports.
  await page.getByRole('button', { name: 'Ver resultados' }).click();
  await expect(page).toHaveURL(/\/resultados\/RUN/);
  const kpiLabels = [
    'Camiones',
    'Km totales',
    'Gasóleo consumido',
    'Coste de combustible',
    'Ventas',
    'Beneficio',
  ];
  for (const kpi of [...kpiLabels, 'Ocupación media', 'Pedidos servidos'])
    await expect(page.getByText(kpi, { exact: true }).first()).toBeVisible();
  await expect(page.getByText(/Validación: ninguna ruta supera/)).toBeVisible();
  await page.locator('button[aria-expanded="false"]').first().click();
  await expect(page.getByRole('columnheader', { name: 'Llegada estimada' }).first()).toBeVisible();
  await expect(page.getByText('Pedidos inviables (2)')).toBeVisible();
  for (const name of ['Exportar rutas (CSV)', 'Exportar indicadores (CSV)']) {
    const download = page.waitForEvent('download');
    await page.getByRole('button', { name }).click();
    expect((await download).suggestedFilename()).toMatch(/\.csv$/);
  }

  // Map and simulator.
  await page.getByRole('link', { name: 'Abrir mapa y simulador' }).click();
  await expect(page.locator('.leaflet-container')).toBeVisible();
  await page.getByLabel('Velocidad').selectOption({ label: '24 h/s' });
  await page.getByRole('button', { name: 'Reproducir' }).click();
  await expect(page.getByText(/Camiones en ruta: [1-9]/)).toBeVisible({ timeout: 10_000 });
  await page.getByRole('button', { name: 'Pausa' }).click();
  await page.getByRole('button', { name: 'Reiniciar' }).click();
  await expect(page.getByText('Camiones en ruta: 0/21')).toBeVisible();

  // Compare: both runs side by side, then delete one.
  await page.getByRole('navigation').getByRole('link', { name: 'Comparar' }).click();
  await page.getByRole('checkbox').nth(0).check();
  await page.getByRole('checkbox').nth(1).check();
  await expect(page.getByRole('columnheader', { name: /RUN0002/ })).toBeVisible();
  await expect(page.getByText('vs. referencia').first()).toBeVisible();
  await page.getByRole('button', { name: 'Eliminar ejecución RUN0001' }).click();
  await expect(page.getByText('RUN0001')).toHaveCount(0);

  // Reset demo: back to the initial data.
  await page.getByRole('button', { name: 'Restablecer demo' }).click();
  await expect(page.getByText('Todavía no hay ninguna ejecución.')).toBeVisible();
  expect(errors).toEqual([]);
});
