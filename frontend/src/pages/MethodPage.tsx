/**
 * Method screen: the formulas and diagrams the calculation core uses to plan the routes, step by step, with
 * worked examples computed by the same functions as the in-browser solver (Haversine x 1.25, driving-time
 * rules, Clarke-Wright savings, simulated annealing). It reads no data, so it works with or without the API.
 */
import type { ReactNode } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Card, PageHeader, cx } from '@/components/ui';
import { useI18n } from '@/i18n';
import type { Language } from '@/app/store';
import {
  ROAD_FACTOR,
  SA_COOLING,
  SA_T0,
  TRUCK_WEIGHT,
  haversineKm,
  withRestBreaks,
} from '@/services/mocks/solver/core';

// --------------------------------------------------------------------------------- Worked examples
// Coordinates of data/destinations.csv (D000 Mataró, D047 Zaragoza, D026 Madrid).
const MATARO = { lat: 41.5381, lon: 2.4447 };
const ZARAGOZA = { lat: 41.6488, lon: -0.8891 };
const MADRID = { lat: 40.4168, lon: -3.7038 };
const road = (a: typeof MATARO, b: typeof MATARO) => haversineKm(a.lat, a.lon, b.lat, b.lon) * ROAD_FACTOR;

const STRAIGHT_MADRID = haversineKm(MATARO.lat, MATARO.lon, MADRID.lat, MADRID.lon);
const D0Z = road(MATARO, ZARAGOZA);
const D0M = road(MATARO, MADRID);
const DZM = road(ZARAGOZA, MADRID);
const SEPARATE = 2 * D0Z + 2 * D0M;
const MERGED = D0Z + DZM + D0M;
const SAVING = D0Z + D0M - DZM;

const SPEED = 70; // km/h, fleet F002
const MAX_DRIVING = 9; // h per day, fleet F002
const DRIVE_MADRID = D0M / SPEED;
const ELAPSED_MADRID = withRestBreaks({ max_driving_hours: MAX_DRIVING }, DRIVE_MADRID);
const CONSUMPTION = 40; // L/100 km, fleet F002
const DIESEL = 1.608; // €/L, price in Mataró used in the examples of the report
const COST_PER_KM = (CONSUMPTION / 100) * DIESEL;

const DELTA_KM = 100; // a move that adds 100 km
const ITERATIONS = 10_000;
const COOLING_CURVE = Array.from({ length: ITERATIONS / 250 + 1 }, (_, i) => {
  const k = i * 250;
  const t = SA_T0 * SA_COOLING ** k;
  return { k, t: Math.round(t * 10) / 10, p: Math.round(Math.exp(-DELTA_KM / t) * 1000) / 10 };
});

