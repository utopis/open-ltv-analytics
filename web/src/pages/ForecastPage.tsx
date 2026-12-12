import { useCallback, useEffect, useState } from 'react';
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Info } from 'lucide-react';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { ForecastResponse } from '../types';
import { fmtCompactCurrency, fmtCurrency, fmtCurrencyExact, fmtNumber, fmtPercent } from '../utils/format';

export function ForecastPage() {
  const [horizonDays, setHorizonDays] = useState(90);
  const [data, setData] = useState<ForecastResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.forecast(horizonDays);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to compute revenue and LTV forecast.');
    } finally {
      setLoading(false);
    }
  }, [horizonDays]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) return <LoadingState label="Fitting Holt-Winters and BG/NBD + Gamma-Gamma models..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data || data.history_days === 0) {
    return (
      <EmptyState
        title="No order history available to forecast"
        description="Seed demo data or upload historical Shopify orders to generate 90-day revenue and BG/NBD + Gamma-Gamma LTV projections."
      />
    );
  }

  const revSum = data.revenue_forecast.summary;
  const clvSum = data.clv_model.summary;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
              {horizonDays}-Day Revenue &amp; Predictive LTV Forecast
            </h1>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wide bg-sky-500/15 text-sky-600 dark:text-sky-400 border border-sky-500/30">
              Statistical Estimate
            </span>
          </div>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">{data.estimate_disclaimer}</p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Forecast horizon"
            value={horizonDays}
            onChange={(e) => setHorizonDays(Number(e.target.value))}
            className="input-field text-xs py-1.5"
          >
            <option value={30}>30-Day Horizon</option>
            <option value={60}>60-Day Horizon</option>
            <option value={90}>90-Day Horizon</option>
            <option value={180}>180-Day Horizon</option>
          </select>
          <CsvExportButton
            href={`/api/forecast?horizon_days=${horizonDays}&table=revenue&format=csv`}
            label="Revenue CSV"
          />
          <CsvExportButton
            href={`/api/forecast?horizon_days=${horizonDays}&table=clv&format=csv`}
            label="CLV Cohorts CSV"
          />
        </div>
      </div>

      {data.history_warning && (
        <div className="card p-3.5 border-amber-500/40 bg-amber-500/10 text-xs text-amber-700 dark:text-amber-300 flex items-start gap-2">
          <Info className="w-4 h-4 mt-0.5 shrink-0" />
          <span>{data.history_warning}</span>
        </div>
      )}

      {/* Forecast KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          label={`Projected ${horizonDays}d Store Revenue (Est.)`}
          value={fmtCompactCurrency(revSum.forecast_total_revenue)}
          sublabel={`80% interval: ${fmtCompactCurrency(revSum.forecast_lower_80_total)} – ${fmtCompactCurrency(revSum.forecast_upper_80_total)}`}
          accent="emerald"
        />
        <KpiCard
          label="95% Confidence Range (Est.)"
          value={`${fmtCompactCurrency(revSum.forecast_lower_95_total)} – ${fmtCompactCurrency(revSum.forecast_upper_95_total)}`}
          sublabel={`vs. prior ${horizonDays}d: ${revSum.projected_change_pct >= 0 ? '+' : ''}${fmtPercent(revSum.projected_change_pct)}`}
        />
        <KpiCard
          label={`Existing Base Next-${horizonDays}d Repeat Rev`}
          value={fmtCompactCurrency(clvSum.existing_base_next_90d_revenue)}
          sublabel={`80% band: ${fmtCompactCurrency(clvSum.existing_base_next_90d_p10)} – ${fmtCompactCurrency(clvSum.existing_base_next_90d_p90)}`}
          accent="emerald"
        />
        <KpiCard
          label="Predicted 365d Avg LTV (BG/NBD + GG)"
          value={fmtCurrencyExact(clvSum.avg_predicted_365d_ltv)}
          sublabel={`Margin LTV est. ${fmtCurrencyExact(clvSum.avg_predicted_365d_margin_ltv)} · ${fmtNumber(clvSum.customers_modeled)} cust.`}
        />
      </div>

      {/* 90-Day Daily Revenue Forecast Chart */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-obsidian-text">
              Daily Revenue Forecast with 80% &amp; 95% Prediction Intervals
            </h2>
            <p className="text-xs text-obsidian-muted">
              Method: {data.revenue_forecast.method}
              {revSum.mape_pct !== null ? ` · In-sample MAPE: ${revSum.mape_pct.toFixed(1)}%` : ''}
            </p>
          </div>
          <span className="text-[11px] font-mono text-obsidian-muted">{data.history_days} days history</span>
        </div>

        <div className="h-80 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data.revenue_forecast.series} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="date"
                minTickGap={28}
                tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                tickFormatter={(v) => fmtCurrency(Number(v), 0)}
                tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={58}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: 'var(--tooltip-bg)',
                  border: '1px solid var(--tooltip-border)',
                  borderRadius: '0.5rem',
                  fontSize: '12px',
                }}
                formatter={(val: number, name: string) => [fmtCurrencyExact(val), name]}
              />
              <Legend wrapperStyle={{ fontSize: '11px' }} />
              <Area
                type="monotone"
                dataKey="upper_95"
                name="95% Upper Bound"
                stroke="none"
                fill="#10b981"
                fillOpacity={0.1}
                connectNulls={false}
              />
              <Area
                type="monotone"
                dataKey="upper_80"
                name="80% Upper Bound"
                stroke="none"
                fill="#10b981"
                fillOpacity={0.18}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="actual_revenue"
                name="Historical Actual"
                stroke="var(--chart-actual)"
                strokeWidth={2}
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="forecast_revenue"
                name="Forecast Estimate (Point)"
                stroke="#10b981"
                strokeWidth={2.5}
                strokeDasharray="5 3"
                dot={false}
                connectNulls={false}
              />
              <Line
                type="monotone"
                dataKey="lower_80"
                name="80% Lower Bound"
                stroke="#10b981"
                strokeOpacity={0.45}
                strokeWidth={1}
                strokeDasharray="2 3"
                dot={false}
                connectNulls={false}
              />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* BG/NBD + Gamma-Gamma Cohort LTV Projections */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-obsidian-text">
              BG/NBD + Gamma-Gamma Predictive LTV by Cohort (Estimates w/ 80% Intervals)
            </h2>
            <p className="text-xs text-obsidian-muted">{data.clv_model.method}</p>
          </div>
          <div className="text-[11px] font-mono text-obsidian-muted">
            r={data.clv_model.params.r} · α={data.clv_model.params.alpha_weeks}w · a={data.clv_model.params.a} · b={data.clv_model.params.b}
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-obsidian-border text-obsidian-muted text-right">
                <th className="py-2 pr-3 text-left font-medium">Cohort Month</th>
                <th className="py-2 px-2 font-medium">Customers</th>
                <th className="py-2 px-2 font-medium">Realized LTV</th>
                <th className="py-2 px-2 font-medium">+{horizonDays}d Est.</th>
                <th className="py-2 px-2 font-medium">Pred. {horizonDays}d LTV (P10–P90)</th>
                <th className="py-2 px-2 font-medium">Pred. 365d LTV (P10–P90)</th>
                <th className="py-2 px-2 font-medium">365d Margin LTV</th>
                <th className="py-2 pl-2 font-medium">Exp. Orders ({horizonDays}d)</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-obsidian-border font-mono">
              {data.clv_model.cohorts.map((row) => (
                <tr key={row.cohort_month} className="hover:bg-obsidian-elevated/40">
                  <td className="py-2.5 pr-3 text-left text-obsidian-text">{row.cohort_month}</td>
                  <td className="py-2.5 px-2 text-right">{fmtNumber(row.customers)}</td>
                  <td className="py-2.5 px-2 text-right">{fmtCurrencyExact(row.historical_ltv)}</td>
                  <td className="py-2.5 px-2 text-right text-emerald-600 dark:text-emerald-400">
                    +{fmtCurrencyExact(row.predicted_incremental_90d)}
                  </td>
                  <td className="py-2.5 px-2 text-right">
                    <span className="font-semibold text-obsidian-text">{fmtCurrencyExact(row.predicted_ltv_90d)}</span>
                    <span className="block text-[10px] text-obsidian-muted">
                      {fmtCurrencyExact(row.predicted_ltv_90d_p10)} – {fmtCurrencyExact(row.predicted_ltv_90d_p90)}
                    </span>
                  </td>
                  <td className="py-2.5 px-2 text-right">
                    <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                      {fmtCurrencyExact(row.predicted_ltv_365d)}
                    </span>
                    <span className="block text-[10px] text-obsidian-muted">
                      {fmtCurrencyExact(row.predicted_ltv_365d_p10)} – {fmtCurrencyExact(row.predicted_ltv_365d_p90)}
                    </span>
                  </td>
                  <td className="py-2.5 px-2 text-right">{fmtCurrencyExact(row.predicted_margin_ltv_365d)}</td>
                  <td className="py-2.5 pl-2 text-right">{row.expected_orders_next_90d.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
