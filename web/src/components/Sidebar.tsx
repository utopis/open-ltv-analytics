import { useState } from 'react';
import {
  BarChart3,
  Clock,
  Database,
  DollarSign,
  ExternalLink,
  GitBranch,
  Grid3X3,
  Menu,
  Moon,
  Settings,
  Sun,
  TrendingUp,
  Wallet,
  X,
} from 'lucide-react';

export type RoutePath =
  | '/'
  | '/cohorts'
  | '/payback'
  | '/retention'
  | '/journeys'
  | '/pnl'
  | '/forecast'
  | '/data'
  | '/settings';

interface SidebarProps {
  route: RoutePath;
  onNavigate: (r: RoutePath) => void;
  brandName: string;
  liveKeysConfigured: boolean;
  dataSource: string;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
}

const NAV_ITEMS: Array<{ path: RoutePath; label: string; icon: typeof BarChart3 }> = [
  { path: '/', label: 'Overview', icon: BarChart3 },
  { path: '/cohorts', label: 'Cohort LTV & Heatmap', icon: Grid3X3 },
  { path: '/payback', label: 'CAC Payback', icon: Wallet },
  { path: '/retention', label: 'Repurchase & Subs', icon: Clock },
  { path: '/journeys', label: 'Product Journeys', icon: GitBranch },
  { path: '/pnl', label: 'P&L & SKU COGS', icon: DollarSign },
  { path: '/forecast', label: '90-Day Forecast', icon: TrendingUp },
  { path: '/data', label: 'Data Sources', icon: Database },
  { path: '/settings', label: 'Settings', icon: Settings },
];