// ------------------------------------------------------------------------------------------- Text
const TEXT = {
  es: {
    title: 'Cómo se calculan las rutas',
    subtitle: 'Las fórmulas que usa SynapLogix, en el orden en que se aplican, con ejemplos reales.',
    pipeline: ['Datos', 'Fechas', 'Distancias y tiempos', 'Clarke-Wright', 'Mejora', 'Validación'],
    s1: '1. Fechas: cuándo sale y cuándo caduca cada pedido',
    s1a: 'La fabricación empieza al día siguiente del pedido; el pedido sale de Mataró a las 08:00 del día en que su producto más lento está fabricado.',
    s1b: 'Caducidad literal del enunciado: el mínimo, entre los productos del pedido, de pedido + fabricación + días de caducidad. Debe llegar antes de las 23:59 de ese día.',
    s1ex: 'Ejemplo: pedido del 1 de diciembre con dos productos, A (2 días de fabricación, 5 de caducidad) y B (4 y 10). Sale el 6 a las 08:00 y debe llegar antes del 8 a las 23:59. Si la caducidad cae antes de la salida, el pedido no se puede servir (ERR-05).',
    ready: 'sale',
    expiry: 'caduca',
    making: 'fabricación',
    order: 'pedido',
    window: 'ventana de entrega',
    s2: '2. Distancias, tiempos y coste',
    s2a: 'Distancia en línea recta entre dos puntos de la Tierra (fórmula de Haversine, R = 6.371 km), multiplicada por 1,25 para aproximar la carretera.',
    s2b: 'Tiempo de conducción a velocidad media constante. Con un solo conductor se añade una pausa de 45 min cada 4,5 h y un descanso de 11 h cada día de conducción (Reglamento (CE) 561/2006).',
    s2c: 'Coste por km: el consumo del camión por el precio del gasóleo en Mataró.',
    straight: 'línea recta',
    byRoad: 'por carretera (×1,25)',
    s2ex: (k: string, h: string, e: string, c: string) =>
      `Mataró → Madrid: ${k}. A 70 km/h son ${h} al volante; con un límite de 9 h diarias, el camión llega ${e} después de salir. Con 40 L/100 km y gasóleo a 1,608 €/L, cada km cuesta ${c}.`,
    s3: '3. Clarke-Wright: unir rutas que ahorran kilómetros',
    s3a: 'Se empieza con un camión por pedido (ida y vuelta). Para cada par de destinos se calcula el ahorro de servirlos en la misma ruta, y se unen de mayor a menor ahorro mientras quepan en el camión y lleguen antes de caducar.',
    before: 'Antes: dos camiones',
    after: 'Después: un camión',
    s3ex: (sep: string, mer: string, s: string) =>
      `Zaragoza y Madrid por separado suman ${sep}; en una sola ruta, ${mer}. El ahorro es ${s}, y además se usa un camión menos.`,
    s4: '4. Metaheurística: recocido simulado',
    s4a: 'Parte de la solución de Clarke-Wright. Cada camión cuesta como 100.000 km, así que quitar un camión siempre compensa más que acortar rutas.',
    s4b: 'En cada iteración prueba un cambio al azar. Si mejora, lo acepta; si empeora en Δ km, lo acepta con esta probabilidad, que baja a medida que la temperatura se enfría. Así puede salir de soluciones que solo parecen buenas.',
    moves: 'Los tres movimientos',
    relocate: 'Reubicar: un pedido pasa a otra ruta',
    swap: 'Intercambiar: dos rutas cambian un pedido',
    twoOpt: '2-opt: se invierte un tramo y desaparece un cruce',
    chart: (d: number) => `Temperatura y probabilidad de aceptar un cambio que añade ${d} km`,
    temp: 'Temperatura T',
    prob: 'Probabilidad de aceptar (%)',
    iteration: 'Iteración',
    s5: '5. Comprobaciones y OR-Tools',
    s5a: 'Cota inferior: ningún plan puede usar menos camiones que las unidades totales divididas por la capacidad, redondeado hacia arriba. Sirve para saber lo lejos que está una solución del óptimo.',
    s5b: 'Validador independiente: vuelve a comprobar cada ruta (capacidad, caducidad y que cada pedido se sirve una sola vez) antes de guardar el resultado.',
    s5c: 'OR-Tools resuelve el mismo problema con su propia búsqueda: una primera solución por el arco más barato (PATH_CHEAPEST_ARC) y búsqueda local guiada (GUIDED_LOCAL_SEARCH) durante el tiempo límite, con el mismo coste fijo por camión.',
    where: 'Dónde está en el código',
    v: {
      departure: 'Salida',
      expiry: 'Caducidad',
      cost: 'coste',
      trucks: 'camiones',
      units: 'unidades',
      capacity: 'capacidad',
      accept: 'aceptar',
      consumption: 'consumo',
      price: 'precio',
    },
  },
  en: {
    title: 'How the routes are calculated',
    subtitle: 'The formulas SynapLogix uses, in the order they are applied, with real examples.',
    pipeline: ['Data', 'Dates', 'Distances and times', 'Clarke-Wright', 'Improvement', 'Validation'],
    s1: '1. Dates: when each order leaves and when it expires',
    s1a: 'Manufacturing starts the day after the order; the order leaves Mataró at 08:00 on the day its slowest product is made.',
    s1b: "The brief's literal expiry: the minimum, over the order's products, of order date + manufacturing + shelf-life days. It must arrive before 23:59 that day.",
    s1ex: 'Example: an order of 1 December with two products, A (2 manufacturing days, 5 shelf-life days) and B (4 and 10). It leaves on the 6th at 08:00 and must arrive before 23:59 on the 8th. If the expiry falls before the departure, the order cannot be served (ERR-05).',
    ready: 'leaves',
    expiry: 'expires',
    making: 'manufacturing',
    order: 'order',
    window: 'delivery window',
    s2: '2. Distances, times and cost',
    s2a: 'Straight-line distance between two points on the Earth (Haversine formula, R = 6,371 km), multiplied by 1.25 to approximate the road.',
    s2b: 'Driving time at a constant average speed. With a single driver, a 45-minute break every 4.5 h and an 11-hour rest every driving day are added (Regulation (EC) 561/2006).',
    s2c: "Cost per km: the truck's consumption times the diesel price in Mataró.",
    straight: 'straight line',
    byRoad: 'by road (×1.25)',
    s2ex: (k: string, h: string, e: string, c: string) =>
      `Mataró → Madrid: ${k}. At 70 km/h that is ${h} at the wheel; with a 9-hour daily limit, the truck arrives ${e} after leaving. At 40 L/100 km and diesel at €1.608/L, each km costs ${c}.`,
    s3: '3. Clarke-Wright: merging routes that save kilometres',
    s3a: 'It starts with one truck per order (out and back). For each pair of destinations it calculates the saving of serving them on the same route, and merges them from the largest saving down while they fit in the truck and arrive before they expire.',
    before: 'Before: two trucks',
    after: 'After: one truck',
    s3ex: (sep: string, mer: string, s: string) =>
      `Zaragoza and Madrid separately add up to ${sep}; on a single route, ${mer}. The saving is ${s}, and one truck fewer is used.`,
    s4: '4. Metaheuristic: simulated annealing',
    s4a: 'It starts from the Clarke-Wright solution. Each truck costs as much as 100,000 km, so removing a truck always pays off more than shortening routes.',
    s4b: 'Each iteration tries a random change. If it is better, it is accepted; if it is worse by Δ km, it is accepted with this probability, which falls as the temperature cools. This lets it escape solutions that only look good.',
    moves: 'The three moves',
    relocate: 'Relocate: an order moves to another route',
    swap: 'Swap: two routes exchange an order',
    twoOpt: '2-opt: a stretch is reversed and a crossing disappears',
    chart: (d: number) => `Temperature and probability of accepting a change that adds ${d} km`,
    temp: 'Temperature T',
    prob: 'Probability of accepting (%)',
    iteration: 'Iteration',
    s5: '5. Checks and OR-Tools',
    s5a: 'Lower bound: no plan can use fewer trucks than the total units divided by the capacity, rounded up. It shows how far a solution is from the optimum.',
    s5b: 'Independent validator: it checks every route again (capacity, expiry and that each order is served exactly once) before the result is saved.',
    s5c: 'OR-Tools solves the same problem with its own search: a first solution by the cheapest arc (PATH_CHEAPEST_ARC) and guided local search (GUIDED_LOCAL_SEARCH) for the time limit, with the same fixed cost per truck.',
    where: 'Where it is in the code',
    v: {
      departure: 'Departure',
      expiry: 'Expiry',
      cost: 'cost',
      trucks: 'trucks',
      units: 'units',
      capacity: 'capacity',
      accept: 'accept',
      consumption: 'consumption',
      price: 'price',
    },
  },
} satisfies Record<Language, unknown>;

