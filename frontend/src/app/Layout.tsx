/** Application shell: Apple-style frosted navigation bar with the screens, mode badge, theme and language. */
import { useEffect } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import {
  BarChart3,
  Database,
  GitCompare,
  Home,
  Map as MapIcon,
  Moon,
  RotateCcw,
  Route,
  Sigma,
  Sun,
  Truck,
} from 'lucide-react';
import { Logo } from '@/components/Logo';
import { MataroStatus } from '@/features/fuel/MataroStatus';
import { Badge, cx } from '@/components/ui';
import { useI18n, type MessageKey } from '@/i18n';
import { resetDemoData, USE_MOCKS } from '@/services';
import { useUi } from './store';
import { BackendStatus } from './BackendStatus';

const NAV: { to: string; key: MessageKey; icon: typeof Home }[] = [
  { to: '/', key: 'nav.home', icon: Home },
  { to: '/datos', key: 'nav.data', icon: Database },
  { to: '/flota', key: 'nav.fleet', icon: Truck },
  { to: '/optimizacion', key: 'nav.optimize', icon: Route },
  { to: '/resultados', key: 'nav.results', icon: BarChart3 },
  { to: '/mapa', key: 'nav.map', icon: MapIcon },
  { to: '/comparar', key: 'nav.compare', icon: GitCompare },
  { to: '/metodo', key: 'nav.method', icon: Sigma },
];

export function Layout() {
  const { t, language } = useI18n();
  const { theme, toggleTheme, setLanguage, setScenarioId, setRunId } = useUi();
  const queryClient = useQueryClient();
  const navigate = useNavigate();

  /** Demo mode only: forget every scenario, fleet and run created in the browser and start again. */
  const resetDemo = () => {
    if (!window.confirm(t('topbar.resetConfirm'))) return;
    resetDemoData();
    setScenarioId(null);
    setRunId(null);
    queryClient.clear();
    navigate('/');
  };

  useEffect(() => {
    document.documentElement.classList.toggle('dark', theme === 'dark');
    document.documentElement.lang = language;
  }, [theme, language]);

  return (
    <div className="flex min-h-full flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50"
      >
        {t('app.skip')}
      </a>
      {/*
        Apple-style navigation: one frosted bar floating over the content. Logo, screens and controls fit in one
        row (sticky at the top) from 1536 px; narrower, the screens go to a second row under the logo and the
        controls, and on a phone each group is centred on its own row.
      */}
      <div className="relative z-40 px-3 pt-3 md:px-6 2xl:sticky 2xl:top-0">
        <header className="glass-strong mx-auto flex max-w-[1400px] flex-wrap items-center justify-center gap-x-2 gap-y-2 rounded-[22px] px-3 py-2 sm:justify-start sm:gap-x-4 sm:px-4 2xl:flex-nowrap 2xl:gap-x-3 2xl:rounded-full 2xl:py-1.5 2xl:pr-2">
          <NavLink to="/" aria-label="SynapLogix" className="shrink-0 rounded-full">
            <Logo className="block h-[33px] sm:h-11 2xl:h-10" />
          </NavLink>
          <nav
            aria-label="SynapLogix"
            className="order-last flex w-full flex-wrap justify-center gap-1 border-t border-line pt-2 2xl:order-none 2xl:mx-auto 2xl:w-auto 2xl:flex-nowrap 2xl:gap-0.5 2xl:border-0 2xl:pt-0"
          >
            {NAV.map(({ to, key, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  cx(
                    'flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[13px] font-medium whitespace-nowrap transition 2xl:px-2.5',
                    isActive
                      ? 'border-glass-edge bg-hover text-fg shadow-[inset_0_1px_0_var(--glass-highlight)] [&_svg]:text-accent-ink'
                      : 'border-transparent text-muted hover:text-fg',
                  )
                }
              >
                <Icon className="size-3.5" aria-hidden />
                {t(key)}
              </NavLink>
            ))}
          </nav>
          <div className="flex shrink-0 items-center gap-1.5 sm:ml-auto 2xl:ml-0">
            <MataroStatus />
            {USE_MOCKS && (
              <>
                <span title={t('topbar.mockHint')} className="hidden lg:inline-flex">
                  <Badge tone="warn">{t('topbar.mock')}</Badge>
                </span>
                {/* Round icon button, like the theme switch next to it; the tooltip says what it does. */}
                <button
                  onClick={resetDemo}
                  className="glass-subtle flex size-8 items-center justify-center rounded-full text-muted transition hover:text-fg"
                  title={t('topbar.resetHint')}
                  aria-label={t('topbar.reset')}
                >
                  <RotateCcw className="size-4" aria-hidden />
                </button>
              </>
            )}
            <div
              role="group"
              aria-label={t('topbar.language')}
              className="glass-subtle flex rounded-full p-0.5 text-[11px]"
            >
              {(['es', 'en'] as const).map((lang) => (
                <button
                  key={lang}
                  onClick={() => setLanguage(lang)}
                  aria-pressed={language === lang}
                  className={cx(
                    'rounded-full px-2.5 py-1 font-semibold uppercase transition',
                    language === lang ? 'bg-primary text-on-primary' : 'text-muted hover:text-fg',
                  )}
                >
                  {lang}
                </button>
              ))}
            </div>
            <button
              onClick={toggleTheme}
              className="glass-subtle flex size-8 items-center justify-center rounded-full text-muted transition hover:text-fg"
              aria-label={theme === 'dark' ? t('topbar.toLight') : t('topbar.toDark')}
              title={theme === 'dark' ? t('topbar.toLight') : t('topbar.toDark')}
            >
              {theme === 'dark' ? (
                <Sun className="size-4" aria-hidden />
              ) : (
                <Moon className="size-4" aria-hidden />
              )}
            </button>
          </div>
        </header>
      </div>

      <main id="main" className="mx-auto w-full max-w-[1400px] flex-1 px-4 pt-2 pb-16 md:px-8">
        <BackendStatus />
        <Outlet />
      </main>

      <footer className="mx-auto w-full max-w-[1400px] px-4 pb-8 text-xs text-muted md:px-8">
        <div className="flex flex-wrap justify-between gap-x-6 gap-y-1 border-t border-line pt-4">
          <span>SynapLogix · Intelligent routes. Smarter Logistics.</span>
          <span>Creators: Adam Serroukh Kharchich, Marvin Esteban Gonzales & Maxime Pol Marcet</span>
        </div>
      </footer>
    </div>
  );
}
