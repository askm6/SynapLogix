/**
 * Global indicators of a run (RF-12, section 7.1), with its fuel and money: the cost is the diesel the trucks
 * burn (litres at the price in Mataró when the run was made), the sales those of the orders served, and the
 * profit the sales minus the diesel. Runs made before fuel costs show "—" there.
 */
import {
  Clock,
  Cpu,
  Euro,
  Fuel,
  Gauge,
  HandCoins,
  PackageCheck,
  Route,
  Timer,
  TrendingDown,
  TrendingUp,
  Truck,
} from 'lucide-react';
import { Kpi } from '@/components/ui';
import { costPerKm } from '@/features/fuel/fuel';
import { useI18n } from '@/i18n';
import type { RunDetail } from '@/types/api';

export function KpiGrid({ detail }: { detail: RunDetail }) {
  const { t, f } = useI18n();
  const { run, kpis } = detail;
  const icon = 'size-3.5 text-accent-ink';
  const fuel = kpis?.fuel_litres != null && kpis.fuel_price_eur_l != null && kpis.fuel_l_per_100km != null ? kpis : null;
  const noFuel = kpis ? t('kpi.noFuelData') : undefined;
  const profit = kpis?.profit ?? null;
  const margin = profit != null && kpis?.revenue ? profit / kpis.revenue : null;
  return (
    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
      <Kpi
        icon={<Truck className={icon} aria-hidden />}
        label={t('kpi.trucks')}
        value={f.int(run.n_trucks)}
        hint={kpis ? t('kpi.lowerBoundHint', { n: kpis.lower_bound }) : undefined}
      />
      <Kpi icon={<Route className={icon} aria-hidden />} label={t('kpi.km')} value={f.km(run.total_km)} />
      <Kpi
        icon={<Fuel className={icon} aria-hidden />}
        label={t('kpi.fuel')}
        value={fuel ? f.litres(fuel.fuel_litres!) : '—'}
        hint={
          fuel
            ? `${t('kpi.fuelHint', { consumption: f.dec(fuel.fuel_l_per_100km!), price: f.perLitre(fuel.fuel_price_eur_l!).replace(' €/L', '') })} · ${t(`fuel.status.${fuel.fuel_price_status ?? 'reference'}`)}`
            : noFuel
        }
      />
      <Kpi icon={<Euro className={icon} aria-hidden />} label={t('kpi.cost')} value={f.eur(run.total_cost)} />
      <Kpi
        icon={<HandCoins className={icon} aria-hidden />}
        label={t('kpi.revenue')}
        value={kpis?.revenue != null ? f.eur(kpis.revenue) : '—'}
        hint={
          kpis?.lost_revenue != null ? t('kpi.lostRevenue', { amount: f.eur(kpis.lost_revenue) }) : noFuel
        }
      />
      <Kpi
        icon={
          profit != null && profit < 0 ? (
            <TrendingDown className="size-3.5 text-danger" aria-hidden />
          ) : (
            <TrendingUp className={icon} aria-hidden />
          )
        }
        label={profit != null && profit < 0 ? t('kpi.loss') : t('kpi.profit')}
        value={profit != null ? f.eur(profit) : '—'}
        hint={margin != null ? t('kpi.profitMargin', { pct: f.pct(margin) }) : noFuel}
      />
      <Kpi
        icon={<Euro className={icon} aria-hidden />}
        label={t('kpi.costPerKm')}
        value={fuel ? `${f.price(costPerKm(fuel.fuel_l_per_100km!, fuel.fuel_price_eur_l!))}/km` : '—'}
        hint={fuel ? t('kpi.costPerKmHint') : noFuel}
      />
      <Kpi
        icon={<Clock className={icon} aria-hidden />}
        label={t('kpi.hours')}
        value={kpis ? f.hours(kpis.total_hours) : '—'}
      />
      <Kpi
        icon={<Gauge className={icon} aria-hidden />}
        label={t('kpi.load')}
        value={kpis ? f.pct(kpis.avg_load_factor) : '—'}
      />
      <Kpi
        icon={<Timer className={icon} aria-hidden />}
        label={t('kpi.margin')}
        value={kpis ? f.hours(kpis.avg_expiry_margin_h) : '—'}
      />
      <Kpi
        icon={<PackageCheck className={icon} aria-hidden />}
        label={t('kpi.served')}
        value={kpis ? f.int(kpis.orders_served) : '—'}
        hint={kpis ? `${t('kpi.infeasible')}: ${f.int(kpis.orders_infeasible)}` : undefined}
      />
      <Kpi
        icon={<Cpu className={icon} aria-hidden />}
        label={t('kpi.time')}
        value={f.seconds(run.computation_time_s)}
        hint={t(`algo.${run.algorithm}`)}
      />
    </div>
  );
}
