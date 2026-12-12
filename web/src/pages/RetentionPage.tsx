import { useCallback, useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { RepurchaseResponse, SubscriptionsResponse } from '../types';
import { fmtCurrencyExact, fmtDays, fmtNumber, fmtPercent } from '../utils/format';

export function RetentionPage() {
  const [repurchase, setRepurchase] = useState<RepurchaseResponse | null>(null);
  const [subs, setSubs] = useState<SubscriptionsResponse | null>(null);
  const [ltvMode, setLtvMode] = useState<'rev' | 'margin'>('rev');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [rep, subData] = await Promise.all([api.repurchase(), api.subscriptions()]);
      setRepurchase(rep);
      setSubs(subData);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load repurchase and subscription data.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState label="Analyzing repurchase cadence and subscription cohorts..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!repurchase || repurchase.summary.total_customers === 0) {
    return (
      <EmptyState
        title="No repeat order history yet"
        description="Once customers place orders across multiple dates, repurchase rates, time-between-orders, and subscription cohorts will appear here."
      />
    );
  }

  const s = repurchase.summary;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Repurchase Cadence &amp; Subscription Cohorts
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
            Time-between-orders distribution (1st→2nd, 2nd→3rd) and Subscription vs. One-Time LTV comparison.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <CsvExportButton href="/api/repurchase?format=csv" label="Export TBO CSV" />
          <CsvExportButton href="/api/subscriptions?format=csv" label="Export Sub Cohorts CSV" />
        </div>
      </div>

      {/* Repurchase KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          label="Overall Repeat Rate (1st → 2nd)"
          value={fmtPercent(s.repeat_rate_pct)}
          sublabel={`${fmtNumber(s.repeat_customers)} of ${fmtNumber(s.total_customers)} customers`}
          accent="emerald"
        />
        <KpiCard
          label="2nd → 3rd Conversion"
          value={fmtPercent(s.second_to_third_rate_pct)}
          sublabel={`3rd → 4th: ${fmtPercent(s.third_to_fourth_rate_pct)} · Avg ${fmtNumber(s.avg_orders_per_customer, 2)} orders/cust`}
        />
        <KpiCard
          label="Median Days (1st → 2nd)"
          value={fmtDays(s.median_days_1_to_2)}
          sublabel={`Mean ${fmtDays(s.mean_days_1_to_2)} · P75 ${fmtDays(s.p75_days_1_to_2)}`}
        />
        <KpiCard
          label="Median Days (2nd → 3rd)"
          value={fmtDays(s.median_days_2_to_3)}
          sublabel={`Mean ${fmtDays(s.mean_days_2_to_3)} · P75 ${fmtDays(s.p75_days_2_to_3)}`}
        />
      </div>

      {/* Time Between Orders Histogram */}
      <div className="card p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-obsidian-text">Time-Between-Orders Distribution Histogram</h2>
          <p className="text-xs text-obsidian-muted">
            Use the peak repurchase window to time automated email/SMS replenishment flows before customers lapse.
          </p>
        </div>

        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={repurchase.histogram} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="bucket" tick={{ fill: 'var(--chart-axis)', fontSize: 11 }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fill: 'var(--chart-axis)', fontSize: 11 }} axisLine={false} tickLine={false} width={44} />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--tooltip-bg)',
                  border: '1px solid var(--tooltip-border)',
                  borderRadius: '0.5rem',
                  fontSize: '12px',
                }}
              />
              <Legend wrapperStyle={{ fontSize: '11px' }} />
              <Bar dataKey="first_to_second_count" name="1st → 2nd Order" fill="#10b981" radius={[4, 4, 0, 0]} />
              <Bar dataKey="second_to_third_count" name="2nd → 3rd Order" fill="#38bdf8" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                <th className="py-2 pr-3 font-medium">Window</th>
                <th className="py-2 px-2 font-medium text-right">1st → 2nd Orders</th>
                <th className="py-2 px-2 font-medium text-right">1st → 2nd Share</th>
                <th className="py-2 px-2 font-medium text-right">2nd → 3rd Orders</th>
                <th className="py-2 pl-2 font-medium text-right">2nd → 3rd Share</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-border">
              {repurchase.histogram.map((b) => (
                <tr key={b.bucket} className="hover:bg-obsidian-elevated/40">
                  <td className="py-2 pr-3 font-mono font-medium text-obsidian-text">{b.bucket}</td>
                  <td className="py-2 px-2 text-right font-mono">{fmtNumber(b.first_to_second_count)}</td>
                  <td className="py-2 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                    {fmtPercent(b.first_to_second_pct)}
                  </td>
                  <td className="py-2 px-2 text-right font-mono">{fmtNumber(b.second_to_third_count)}</td>
                  <td className="py-2 pl-2 text-right font-mono text-sky-500">{fmtPercent(b.second_to_third_pct)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Subscription vs One-Time Comparison */}
      {subs && subs.segments.length > 0 && (
        <div className="space-y-4">
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-obsidian-text">
                  Subscription vs. One-Time Cohort LTV Trajectory
                </h2>
                <p className="text-xs text-obsidian-muted">
                  Comparing customers acquired on a subscription first order vs. one-time purchase first order.
                </p>
              </div>
              <div className="inline-flex rounded-lg border border-obsidian-border bg-obsidian-elevated p-1 gap-1">
                <button
                  type="button"
                  onClick={() => setLtvMode('rev')}
                  className={`px-3 py-1 rounded-md text-xs font-medium ${
                    ltvMode === 'rev' ? 'bg-emerald-500 text-[#041b11] font-semibold' : 'text-obsidian-muted'
                  }`}
                >
                  Revenue LTV
                </button>
                <button
                  type="button"
                  onClick={() => setLtvMode('margin')}
                  className={`px-3 py-1 rounded-md text-xs font-medium ${
                    ltvMode === 'margin' ? 'bg-emerald-500 text-[#041b11] font-semibold' : 'text-obsidian-muted'
                  }`}
                >
                  Gross-Margin LTV
                </button>
              </div>
            </div>

            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={subs.curve} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                  <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
                  <XAxis
                    dataKey="day"
                    tickFormatter={(d) => `${d}d`}
                    tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    tickFormatter={(v) => fmtCurrencyExact(Number(v))}
                    tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                    axisLine={false}
                    tickLine={false}
                    width={64}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--tooltip-bg)',
                      border: '1px solid var(--tooltip-border)',
                      borderRadius: '0.5rem',
                      fontSize: '12px',
                    }}
                    labelFormatter={(d) => `Day ${d}`}
                    formatter={(v: number, n: string) => [fmtCurrencyExact(v), n]}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Line
                    type="monotone"
                    dataKey={ltvMode === 'rev' ? 'subscription_rev_ltv' : 'subscription_margin_ltv'}
                    name="Subscription Cohort"
                    stroke="#10b981"
                    strokeWidth={2.5}
                    dot={{ r: 3.5 }}
                    connectNulls
                  />
                  <Line
                    type="monotone"
                    dataKey={ltvMode === 'rev' ? 'one_time_rev_ltv' : 'one_time_margin_ltv'}
                    name="One-Time Cohort"
                    stroke="#f59e0b"
                    strokeWidth={2.5}
                    dot={{ r: 3.5 }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                    <th className="py-2 pr-3 font-medium">Segment</th>
                    <th className="py-2 px-2 font-medium text-right">Customers</th>
                    <th className="py-2 px-2 font-medium text-right">Share</th>
                    <th className="py-2 px-2 font-medium text-right">1st Order AOV</th>
                    <th className="py-2 px-2 font-medium text-right">Repeat Rate</th>
                    <th className="py-2 px-2 font-medium text-right">90d Rev LTV</th>
                    <th className="py-2 px-2 font-medium text-right">180d Rev LTV</th>
                    <th className="py-2 px-2 font-medium text-right">365d Rev LTV</th>
                    <th className="py-2 pl-2 font-medium text-right">365d Retention</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-border">
                  {subs.segments.map((seg) => (
                    <tr key={seg.segment} className="hover:bg-obsidian-elevated/40">
                      <td className="py-2.5 pr-3 font-semibold text-obsidian-text">{seg.label}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtNumber(seg.customers)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtPercent(seg.customer_share_pct)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(seg.first_order_aov)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtPercent(seg.repeat_rate_pct)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(seg.revenue_ltv['90'])}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(seg.revenue_ltv['180'])}</td>
                      <td className="py-2.5 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                        {fmtCurrencyExact(seg.revenue_ltv['365'])}
                      </td>
                      <td className="py-2.5 pl-2 text-right font-mono">{fmtPercent(seg.retention_pct['365'])}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Monthly Subscription vs One-Time Breakdown */}
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold text-obsidian-text">Monthly Acquisition Cohorts — Subscription vs. One-Time</h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                    <th className="py-2 pr-3 font-medium">Cohort Month</th>
                    <th className="py-2 px-2 font-medium text-right">Sub Cust.</th>
                    <th className="py-2 px-2 font-medium text-right">One-Time Cust.</th>
                    <th className="py-2 px-2 font-medium text-right">Sub Share</th>
                    <th className="py-2 px-2 font-medium text-right">Sub 90d Rev LTV</th>
                    <th className="py-2 px-2 font-medium text-right">One-Time 90d Rev LTV</th>
                    <th className="py-2 px-2 font-medium text-right">Sub 90d Margin LTV</th>
                    <th className="py-2 pl-2 font-medium text-right">One-Time 90d Margin LTV</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-border">
                  {subs.monthly_cohorts.map((row) => (
                    <tr key={row.cohort_month} className="hover:bg-obsidian-elevated/40">
                      <td className="py-2 pr-3 font-mono text-obsidian-text">{row.cohort_month}</td>
                      <td className="py-2 px-2 text-right font-mono">{fmtNumber(row.sub_customers)}</td>
                      <td className="py-2 px-2 text-right font-mono">{fmtNumber(row.onetime_customers)}</td>
                      <td className="py-2 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                        {fmtPercent(row.sub_share_pct)}
                      </td>
                      <td className="py-2 px-2 text-right font-mono">{fmtCurrencyExact(row.sub_rev_ltv_90d)}</td>
                      <td className="py-2 px-2 text-right font-mono">{fmtCurrencyExact(row.onetime_rev_ltv_90d)}</td>
                      <td className="py-2 px-2 text-right font-mono">{fmtCurrencyExact(row.sub_margin_ltv_90d)}</td>
                      <td className="py-2 pl-2 text-right font-mono">{fmtCurrencyExact(row.onetime_margin_ltv_90d)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