// ------------------------------------------------------------------------------------- Building blocks
/** A formula set in a serif face, like a textbook; it scrolls sideways on a narrow phone. */
function Formula({ children, label }: { children: ReactNode; label?: string }) {
  return (
    <div className="glass-subtle overflow-x-auto rounded-2xl px-4 py-3">
      <div className="min-w-max text-center font-serif text-[17px] leading-relaxed text-fg">{children}</div>
      {label && <div className="mt-1 text-center text-xs text-muted">{label}</div>}
    </div>
  );
}

const V = ({ children }: { children: ReactNode }) => <i>{children}</i>;

function Example({ children }: { children: ReactNode }) {
  return (
    <p className="rounded-2xl border border-accent/25 bg-accent/5 px-4 py-3 text-sm leading-relaxed text-fg/90">
      {children}
    </p>
  );
}

function Code({ children }: { children: ReactNode }) {
  return <p className="text-xs text-muted">{children}</p>;
}

const svgText = { fill: 'var(--fg)', fontSize: 12 } as const;
const svgMuted = { fill: 'var(--muted)', fontSize: 11 } as const;

// ------------------------------------------------------------------------------------------ Diagrams
/** Timeline of the date example: order on the 1st, manufacturing 2nd–5th, leaves the 6th, expires the 8th. */
function DatesDiagram({ x }: { x: (typeof TEXT)['es'] }) {
  // Day d of December spans day(d) to day(d + 1); its number is written in the middle of that span.
  const day = (d: number) => 30 + (d - 1) * 36;
  return (
    <svg viewBox="0 0 640 162" className="mx-auto w-full max-w-[720px]" role="img" aria-label={x.s1}>
      <line x1={day(1)} x2={day(17)} y1={95} y2={95} stroke="var(--muted)" />
      <line x1={day(17)} x2={day(17)} y1={91} y2={99} stroke="var(--muted)" />
      {Array.from({ length: 16 }, (_, i) => i + 1).map((d) => (
        <g key={d}>
          <line x1={day(d)} x2={day(d)} y1={91} y2={99} stroke="var(--muted)" />
          <text x={day(d) + 18} y={116} textAnchor="middle" style={svgMuted}>
            {d}
          </text>
        </g>
      ))}
      <rect
        x={day(2)}
        y={70}
        width={day(6) - day(2)}
        height={16}
        rx={6}
        fill="var(--accent)"
        opacity={0.35}
      />
      <text x={(day(2) + day(6)) / 2} y={82} textAnchor="middle" style={svgText}>
        {x.making} (B: 4)
      </text>
      <rect
        x={day(6.33)}
        y={40}
        width={day(9) - day(6.33)}
        height={16}
        rx={6}
        fill="var(--ok)"
        opacity={0.3}
      />
      <text x={(day(6.33) + day(9)) / 2} y={52} textAnchor="middle" style={svgText}>
        {x.window}
      </text>
      {[
        { d: 1.5, y: 136, label: `${x.order} 1/12`, color: 'var(--fg)' },
        { d: 6.33, y: 136, label: `${x.ready} 6/12 08:00`, color: 'var(--accent)' },
        { d: 9, y: 154, label: `${x.expiry} (A) 8/12 23:59`, color: 'var(--danger)' },
        { d: 16, y: 136, label: `${x.expiry} (B) 15/12`, color: 'var(--muted)' },
      ].map(({ d, y, label, color }) => (
        <g key={label}>
          <circle cx={day(d)} cy={95} r={5} fill={color} />
          <text x={day(d)} y={y} textAnchor="middle" style={{ ...svgText, fill: color }}>
            {label}
          </text>
        </g>
      ))}
      <text x={day(1)} y={20} style={svgMuted}>
        {x.order} 1/12 · A: 1 + 2 + 5 = 8/12 · B: 1 + 4 + 10 = 15/12 · min = 8/12 23:59
      </text>
    </svg>
  );
}

