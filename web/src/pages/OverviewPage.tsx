import { useCallback, useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { DollarSign, Repeat, TrendingUp, Users, Wallet } from 'lucide-react';
import { api } from '../api';
import { KpiCard } from '../components/KpiCard';
import type { RoutePath } from '../components/Sidebar';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { OverviewResponse } from '../types';
import {
  fmtCompactCurrency,
  fmtCurrency,
  fmtCurrencyExact,
  fmtDays,
  fmtNumber,
  fmtPercent,
  fmtRatio,
} from '../utils/format';

interface OverviewPageProps {
  onNavigate: (r: RoutePath) => void;
}

export function OverviewPage({ onNavigate }: OverviewPageProps) {
  const [data, setData] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.overview();
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load store overview.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState label="Computing store LTV & P&L overview..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data || data.store.order_count === 0) {
    return (
      <EmptyState
        title="No order data available yet"
        description="Upload a Shopify Orders CSV, connect Shopify Admin API, or seed the demo store to inspect LTV, payback, and P&L."
        action={
          <button type="button" onClick={() => onNavigate('/data')} className="btn-primary">
            Open Data Sources
          </button>
        }
      />
    );
  }

  const { kpis, store, monthly_pnl, channel_payback, subscription_split } = data;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Executive LTV &amp; Profit Overview
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
            {fmtNumber(store.customer_count)} customers · {fmtNumber(store.order_count)} orders ·{' '}
            {store.min_date ?? '—'} to {store.max_date ?? '—'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => onNavigate('/cohorts')} className="btn-secondary text-xs">
            Cohort Heatmap
          </button>
          <button type="button" onClick={() => onNavigate('/forecast')} className="btn-primary text-xs">
            90-Day Forecast
          </button>
        </div>
      </div>

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          label="Net Revenue"
          value={fmtCompactCurrency(kpis.net_revenue)}
          sublabel={`Gross ${fmtCompactCurrency(kpis.gross_revenue)} · AOV ${fmtCurrencyExact(kpis.aov)}`}
          icon={<DollarSign className="w-4 h-4" />}
        />
        <KpiCard
          label="Contribution Margin"
          value={fmtCompactCurrency(kpis.contribution_margin)}
          sublabel={`${fmtPercent(kpis.contribution_margin_pct)} of net rev · MER ${fmtRatio(kpis.mer)}`}
          accent={kpis.contribution_margin >= 0 ? 'emerald' : 'rose'}
          icon={<TrendingUp className="w-4 h-4" />}
        />
        <KpiCard
          label="90-Day Gross-Margin LTV"
          value={fmtCurrencyExact(kpis.blended_margin_ltv_90d)}
          sublabel={`90d Rev LTV ${fmtCurrencyExact(kpis.blended_rev_ltv_90d)} · 365d ${fmtCurrencyExact(kpis.blended_rev_ltv_365d)}`}
          accent="emerald"
          icon={<Users className="w-4 h-4" />}
        />
        <KpiCard
          label="Blended CAC & Payback"
          value={fmtCurrencyExact(kpis.blended_cac)}
          sublabel={`Breakeven: ${kpis.blended_breakeven_day !== null ? `Day ${Math.round(kpis.blended_breakeven_day)}` : 'Not yet reached'} · Repeat ${fmtPercent(kpis.repeat_rate_pct)}`}
          icon={<Wallet className="w-4 h-4" />}
        />
      </div>

      {/* Monthly Revenue vs Contribution Margin Chart */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-obsidian-text">Monthly Net Revenue, Ad Spend &amp; Contribution Margin</h2>
            <p className="text-xs text-obsidian-muted">Full-store profitability trajectory computed live in DuckDB</p>
          </div>
          <button type="button" onClick={() => onNavigate('/pnl')} className="text-xs text-emerald-600 dark:text-emerald-400 hover:underline">
            View Full P&amp;L →
          </button>
        </div>

        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={monthly_pnl} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id="revGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.28} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0.02} />
                </linearGradient>
                <linearGradient id="cmGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#38bdf8" stopOpacity={0.25} />
                  <stop offset="95%" stopColor="#38bdf8" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="period" tick={{ fill: 'var(--chart-axis)', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis
                tickFormatter={(v) => fmtCompactCurrency(Number(v))}
                tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={62}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--tooltip-bg)',
                  border: '1px solid var(--tooltip-border)',
                  borderRadius: '0.5rem',
                  fontSize: '12px',
                }}
                formatter={(value: number, name: string) => [fmtCurrency(value, 0), name]}
              />
              <Area type="monotone" dataKey="net_revenue" name="Net Revenue" stroke="#10b981" strokeWidth={2} fill="url(#revGrad)" />
              <Area type="monotone" dataKey="contribution_margin" name="Contribution Margin" stroke="#38bdf8" strokeWidth={2} fill="url(#cmGrad)" />
              <Area type="monotone" dataKey="ad_spend" name="Ad Spend" stroke="#f59e0b" strokeWidth={1.75} fill="none" strokeDasharray="4 3" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Bottom 2-col snapshot: Channel Payback + Subscription vs One-Time */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        <div className="card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-obsidian-text">CAC Payback by Acquisition Channel</h2>
              <p className="text-xs text-obsidian-muted">Gross-margin LTV vs blended channel CAC</p>
            </div>
            <button type="button" onClick={() => onNavigate('/payback')} className="text-xs text-emerald-600 dark:text-emerald-400 hover:underline">
              Payback Curves →
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                  <th className="py-2 pr-3 font-medium">Channel</th>
                  <th className="py-2 px-2 font-medium text-right">Cust.</th>
                  <th className="py-2 px-2 font-medium text-right">CAC</th>
                  <th className="py-2 px-2 font-medium text-right">90d Margin LTV</th>
                  <th className="py-2 pl-2 font-medium text-right">Breakeven</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-border">
                {channel_payback.map((row) => (
                  <tr key={row.channel} className="hover:bg-obsidian-elevated/50">
                    <td className="py-2.5 pr-3 font-medium text-obsidian-text">{row.channel}</td>
                    <td className="py-2.5 px-2 text-right font-mono text-obsidian-muted">{fmtNumber(row.customers)}</td>
                    <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(row.cac)}</td>
                    <td className="py-2.5 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                      {fmtCurrencyExact(row.margin_ltv_90d)}
                    </td>
                    <td className="py-2.5 pl-2 text-right font-mono">
                      {row.breakeven_day === 0
                        ? 'Day 0'
                        : row.breakeven_day !== null
                          ? fmtDays(row.breakeven_day)
                          : '>365d'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card p-5 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-obsidian-text">Subscription vs. One-Time Acquisition</h2>
              <p className="text-xs text-obsidian-muted">
                Median 1st→2nd order gap: {fmtDays(kpis.median_days_1_to_2)} · Repeat rate: {fmtPercent(kpis.repeat_rate_pct)}
              </p>
            </div>
            <button type="button" onClick={() => onNavigate('/retention')} className="text-xs text-emerald-600 dark:text-emerald-400 hover:underline">
              Retention Deep Dive →
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
            {subscription_split.map((seg) => (
              <div key={seg.segment} className="rounded-lg border border-obsidian-border bg-obsidian-elevated/60 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-obsidian-text flex items-center gap-1.5">
                    <Repeat className="w-3.5 h-3.5 text-emerald-500" />
                    {seg.label}
                  </span>
                  <span className="text-[11px] font-mono text-obsidian-muted">{fmtPercent(seg.customer_share_pct)}</span>
                </div>
                <div className="grid grid-cols-2 gap-2 text-xs">
                  <div>
                    <div className="text-obsidian-muted text-[11px]">90d Rev LTV</div>
                    <div className="font-mono font-semibold text-obsidian-text">{fmtCurrencyExact(seg.revenue_ltv['90'])}</div>
                  </div>
                  <div>
                    <div className="text-obsidian-muted text-[11px]">365d Rev LTV</div>
                    <div className="font-mono font-semibold text-emerald-600 dark:text-emerald-400">
                      {fmtCurrencyExact(seg.revenue_ltv['365'])}
                    </div>
                  </div>
                  <div>
                    <div className="text-obsidian-muted text-[11px]">Repeat Rate</div>
                    <div className="font-mono text-obsidian-text">{fmtPercent(seg.repeat_rate_pct)}</div>
                  </div>
                  <div>
                    <div className="text-obsidian-muted text-[11px]">Avg Orders</div>
                    <div className="font-mono text-obsidian-text">{fmtNumber(seg.avg_orders_per_customer, 2)}</div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
