/**
 * SynapLogix UI kit: Apple-style layout and type on frosted glass. Every surface is a glass pane;
 * colour comes only from the four corporate colours (see styles/index.css).
 */
import {
  forwardRef,
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from 'react';
import { Link } from 'react-router';
import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from 'lucide-react';

export const cx = (...classes: (string | false | null | undefined)[]) => classes.filter(Boolean).join(' ');

export function Card({
  title,
  actions,
  children,
  className,
  padded = true,
  solid = false,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  padded?: boolean;
  /**
   * Opaque panel without the backdrop blur. Use it around content that repaints constantly (the
   * animated map), where re-blurring the background on every frame would cost frame rate.
   */
  solid?: boolean;
}) {
  return (
    <section
      className={cx('rounded-[28px]', solid ? 'border border-line bg-glass-strong' : 'glass', className)}
    >
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-3 px-6 pt-5 pb-3">
          {title && <h2 className="text-[17px] font-semibold tracking-tight text-fg">{title}</h2>}
          {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className={cx(padded && 'px-6 pb-6', !title && !actions && padded && 'pt-6')}>{children}</div>
    </section>
  );
}

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger';
type ButtonSize = 'sm' | 'md';

const BUTTON_VARIANTS: Record<ButtonVariant, string> = {
  primary:
    'bg-primary text-on-primary shadow-[inset_0_1px_0_rgb(255_255_255/0.25),0_8px_24px_-8px_var(--accent)] hover:brightness-110 active:brightness-95',
  secondary: 'glass-subtle text-fg hover:bg-hover',
  ghost: 'text-accent-ink hover:bg-hover',
  danger: 'glass-subtle text-danger hover:bg-danger/10',
};

/**
 * Classes of a pill button; shared by Button and ButtonLink so both look the same. The size sets the icon
 * size too (16 px in regular buttons, 14 px in small ones), whatever size class the icon itself carries, so
 * every button lines its icon up with its text the same way. A label too long for a phone wraps inside the
 * pill (the height is a minimum) instead of spilling out of it.
 */
function buttonClass(variant: ButtonVariant, size: ButtonSize, className?: string) {
  return cx(
    'inline-flex max-w-full items-center justify-center rounded-full text-center leading-tight font-medium tracking-tight transition',
    'active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100',
    size === 'sm'
      ? 'min-h-8 gap-1.5 px-3.5 py-1 text-[13px] [&_svg]:size-3.5'
      : 'min-h-11 gap-2 px-5 py-2 text-[15px] [&_svg]:size-4',
    BUTTON_VARIANTS[variant],
    className,
  );
}

export const Button = forwardRef<
  HTMLButtonElement,
  ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: ButtonVariant;
    icon?: ReactNode;
    loading?: boolean;
    size?: ButtonSize;
  }
>(function Button(
  { variant = 'secondary', icon, loading, size = 'md', className, children, disabled, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      disabled={disabled || loading}
      className={buttonClass(variant, size, className)}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

/** A navigation link that looks like a Button (a button inside a link is invalid HTML). */
export function ButtonLink({
  to,
  variant = 'secondary',
  size = 'md',
  icon,
  className,
  children,
}: {
  to: string;
  variant?: ButtonVariant;
  size?: ButtonSize;
  icon?: ReactNode;
  className?: string;
  children: ReactNode;
}) {
  return (
    <Link to={to} className={buttonClass(variant, size, className)}>
      {icon}
      {children}
    </Link>
  );
}

export function Field({
  label,
  hint,
  error,
  htmlFor,
  children,
}: {
  label: ReactNode;
  hint?: ReactNode;
  error?: ReactNode;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-[13px] font-medium text-muted">
        {label}
      </label>
      {children}
      {error ? (
        <p className="text-xs text-danger" role="alert">
          {error}
        </p>
      ) : (
        hint && <p className="text-xs text-muted">{hint}</p>
      )}
    </div>
  );
}

const inputClass =
  'glass-subtle h-11 w-full rounded-xl px-3.5 text-[15px] text-fg placeholder:text-muted/70 transition ' +
  'focus:border-accent focus:outline-none focus:ring-4 focus:ring-accent/20 aria-[invalid=true]:border-danger';

export const Input = forwardRef<
  HTMLInputElement,
  InputHTMLAttributes<HTMLInputElement> & { suffix?: string }
>(function Input({ className, suffix, ...rest }, ref) {
  if (!suffix) return <input ref={ref} className={cx(inputClass, className)} {...rest} />;
  return (
    <div className="relative">
      <input ref={ref} className={cx(inputClass, 'pr-14', className)} {...rest} />
      <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-xs text-muted">
        {suffix}
      </span>
    </div>
  );
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...rest },
  ref,
) {
  return (
    <select
      ref={ref}
      className={cx(inputClass, 'pr-8 [&>option]:bg-glass-strong [&>option]:text-fg', className)}
      {...rest}
    >
      {children}
    </select>
  );
});

export function Badge({
  tone = 'neutral',
  children,
}: {
  tone?: 'neutral' | 'accent' | 'ok' | 'warn' | 'danger';
  children: ReactNode;
}) {
  const tones = {
    neutral: 'bg-hover text-muted border-line',
    accent: 'bg-accent/10 text-accent-ink border-accent/30',
    ok: 'bg-ok/10 text-ok border-ok/30',
    warn: 'bg-warn/10 text-warn border-warn/30',
    danger: 'bg-danger/10 text-danger border-danger/30',
  };
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium backdrop-blur-md',
        tones[tone],
      )}
    >
      {children}
    </span>
  );
}