/** Mataró and Madrid: the straight line of Haversine and the longer road it stands for. */
function DistanceDiagram({ x, f }: { x: (typeof TEXT)['es']; f: (n: number) => string }) {
  return (
    <svg viewBox="0 0 640 150" className="mx-auto w-full max-w-[720px]" role="img" aria-label={x.s2}>
      <path
        d="M 560 60 C 470 140, 330 10, 240 120 S 110 70, 80 95"
        fill="none"
        stroke="var(--accent)"
        strokeWidth={3}
      />
      <line x1={560} y1={60} x2={80} y2={95} stroke="var(--muted)" strokeDasharray="6 5" strokeWidth={2} />
      <circle cx={560} cy={60} r={7} fill="var(--fg)" />
      <circle cx={80} cy={95} r={7} fill="var(--fg)" />
      <text x={560} y={40} textAnchor="middle" style={svgText}>
        Mataró
      </text>
      <text x={80} y={122} textAnchor="middle" style={svgText}>
        Madrid
      </text>
      <text x={330} y={68} textAnchor="middle" style={svgMuted}>
        {x.straight}: {f(STRAIGHT_MADRID)}
      </text>
      <text x={330} y={140} textAnchor="middle" style={{ ...svgText, fill: 'var(--accent-ink)' }}>
        {x.byRoad}: {f(D0M)}
      </text>
    </svg>
  );
}

