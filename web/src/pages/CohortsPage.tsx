import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { CohortMetric, CohortsResponse } from '../types';
import { fmtCurrencyExact, fmtNumber, fmtPercent } from '../utils/format';

const METRIC_LABELS: Record<CohortMetric, { label: string; desc: string }> = {
  revenue_ltv: {
    label: 'Revenue LTV',
    desc: 'Cumulative net revenue per mature acquired customer at each day horizon.',
  },
  margin_ltv: {
    label: 'Gross-Margin LTV',
    desc: 'Cumulative gross profit (net rev + shipping rev − COGS − shipping − payment fees − handling) per customer.',
  },
  retention_pct: {
    label: '% Customers Retained',
    desc: 'Share of mature cohort customers still ordering on or after each day milestone (D0 = 100%).',
  },
};

export function CohortsPage() {
  const [metric, setMetric] = useState<CohortMetric>('revenue_ltv');
  const [channel, setChannel] = useState<string>('all');
  const [orderType, setOrderType] = useState<'all' | 'subscription' | 'one_time'>('all');
  const [data, setData] = useState<CohortsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.cohorts(metric, channel, orderType);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load cohort heatmap.');
    } finally {
      setLoading(false);
    }
  }, [metric, channel, orderType]);

  useEffect(() => {
    void load();
  }, [load]);

  const maxCellVal = useMemo(() => {
    if (!data) return 1;
    let maxV = 0;
    for (const c of data.cohorts) {
      for (const h of data.horizons) {
        const v = c[metric][String(h)];
        if (v !== null && v !== undefined && v > maxV) maxV = v;
      }
    }
    return Math.max(maxV, 1);
  }, [data, metric]);

  const csvUrl = useMemo(() => {
    const qs = new URLSearchParams({ metric, order_type: orderType, format: 'csv' });
    if (channel !== 'all') qs.set('channel', channel);
    return `/api/cohorts?${qs.toString()}`;
  }, [metric, channel, orderType]);

  const formatCell = (val: number | null | undefined) => {
    if (val === null || val === undefined) return '—';
    return metric === 'retention_pct' ? fmtPercent(val, 1) : fmtCurrencyExact(val);
  };

  const cellBg = (val: number | null | undefined, horizon: number) => {
    if (val === null || val === undefined) return 'transparent';
    const ratio = metric === 'retention_pct' ? Math.min(val / 100, 1) : Math.min(Math.max(val, 0) / maxCellVal, 1);
    const alpha = horizon === 0 && metric === 'retention_pct' ? 0.14 : 0.08 + ratio * 0.42;
    return `rgba(16, 185, 129, ${alpha.toFixed(3)})`;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Cohort LTV &amp; Retention Heatmap
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">{METRIC_LABELS[metric].desc}</p>
        </div>
        <CsvExportButton href={csvUrl} label="Export Cohorts CSV" />
      </div>

      {/* Controls Bar */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-obsidian-border bg-obsidian-elevated p-1 gap-1 flex-wrap">
          {(['revenue_ltv', 'margin_ltv', 'retention_pct'] as CohortMetric[]).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMetric(m)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
                metric === m
                  ? 'bg-emerald-500 text-[#041b11] font-semibold'
                  : 'text-obsidian-muted hover:text-obsidian-text'
              }`}
            >
              {METRIC_LABELS[m].label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter by acquisition channel"
            value={channel}
            onChange={(e) => setChannel(e.target.value)}
            className="input-field text-xs py-1.5"
          >
            <option value="all">All Channels</option>
            {(data?.channels ?? []).map((ch) => (
              <option key={ch} value={ch}>
                {ch}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by first order type"
            value={orderType}
            onChange={(e) => setOrderType(e.target.value as 'all' | 'subscription' | 'one_time')}
            className="input-field text-xs py-1.5"
          >
            <option value="all">All Order Types</option>
            <option value="subscription">Subscription 1st Order</option>
            <option value="one_time">One-Time 1st Order</option>
          </select>
        </div>
      </div>

      {loading ? (
        <LoadingState label="Calculating cohort horizons..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : !data || data.cohorts.length === 0 ? (
        <EmptyState
          title="No cohorts match these filters"
          description="Try broadening your channel or order type filter, or import orders with acquisition dates."
        />
      ) : (
        <>
          {data.summary && (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
              <KpiCard label="Total Customers" value={fmtNumber(data.summary.customers)} sublabel="Filtered cohorts" />
              <KpiCard label="Day 30" value={formatCell(data.summary[metric]['30'])} accent="emerald" />
              <KpiCard label="Day 60" value={formatCell(data.summary[metric]['60'])} />
              <KpiCard label="Day 90" value={formatCell(data.summary[metric]['90'])} accent="emerald" />
              <KpiCard label="Day 180" value={formatCell(data.summary[metric]['180'])} />
              <KpiCard label="Day 365" value={formatCell(data.summary[metric]['365'])} accent="emerald" />
            </div>
          )}

          <div className="card p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-obsidian-muted">
              <span>
                Acq. month × days since first order (reference max date: <span className="font-mono">{data.max_date}</span>)
              </span>
              <span>Dashes (—) indicate cohorts not yet matured to that horizon</span>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs border-collapse">
                <thead>
                  <tr className="border-b border-obsidian-border text-obsidian-muted">
                    <th className="py-2.5 pr-4 text-left font-medium sticky left-0 bg-obsidian-surface">Cohort Month</th>
                    <th className="py-2.5 px-3 text-right font-medium">Customers</th>
                    {data.horizons.map((h) => (
                      <th key={h} className="py-2.5 px-3 text-right font-medium">
                        {h === 0 ? 'Day 0' : `${h}d`}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-border">
                  {data.summary && (
                    <tr className="bg-obsidian-elevated/70 font-semibold">
                      <td className="py-2.5 pr-4 text-obsidian-text sticky left-0 bg-obsidian-elevated">
                        All Mature Cohorts
                      </td>
                      <td className="py-2.5 px-3 text-right font-mono text-obsidian-text">
                        {fmtNumber(data.summary.customers)}
                      </td>
                      {data.horizons.map((h) => (
                        <td key={h} className="py-2.5 px-3 text-right font-mono text-emerald-600 dark:text-emerald-400">
                          {formatCell(data.summary?.[metric][String(h)])}
                        </td>
                      ))}
                    </tr>
                  )}
                  {data.cohorts.map((row) => (
                    <tr key={row.cohort_month} className="hover:bg-obsidian-elevated/35">
                      <td className="py-2 pr-4 font-mono font-medium text-obsidian-text sticky left-0 bg-obsidian-surface">
                        {row.cohort_month}
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-obsidian-muted">
                        {fmtNumber(row.customers)}
                      </td>
                      {data.horizons.map((h) => {
                        const val = row[metric][String(h)];
                        const mature = row.mature_counts[String(h)];
                        return (
                          <td
                            key={h}
                            title={
                              val !== null
                                ? `${row.cohort_month} @ ${h}d: ${formatCell(val)} (${mature} mature customers)`
                                : `Cohort not yet matured to ${h} days`
                            }
                            style={{ backgroundColor: cellBg(val, h) }}
                            className="py-2 px-3 text-right font-mono text-obsidian-text border-l border-obsidian-border/50"
                          >
                            {formatCell(val)}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
