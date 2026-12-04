/**
 * Header pill: the current time in Mataró (CET/CEST, live) and the diesel price there, which sets the cost of
 * the next optimization. It links to the fuel card on Home, with every fuel.
 */
import { Clock, Fuel } from 'lucide-react';
import { Link } from 'react-router';
import { useFuelPrices } from '@/hooks/queries';
import { useI18n } from '@/i18n';
import { useMataroClock } from '@/lib/clock';
import { cx } from '@/components/ui';

const DOT = { live: 'bg-ok', stale: 'bg-warn', reference: 'bg-muted' } as const;

export function MataroStatus() {
  const { t, f } = useI18n();
  const now = useMataroClock();
  const fuel = useFuelPrices();
  const zone = now.zone === 'CEST' || now.zone === 'CET' ? t(`clock.zone.${now.zone}`) : now.zone;
  const status = fuel.data?.status;
  const title = [
    `${t('clock.mataro')}: ${now.iso.slice(11, 19)} · ${zone}`,
    fuel.data && `${t('fuel.diesel')}: ${f.perLitre(fuel.data.diesel_eur_l)} · ${t(`fuel.status.${fuel.data.status}`)}`,
  ]
    .filter(Boolean)
    .join('\n');

  return (
    <Link
      to="/#combustible"
      title={title}
      aria-label={title}
      className="glass-subtle flex h-8 items-center gap-2 rounded-full px-3 text-[12px] font-medium tabular-nums text-fg transition hover:bg-hover"
    >
      <span className="flex items-center gap-1.5">
        <Clock className="size-3.5 text-accent-ink" aria-hidden />
        <time dateTime={now.iso}>{now.iso.slice(11, 16)}</time>
        <span className="text-[10px] font-semibold text-muted">{now.zone}</span>
      </span>
      {fuel.data && (
        <span className="hidden items-center gap-1.5 border-l border-line pl-2 sm:flex">
          <Fuel className="size-3.5 text-accent-ink" aria-hidden />
          <span>{f.perLitre(fuel.data.diesel_eur_l)}</span>
          {status && <span className={cx('size-1.5 rounded-full', DOT[status])} aria-hidden />}
        </span>
      )}
    </Link>
  );
}