/** The saving of Clarke-Wright: two out-and-back trips merged into one round trip. */
function SavingsDiagram({ x, f }: { x: (typeof TEXT)['es']; f: (n: number) => string }) {
  type P = { x: number; y: number };
  const panel = (ox: number, merged: boolean, title: string) => {
    const depot = { x: ox + 250, y: 120 };
    const z = { x: ox + 160, y: 45 };
    const m = { x: ox + 40, y: 115 };
    const centre = { x: (depot.x + z.x + m.x) / 3, y: (depot.y + z.y + m.y) / 3 };
    /** An edge with its label beside the middle of the line, on the side away from the triangle. */
    const edge = (a: P, b: P, label: string, dashed = false) => {
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      const len = Math.hypot(b.x - a.x, b.y - a.y);
      let n = { x: -(b.y - a.y) / len, y: (b.x - a.x) / len };
      if (n.x * (mid.x - centre.x) + n.y * (mid.y - centre.y) < 0) n = { x: -n.x, y: -n.y };
      const off = 14 + Math.abs(n.x) * 34; // wider gap on steep edges, where the label runs across the line
      return (
        <g key={label}>
          <line
            x1={a.x}
            y1={a.y}
            x2={b.x}
            y2={b.y}
            stroke="var(--accent)"
            strokeWidth={2.5}
            strokeDasharray={dashed ? '5 4' : undefined}
          />
          <text x={mid.x + n.x * off} y={mid.y + n.y * off + 4} textAnchor="middle" style={svgMuted}>
            {label}
          </text>
        </g>
      );
    };
    const node = (p: P, name: string, above: boolean) => (
      <g key={name}>
        <circle cx={p.x} cy={p.y} r={6} fill="var(--fg)" />
        <text x={p.x} y={above ? p.y - 12 : p.y + 22} textAnchor="middle" style={svgText}>
          {name}
        </text>
      </g>
    );
    return (
      <g>
        <text x={ox + 150} y={14} textAnchor="middle" style={{ ...svgText, fontWeight: 600 }}>
          {title}
        </text>
        {merged
          ? [edge(depot, z, f(D0Z)), edge(z, m, f(DZM)), edge(m, depot, f(D0M))]
          : [edge(depot, z, `2 × ${f(D0Z)}`), edge(depot, m, `2 × ${f(D0M)}`, true)]}
        {node(depot, 'Mataró (0)', false)}
        {node(z, 'Zaragoza (i)', true)}
        {node(m, 'Madrid (j)', false)}
        <text
          x={ox + 150}
          y={182}
          textAnchor="middle"
          style={{ ...svgText, fill: 'var(--accent-ink)', fontWeight: 600 }}
        >
          Σ {f(merged ? MERGED : SEPARATE)}
        </text>
      </g>
    );
  };
  return (
    <svg viewBox="0 0 640 190" className="mx-auto w-full max-w-[720px]" role="img" aria-label={x.s3}>
      {panel(10, false, x.before)}
      {panel(330, true, x.after)}
    </svg>
  );
}

/** One annealing move on two routes from the depot: before (dashed, grey) and after (each route in its colour). */
function MoveSketch({ kind, caption }: { kind: 'relocate' | 'swap' | 'twoOpt'; caption: string }) {
  type Pt = [number, number];
  const depot = { x: 100, y: 112 };
  const SKETCHES: Record<typeof kind, { before: Pt[][]; after: Pt[][] }> = {
    // The order at (150, 25) leaves the first route and joins the second.
    relocate: {
      before: [
        [
          [40, 45],
          [75, 20],
          [150, 25],
        ],
        [[170, 60]],
      ],
      after: [
        [
          [40, 45],
          [75, 20],
        ],
        [
          [150, 25],
          [170, 60],
        ],
      ],
    },
    // The orders at (160, 25) and (60, 20) change routes and the crossing disappears.
    swap: {
      before: [
        [
          [30, 50],
          [160, 25],
        ],
        [
          [60, 20],
          [175, 65],
        ],
      ],
      after: [
        [
          [30, 50],
          [60, 20],
        ],
        [
          [160, 25],
          [175, 65],
        ],
      ],
    },
    // The middle stretch of one route is reversed.
    twoOpt: {
      before: [
        [
          [40, 40],
          [160, 40],
          [40, 78],
          [160, 78],
        ],
      ],
      after: [
        [
          [40, 40],
          [40, 78],
          [160, 78],
          [160, 40],
        ],
      ],
    },
  };
  const { before, after } = SKETCHES[kind];
  const colours = ['var(--accent)', 'var(--warn)'];
  const path = (pts: Pt[]) => `M ${depot.x} ${depot.y} ${pts.map(([px, py]) => `L ${px} ${py}`).join(' ')} Z`;
  return (
    <figure className="flex flex-col items-center gap-2">
      <svg viewBox="0 0 200 130" className="w-full max-w-[220px]" aria-hidden>
        {before.map((r, i) => (
          <path
            key={`b${i}`}
            d={path(r)}
            fill="none"
            stroke="var(--muted)"
            strokeDasharray="4 4"
            opacity={0.55}
          />
        ))}
        {after.map((r, i) => (
          <path key={`a${i}`} d={path(r)} fill="none" stroke={colours[i]} strokeWidth={2.5} />
        ))}
        {before.flat().map(([px, py]) => (
          <circle key={`${px}-${py}`} cx={px} cy={py} r={5} fill="var(--fg)" />
        ))}
        <rect x={depot.x - 7} y={depot.y - 7} width={14} height={14} rx={3} fill="var(--accent-ink)" />
      </svg>
      <figcaption className="text-center text-xs text-muted">{caption}</figcaption>
    </figure>
  );
}