export function Sidebar({
  route,
  onNavigate,
  brandName,
  liveKeysConfigured,
  dataSource,
  theme,
  onToggleTheme,
}: SidebarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (path: RoutePath) => {
    onNavigate(path);
    setMobileOpen(false);
  };

  const showDemoBadge = !liveKeysConfigured;

  const badge = showDemoBadge ? (
    <span
      title={
        dataSource === 'csv'
          ? 'No live API keys configured — using uploaded CSV data'
          : 'No live API keys configured — running on deterministic seeded demo store'
      }
      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold tracking-wide bg-amber-500/15 text-amber-700 dark:text-amber-400 border border-amber-500/30 shrink-0"
    >
      <span className="w-1.5 h-1.5 rounded-full bg-amber-500 dark:bg-amber-400" />
      DEMO DATA
    </span>
  ) : (
    <span
      title="Shopify Admin API keys configured"
      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-semibold tracking-wide bg-emerald-500/15 text-emerald-700 dark:text-emerald-400 border border-emerald-500/30 shrink-0"
    >
      <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 dark:bg-emerald-400" />
      LIVE API
    </span>
  );

  const brandMark = (
    <div className="flex items-center gap-2.5 min-w-0">
      <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 shadow-lg shadow-violet-500/25 ring-1 ring-white/15 flex items-center justify-center shrink-0">
        <svg
          viewBox="0 0 24 24"
          className="w-4 h-4 text-white"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.2"
        >
          <path d="M4 19V5m0 14h16M7 15l4-5 4 3 5-7" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </div>
      <div className="min-w-0">
        <div className="text-[10px] font-bold uppercase tracking-[0.16em] text-violet-600 dark:text-violet-400">
          AI COMMERCE
        </div>
        <div className="text-sm font-semibold text-obsidian-text leading-tight truncate">
          Open LTV Analytics
        </div>
      </div>
    </div>
  );

  const openSourceBadge = (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[9px] font-semibold uppercase tracking-wider bg-violet-500/15 text-violet-700 dark:text-violet-300 ring-1 ring-violet-500/25 shrink-0">
      $0/MO OPEN SOURCE
    </span>
  );

  const themeButton = (
    <button
      type="button"
      onClick={onToggleTheme}
      aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to obsidian dark mode'}
      title={theme === 'dark' ? 'Switch to light mode' : 'Switch to obsidian dark mode'}
      className="p-1.5 rounded-md border border-obsidian-border bg-obsidian-elevated text-obsidian-muted hover:text-obsidian-text transition-colors shrink-0"
    >
      {theme === 'dark' ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
    </button>
  );

  const navList = (
    <nav className="p-3 space-y-1" aria-label="Primary navigation">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = route === item.path;
        return (
          <button
            key={item.path}
            type="button"
            onClick={() => handleNav(item.path)}
            aria-current={active ? 'page' : undefined}
            className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-150 ${
              active
                ? 'bg-gradient-to-r from-violet-500/20 to-indigo-500/10 text-violet-700 dark:text-violet-300 ring-1 ring-violet-500/30'
                : 'text-obsidian-muted hover:text-obsidian-text hover:bg-obsidian-elevated/80'
            }`}
          >
            <Icon className="w-4 h-4 shrink-0" />
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </nav>
  );

  const footer = (
    <div className="p-4 border-t border-obsidian-border space-y-2.5">
      <div className="text-[11px] text-obsidian-muted leading-relaxed">
        Free LTV &amp; Cohort Analytics · Self-hosted $0/mo
      </div>
      <a
        href="https://ai-commerce-community.up.railway.app"
        target="_blank"
        rel="noopener noreferrer"
        className="flex items-center justify-between gap-2 px-3 py-2 rounded-lg bg-obsidian-elevated border border-obsidian-border hover:border-violet-500/45 text-xs font-medium text-obsidian-text transition-colors"
      >
        <span className="truncate">Built for the AI Commerce Community</span>
        <ExternalLink className="w-3.5 h-3.5 text-violet-600 dark:text-violet-400 shrink-0" />
      </a>
    </div>
  );

  return (
    <>
      {/* Mobile Sticky Top Bar (< lg) */}
      <header className="lg:hidden sticky top-0 z-30 border-b border-obsidian-border bg-obsidian-surface/95 backdrop-blur px-4 py-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <button
            type="button"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation menu"
            className="p-1.5 rounded-md border border-obsidian-border bg-obsidian-elevated text-obsidian-text"
          >
            <Menu className="w-4 h-4" />
          </button>
          <span className="text-sm font-semibold text-obsidian-text truncate">Open LTV Analytics</span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {badge}
          {themeButton}
        </div>
      </header>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-[1px]"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-72 max-w-[85vw] bg-obsidian-surface border-r border-obsidian-border flex flex-col justify-between h-full overflow-y-auto">
            <div>
              <div className="px-4 pt-4 pb-3 border-b border-obsidian-border">
                <div className="flex items-center justify-between gap-2">
                  {brandMark}
                  <button
                    type="button"
                    onClick={() => setMobileOpen(false)}
                    aria-label="Close navigation menu"
                    className="p-1.5 rounded-md border border-obsidian-border bg-obsidian-elevated text-obsidian-muted hover:text-obsidian-text"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
                <div className="mt-2.5 flex items-center gap-1.5 flex-wrap">
                  {openSourceBadge}
                  {badge}
                </div>
                <div className="mt-2 text-xs text-obsidian-muted truncate" title={brandName}>
                  {brandName}
                </div>
              </div>
              {navList}
            </div>
            {footer}
          </aside>
        </div>
      )}

      {/* Desktop Persistent Sidebar (>= lg) */}
      <aside className="hidden lg:flex w-64 shrink-0 border-r border-obsidian-border bg-obsidian-surface/95 backdrop-blur-xl flex-col justify-between min-h-screen sticky top-0 h-screen overflow-y-auto">
        <div>
          <div className="px-5 pt-5 pb-4 border-b border-obsidian-border">
            <div className="flex items-center justify-between gap-2">
              {brandMark}
              {themeButton}
            </div>
            <div className="mt-3 flex items-center gap-1.5 flex-wrap">
              {openSourceBadge}
              {badge}
            </div>
            <div className="mt-2 text-xs text-obsidian-muted truncate" title={brandName}>
              {brandName}
            </div>
          </div>
          {navList}
        </div>
        {footer}
      </aside>
    </>
  );
}
