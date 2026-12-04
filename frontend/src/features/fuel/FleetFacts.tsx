/**
 * The current fleet in figures (Home and Optimization): capacity, speed, diesel consumption, the cost per km it
 * gives with today's diesel price in Mataró, and the driving-hours limit.
 */
import type { FleetConfig } from '@/types/api';
import { useFuelPrices } from '@/hooks/queries';
import { useI18n } from '@/i18n';
import { costPerKm } from './fuel';

export function FleetFacts({ fleet }: { fleet: FleetConfig }) {
  const { t, f } = useI18n();
  const fuel = useFuelPrices();
  return (
    <dl className="grid grid-cols-2 gap-4 text-sm">
      <div>
        <dt className="text-xs text-muted">{t('fleet.capacity')}</dt>
        <dd className="font-medium tabular-nums">
          {f.int(fleet.capacity_units)} {t('unit.units')}
        </dd>
      </div>
      <div>
        <dt className="text-xs text-muted">{t('fleet.speed')}</dt>
        <dd className="font-medium tabular-nums">{f.int(fleet.speed_kmh)} km/h</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">{t('fleet.consumption')}</dt>
        <dd className="font-medium tabular-nums">{f.dec(fleet.fuel_l_per_100km)} L/100 km</dd>
      </div>
      <div>
        <dt className="text-xs text-muted">{t('fleet.cost')}</dt>
        <dd className="font-medium tabular-nums">
          {fuel.data ? `${f.price(costPerKm(fleet.fuel_l_per_100km, fuel.data.diesel_eur_l))}/km` : '—'}
        </dd>
      </div>
      <div className="col-span-2">
        <dt className="text-xs text-muted">{t('fleet.maxHours')}</dt>
        <dd className="font-medium tabular-nums">
          {fleet.max_driving_hours == null ? t('fleet.noLimit') : f.hours(fleet.max_driving_hours)}
        </dd>
      </div>
    </dl>
  );
}