// ---------------------------------------------------------------------------------------------- Page
export function MethodPage() {
  const { f, language } = useI18n();
  const x = TEXT[language];
  const km1 = (n: number) => `${f.dec(n)} km`;

  return (
    <>
      <PageHeader title={x.title} subtitle={x.subtitle} />
      <ol className="mb-6 flex flex-wrap items-center gap-2 text-[13px]" aria-label={x.title}>
        {x.pipeline.map((step, i) => (
          <li key={step} className="flex items-center gap-2">
            <span
              className={cx(
                'rounded-full border px-3 py-1 font-medium',
                i === 0 || i === x.pipeline.length - 1
                  ? 'border-line text-muted'
                  : 'border-accent/40 text-accent-ink',
              )}
            >
              {step}
            </span>
            {i < x.pipeline.length - 1 && <span className="text-muted">→</span>}
          </li>
        ))}
      </ol>

      <div className="flex flex-col gap-6">
        <Card title={x.s1}>
          <div className="flex flex-col gap-4">
            <p className="text-sm text-fg/90">{x.s1a}</p>
            <Formula>
              <V>{x.v.departure}</V> = <V>F</V> + 1 + max<sub>p</sub>(<V>TF</V>
              <sub>p</sub>) &nbsp;·&nbsp; 08:00
            </Formula>
            <p className="text-sm text-fg/90">{x.s1b}</p>
            <Formula>
              <V>{x.v.expiry}</V> = min<sub>p</sub>(<V>F</V> + <V>TF</V>
              <sub>p</sub> + <V>DC</V>
              <sub>p</sub>) &nbsp;·&nbsp; 23:59
            </Formula>
            <DatesDiagram x={x} />
            <Example>{x.s1ex}</Example>
            <Code>{x.where}: backend/synaplogix/models.py · order_ready_date, order_expiry_date</Code>
          </div>
        </Card>

        <Card title={x.s2}>
          <div className="flex flex-col gap-4">
            <p className="text-sm text-fg/90">{x.s2a}</p>
            <Formula>
              <V>d</V> = 1,25 · 2<V>R</V> · arcsin √( sin²(Δ<V>φ</V>/2) + cos <V>φ</V>
              <sub>1</sub> · cos <V>φ</V>
              <sub>2</sub> · sin²(Δ<V>λ</V>/2) )
            </Formula>
            <DistanceDiagram x={x} f={km1} />
            <p className="text-sm text-fg/90">{x.s2b}</p>
            <Formula>
              <V>t</V> = <V>d</V> / <V>v</V> &nbsp;&nbsp;&nbsp; <V>T</V> = <V>t</V> + 11 · ⌊<V>t</V>/9⌋ + 0,75
              · (⌊
              <V>t</V>/9⌋ + ⌊(<V>t</V> mod 9)/4,5⌋)
            </Formula>
            <p className="text-sm text-fg/90">{x.s2c}</p>
            <Formula>
              €/km = <V>{x.v.consumption}</V> (L/100 km) / 100 · <V>{x.v.price}</V> (€/L) &nbsp;&nbsp;&nbsp;{' '}
              <V>{x.v.cost}</V> = km · €/km
            </Formula>
            <Example>
              {x.s2ex(km1(D0M), f.hours(DRIVE_MADRID), f.hours(ELAPSED_MADRID), f.price(COST_PER_KM))}
            </Example>
            <Code>
              {x.where}: backend/synaplogix/routing.py · haversine_km, distance_matrix, with_rest_breaks
            </Code>
          </div>
        </Card>

        <Card title={x.s3}>
          <div className="flex flex-col gap-4">
            <p className="text-sm text-fg/90">{x.s3a}</p>
            <Formula>
              <V>s</V>(<V>i</V>, <V>j</V>) = <V>d</V>(0, <V>i</V>) + <V>d</V>(0, <V>j</V>) − <V>d</V>(<V>i</V>
              , <V>j</V>)
            </Formula>
            <SavingsDiagram x={x} f={km1} />
            <Example>{x.s3ex(km1(SEPARATE), km1(MERGED), km1(SAVING))}</Example>
            <Code>{x.where}: backend/synaplogix/routing.py · clarke_wright</Code>
          </div>
        </Card>

        <Card title={x.s4}>
          <div className="flex flex-col gap-4">
            <p className="text-sm text-fg/90">{x.s4a}</p>
            <Formula>
              <V>{x.v.cost}</V> = {f.int(TRUCK_WEIGHT)} · <V>{x.v.trucks}</V> + <V>km</V>
            </Formula>
            <p className="text-sm text-fg/90">{x.s4b}</p>
            <Formula>
              <V>P</V>({x.v.accept}) = <V>e</V>
              <sup>−Δ/T</sup> &nbsp;&nbsp;&nbsp; <V>T</V>
              <sub>k</sub> = {f.int(SA_T0)} · {String(SA_COOLING).replace('.', language === 'es' ? ',' : '.')}
              <sup>k</sup>
            </Formula>
            <h3 className="text-sm font-semibold text-fg">{x.moves}</h3>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <MoveSketch kind="relocate" caption={x.relocate} />
              <MoveSketch kind="swap" caption={x.swap} />
              <MoveSketch kind="twoOpt" caption={x.twoOpt} />
            </div>
            <h3 className="text-sm font-semibold text-fg">{x.chart(DELTA_KM)}</h3>
            <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
              <span className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 rounded bg-accent" aria-hidden />
                {x.temp}
              </span>
              <span className="flex items-center gap-1.5">
                <span className="h-0.5 w-4 rounded bg-warn" aria-hidden />
                {x.prob}
              </span>
            </div>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={COOLING_CURVE} margin={{ top: 8, right: 8, bottom: 8, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--line)" />
                  <XAxis
                    dataKey="k"
                    type="number"
                    domain={[0, ITERATIONS]}
                    ticks={[0, 2000, 4000, 6000, 8000, 10000]}
                    tickFormatter={(k: number) => f.int(k)}
                    tick={{ fill: 'var(--muted)', fontSize: 11 }}
                  />
                  <YAxis yAxisId="t" tick={{ fill: 'var(--muted)', fontSize: 11 }} width={48} />
                  <YAxis
                    yAxisId="p"
                    orientation="right"
                    domain={[0, 100]}
                    tick={{ fill: 'var(--muted)', fontSize: 11 }}
                    width={36}
                  />
                  <Tooltip
                    labelFormatter={(k) => `${x.iteration} ${f.int(Number(k))}`}
                    contentStyle={{
                      background: 'var(--glass-strong)',
                      border: '1px solid var(--line)',
                      borderRadius: 12,
                      color: 'var(--fg)',
                    }}
                  />
                  <Line
                    yAxisId="t"
                    dataKey="t"
                    name={x.temp}
                    stroke="var(--accent)"
                    strokeWidth={2}
                    dot={false}
                  />
                  <Line
                    yAxisId="p"
                    dataKey="p"
                    name={x.prob}
                    stroke="var(--warn)"
                    strokeWidth={2}
                    dot={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
            <p className="-mt-3 text-right text-xs text-muted">{x.iteration} →</p>
            <Code>{x.where}: backend/synaplogix/routing.py · cost, simulated_annealing</Code>
          </div>
        </Card>

        <Card title={x.s5}>
          <div className="flex flex-col gap-4">
            <p className="text-sm text-fg/90">{x.s5a}</p>
            <Formula>
              <V>{x.v.trucks}</V> ≥ ⌈ Σ <V>{x.v.units}</V> / <V>{x.v.capacity}</V> ⌉
            </Formula>
            <p className="text-sm text-fg/90">{x.s5b}</p>
            <p className="text-sm text-fg/90">{x.s5c}</p>
            <Code>
              {x.where}: backend/synaplogix/routing.py · truck_lower_bound, validate_solution ·
              backend/app/optim/ortools_vrp.py
            </Code>
          </div>
        </Card>
      </div>
    </>
  );
}
