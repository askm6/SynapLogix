/**
 * Fuel prices of Mataró (Home): every fuel sold at the town's stations, average, lowest and highest, with the
 * time the Ministry published them. Diesel (Gasóleo A), the trucks' fuel, goes first and sets the cost of the
 * next optimization.
 */
import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { Fuel } from 'lucide-react';
import { Badge, Card, Notice, Spinner, cx } from '@/components/ui';
import { useFuelPrices } from '@/hooks/queries';
import { USE_MOCKS } from '@/services';
import { useI18n } from '@/i18n';
import { fuelName, STATUS_TONE } from './fuel';

export function FuelPricesCard({ className }: { className?: string }) {
  const { t, f, language } = useI18n();
  const fuel = useFuelPrices();
  const ref = useRef<HTMLDivElement>(null);
  const { hash } = useLocation();

  // The header's fuel pill links here (/#combustible).
  useEffect(() => {
    if (hash === '#combustible' && fuel.data)
      ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, fuel.data]);

  const data = fuel.data;
  return (
    <div id="combustible" ref={ref} className={cx('scroll-mt-28', className)}>
      <Card
        className="h-full"
        title={
          <span className="flex items-center gap-2">
            <Fuel className="size-4 text-accent-ink" aria-hidden />
            {t('fuel.title')}
          </span>
        }
        actions={data && <Badge tone={STATUS_TONE[data.status]}>{t(`fuel.status.${data.status}`)}</Badge>}
      >
        {fuel.isLoading || !data ? (
          <Spinner label={t('common.loading')} />
        ) : (
          <div className="flex flex-col gap-3">
            <p className="text-xs text-muted">{t('fuel.subtitle')}</p>
            <div className="glass-subtle flex flex-wrap items-baseline justify-between gap-2 rounded-2xl px-4 py-3">
              <div>
                <div className="text-xs text-muted">{t('fuel.diesel')}</div>
                <div className="text-2xl font-semibold tabular-nums">{f.perLitre(data.diesel_eur_l)}</div>
              </div>
              <p className="max-w-xs text-xs text-muted">{t('fuel.dieselHint')}</p>
            </div>
            {data.status !== 'live' && (
              <Notice tone={data.status === 'stale' ? 'warn' : 'info'}>
                {t(data.status === 'stale' ? 'fuel.status.staleHint' : 'fuel.status.referenceHint')}
              </Notice>
            )}
            {/* A list, not a table: ten fuels with long names must fit Home's side column. */}
            <ul className="glass-subtle divide-y divide-line rounded-2xl" aria-label={t('fuel.title')}>
              {data.fuels.map((item) => (
                <li key={item.code} className="flex items-baseline justify-between gap-3 px-4 py-2.5">
                  <div className="min-w-0">
                    <div className={cx('truncate text-sm', item.code === 'gasoleo_a' && 'font-semibold')}>
                      {fuelName(item.code, item.name, language)}
                    </div>
                    {item.stations > 0 && (
                      <div className="text-[11px] text-muted tabular-nums">
                        {t('fuel.range', {
                          min: f.perLitre(item.min).replace(' €/L', ''),
                          max: f.perLitre(item.max),
                          stations: t('fuel.stations', { n: f.int(item.stations) }),
                        })}
                      </div>
                    )}
                  </div>
                  <div className="shrink-0 text-sm font-medium tabular-nums">{f.perLitre(item.average)}</div>
                </li>
              ))}
            </ul>
            <p className="text-[11px] text-muted">
              {[
                data.published_at && t('fuel.published', { time: f.dateTime(data.published_at) }),
                data.stations > 0 && t('fuel.stations', { n: f.int(data.stations) }),
                // Demo mode reads no ministry: name the source in the interface's language.
                t('fuel.source', { source: USE_MOCKS ? t('fuel.demoSource') : data.source }),
              ]
                .filter(Boolean)
                .join(' · ')}
            </p>
          </div>
        )}
      </Card>
    </div>
  );
}