export function Notice({
  tone = 'info',
  children,
}: {
  tone?: 'info' | 'ok' | 'warn' | 'danger';
  children: ReactNode;
}) {
  const map = {
    info: { icon: Info, cls: 'border-accent/30 text-accent-ink' },
    ok: { icon: CheckCircle2, cls: 'border-ok/30 text-ok' },
    warn: { icon: AlertTriangle, cls: 'border-warn/30 text-warn' },
    danger: { icon: XCircle, cls: 'border-danger/30 text-danger' },
  }[tone];
  const Icon = map.icon;
  return (
    <div
      role={tone === 'danger' ? 'alert' : 'status'}
      className={cx('glass flex items-start gap-2.5 rounded-2xl px-4 py-3 text-sm', map.cls)}
    >
      <Icon className="mt-0.5 size-4 shrink-0" aria-hidden />
      <div className="text-fg/90">{children}</div>
    </div>
  );
}

export function Progress({ value, label }: { value: number; label?: string }) {
  const pct = Math.round(Math.min(1, Math.max(0, value)) * 100);
  return (
    <div
      role="progressbar"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={label}
      className="h-2 w-full overflow-hidden rounded-full bg-track"
    >
      <div
        className="h-full rounded-full bg-gradient-to-r from-sl-blue-deep to-sl-blue shadow-[0_0_16px_var(--accent)] transition-[width] duration-300"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

export function Kpi({
  label,
  value,
  hint,
  icon,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="glass flex min-w-0 flex-col gap-1.5 rounded-3xl px-5 py-4">
      {/* Long labels wrap instead of being cut ("Margen medio de caducidad" in a phone's half column); the
          icon stays centred on the first line (14 px icon on an 18 px line). */}
      <div className="flex items-start gap-2 text-[13px] leading-[18px] font-medium text-muted [&_svg]:mt-0.5 [&_svg]:size-3.5 [&_svg]:shrink-0">
        {icon}
        <span className="min-w-0 break-words">{label}</span>
      </div>
      <div className="text-[22px] leading-tight font-semibold tracking-tight tabular-nums whitespace-nowrap text-fg sm:text-[28px]">
        {value}
      </div>
      {hint && <div className="text-xs text-muted">{hint}</div>}
    </div>
  );
}

export function Tabs<T extends string>({
  value,
  onChange,
  items,
  label,
}: {
  value: T;
  onChange: (v: T) => void;
  items: { value: T; label: string }[];
  label: string;
}) {
  return (
    // One row, as a segmented control: on a phone too narrow for every tab it scrolls sideways instead of
    // wrapping into a second row inside the pill.
    <div
      role="tablist"
      aria-label={label}
      className="glass-subtle inline-flex max-w-full gap-1 overflow-x-auto rounded-full p-1 [scrollbar-width:none]"
    >
      {items.map((item) => (
        <button
          key={item.value}
          role="tab"
          aria-selected={value === item.value}
          onClick={(e) => {
            onChange(item.value);
            e.currentTarget.scrollIntoView({ block: 'nearest', inline: 'nearest' });
          }}
          className={cx(
            'shrink-0 rounded-full px-4 py-1.5 text-[13px] font-medium whitespace-nowrap transition',
            value === item.value
              ? 'glass-strong text-fg'
              : 'border border-transparent text-muted hover:text-fg',
          )}
        >
          {item.label}
        </button>
      ))}
    </div>
  );
}

export function PageHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4 pt-4 md:pt-8">
      <div className="max-w-3xl">
        <h1 className="text-4xl font-semibold tracking-[-0.03em] text-fg md:text-5xl">{title}</h1>
        {subtitle && <p className="mt-2 text-lg leading-snug text-muted md:text-xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex max-w-full flex-wrap items-end gap-2">{actions}</div>}
    </div>
  );
}

export function Spinner({ label }: { label: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-muted" role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </div>
  );
}

export function Empty({ children, action }: { children: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 py-6 text-sm text-muted">
      <p>{children}</p>
      {action}
    </div>
  );
}

/** Scrollable table wrapper with sticky header styling. */
export function TableWrap({ children, maxHeight }: { children: ReactNode; maxHeight?: number }) {
  return (
    <div className="glass-subtle overflow-auto rounded-2xl" style={maxHeight ? { maxHeight } : undefined}>
      <table className="w-full min-w-max border-collapse text-sm [&_td]:px-4 [&_td]:py-2.5 [&_th]:sticky [&_th]:top-0 [&_th]:z-10 [&_th]:bg-glass-strong [&_th]:px-4 [&_th]:py-2.5 [&_th]:text-left [&_th]:text-xs [&_th]:font-medium [&_th]:text-muted [&_th]:backdrop-blur-xl [&_tbody_tr]:border-t [&_tbody_tr]:border-line">
        {children}
      </table>
    </div>
  );
}
