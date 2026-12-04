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
      {/* Apple-style navigation: one frosted bar floating over the content, sticky at the top. */}
      <div className="relative z-40 px-3 pt-3 md:px-6 xl:sticky xl:top-0">
        <header className="glass-strong mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-2 gap-y-2 rounded-[22px] px-3 py-2 sm:gap-x-4 sm:px-4 xl:flex-nowrap xl:rounded-full xl:py-1.5 xl:pr-2">
          <NavLink to="/" aria-label="SynapLogix" className="shrink-0 rounded-full">
            <Logo className="block h-[33px] sm:h-11" />
          </NavLink>
          <nav
            aria-label="SynapLogix"
            className="order-last flex w-full flex-wrap justify-center gap-1 border-t border-line pt-2 xl:order-none xl:mx-auto xl:w-auto xl:flex-nowrap xl:gap-0.5 xl:border-0 xl:pt-0"
          >
            {NAV.map(({ to, key, icon: Icon }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  cx(
                    'flex shrink-0 items-center gap-1.5 rounded-full border px-3 py-1.5 text-[13px] font-medium transition',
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
          <div className="ml-auto flex shrink-0 items-center gap-1.5 xl:ml-0">
            <MataroStatus />
            {USE_MOCKS && (
              <>
                <span title={t('topbar.mockHint')} className="hidden lg:inline-flex">
                  <Badge tone="warn">{t('topbar.mock')}</Badge>
                </span>
                <button
                  onClick={resetDemo}
                  className="flex h-8 items-center gap-1.5 rounded-full px-2.5 text-xs text-muted transition hover:bg-hover hover:text-fg"
                  title={t('topbar.resetHint')}
                  aria-label={t('topbar.reset')}
                >
                  <RotateCcw className="size-3.5" aria-hidden />
                  <span className="hidden 2xl:inline">{t('topbar.reset')}</span>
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
              {theme === 'dark' ? <Sun className="size-4" /> : <Moon className="size-4" />}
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
