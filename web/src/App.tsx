import { useCallback, useEffect, useState } from 'react';
import { api } from './api';
import { Sidebar, type RoutePath } from './components/Sidebar';
import { CohortsPage } from './pages/CohortsPage';
import { DataSourcesPage } from './pages/DataSourcesPage';
import { ForecastPage } from './pages/ForecastPage';
import { JourneysPage } from './pages/JourneysPage';
import { OverviewPage } from './pages/OverviewPage';
import { PaybackPage } from './pages/PaybackPage';
import { PnlPage } from './pages/PnlPage';
import { RetentionPage } from './pages/RetentionPage';
import { SettingsPage } from './pages/SettingsPage';
import type { HealthResponse } from './types';

const VALID_ROUTES: RoutePath[] = [
  '/',
  '/cohorts',
  '/payback',
  '/retention',
  '/journeys',
  '/pnl',
  '/forecast',
  '/data',
  '/settings',
];

function resolveRoute(pathname: string): RoutePath {
  return VALID_ROUTES.includes(pathname as RoutePath) ? (pathname as RoutePath) : '/';
}

export function App() {
  const [route, setRoute] = useState<RoutePath>(() => resolveRoute(window.location.pathname));
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);
  const [theme, setTheme] = useState<'dark' | 'light'>(() => {
    try {
      return localStorage.getItem('ltv_theme') === 'light' ? 'light' : 'dark';
    } catch {
      return 'dark';
    }
  });

  useEffect(() => {
    const html = document.documentElement;
    if (theme === 'light') {
      html.classList.remove('dark');
      html.classList.add('light');
    } else {
      html.classList.remove('light');
      html.classList.add('dark');
    }
    try {
      localStorage.setItem('ltv_theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const loadHealth = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      setHealthError(null);
    } catch (e) {
      setHealthError(e instanceof Error ? e.message : 'Unable to reach backend API');
    }
  }, []);

  useEffect(() => {
    void loadHealth();
  }, [loadHealth, refreshTick]);

  useEffect(() => {
    const onPop = () => setRoute(resolveRoute(window.location.pathname));
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const navigate = (next: RoutePath) => {
    if (next !== route) {
      window.history.pushState({}, '', next);
      setRoute(next);
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const triggerRefresh = () => setRefreshTick((n) => n + 1);

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-obsidian-bg text-obsidian-text">
      <Sidebar
        route={route}
        onNavigate={navigate}
        brandName={health?.brand_name ?? 'Solstice Wellness'}
        liveKeysConfigured={health?.live_keys_configured ?? false}
        dataSource={health?.data_source ?? 'demo'}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))}
      />

      <main className="flex-1 min-w-0 w-full px-4 sm:px-6 py-4 sm:py-6 max-w-[1440px] mx-auto">
        {healthError && (
          <div className="mb-4 card p-3 border-rose-500/40 bg-rose-500/10 text-xs text-rose-700 dark:text-rose-300 flex flex-wrap items-center justify-between gap-2">
            <span>Backend connection warning: {healthError}</span>
            <button type="button" onClick={() => void loadHealth()} className="btn-secondary py-1 px-2.5 text-xs">
              Retry
            </button>
          </div>
        )}
        {route === '/' && <OverviewPage key={refreshTick} onNavigate={navigate} />}
        {route === '/cohorts' && <CohortsPage key={refreshTick} />}
        {route === '/payback' && <PaybackPage key={refreshTick} onDataChanged={triggerRefresh} />}
        {route === '/retention' && <RetentionPage key={refreshTick} />}
        {route === '/journeys' && <JourneysPage key={refreshTick} />}
        {route === '/pnl' && <PnlPage key={refreshTick} onDataChanged={triggerRefresh} />}
        {route === '/forecast' && <ForecastPage key={refreshTick} />}
        {route === '/data' && <DataSourcesPage key={refreshTick} onDataChanged={triggerRefresh} onNavigate={navigate} />}
        {route === '/settings' && <SettingsPage onSettingsSaved={triggerRefresh} />}
      </main>
    </div>
  );
}

export default App;
