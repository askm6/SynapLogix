/**
 * Fuel prices of Mataró (Home): every fuel sold at the town's stations, average, lowest and highest, with the
 * time the Ministry published them. Diesel (Gasóleo A), the trucks' fuel, goes first and sets the cost of the
 * next optimization.
 */
import { useEffect, useRef } from 'react';
import { useLocation } from 'react-router';
import { Fuel } from 'lucide-react';
import { Badge, Card, Notice, Spinner, TableWrap, cx } from '@/components/ui';
import { useFuelPrices } from '@/hooks/queries';
import { useI18n } from '@/i18n';
import { fuelName, STATUS_TONE } from './fuel';

export function FuelPricesCard() {
  const { t, f, language } = useI18n();
  const fuel = useFuelPrices();
  const ref = useRef<HTMLDivElement>(null);
  const { hash } = useLocation();

  // The header's fuel pill links here (/#combustible).
  useEffect(() => {
    if (hash === '#combustible' && fuel.data) ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }, [hash, fuel.data]);

  const data = fuel.data;
  return (
    <div id="combustible" ref={ref} className="scroll-mt-28">
      <Card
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
            <TableWrap>
              <thead>
                <tr>
                  <th>{t('fuel.col.fuel')}</th>
                  <th className="text-right">{t('fuel.col.average')}</th>
                  <th className="text-right">{t('fuel.col.min')}</th>
                  <th className="text-right">{t('fuel.col.max')}</th>
                </tr>
              </thead>
              <tbody>
                {data.fuels.map((item) => (
                  <tr key={item.code} className={cx(item.code === 'gasoleo_a' && 'font-medium')}>
                    <td>{fuelName(item.code, item.name, language)}</td>
                    <td className="text-right tabular-nums">{f.perLitre(item.average)}</td>
                    <td className="text-right tabular-nums text-muted">{f.perLitre(item.min)}</td>
                    <td className="text-right tabular-nums text-muted">{f.perLitre(item.max)}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
            <p className="text-[11px] text-muted">
              {[
                data.published_at && t('fuel.published', { time: f.dateTime(data.published_at) }),
                data.stations > 0 && t('fuel.stations', { n: f.int(data.stations) }),
                t('fuel.source', { source: data.source }),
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
