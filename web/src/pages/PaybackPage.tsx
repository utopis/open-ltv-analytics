import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Pencil, Plus, Trash2, X } from 'lucide-react';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { AdSpendItem, PaybackResponse } from '../types';
import { fmtCurrency, fmtCurrencyExact, fmtDays, fmtNumber, fmtRatio } from '../utils/format';

const LINE_COLORS = ['#10b981', '#38bdf8', '#f59e0b', '#a78bfa', '#fb7185', '#34d399'];

export function PaybackPage({ onDataChanged }: { onDataChanged: () => void }) {
  const [groupBy, setGroupBy] = useState<'channel' | 'cohort'>('channel');
  const [selectedGroup, setSelectedGroup] = useState<string>('');
  const [payback, setPayback] = useState<PaybackResponse | null>(null);
  const [spendRows, setSpendRows] = useState<AdSpendItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Ad Spend CRUD Form
  const [editingId, setEditingId] = useState<string | null>(null);
  const [spendDate, setSpendDate] = useState('2026-11-30');
  const [spendChannel, setSpendChannel] = useState('Meta Ads');
  const [spendAmount, setSpendAmount] = useState('');
  const [spendNotes, setSpendNotes] = useState('');
  const [formMsg, setFormMsg] = useState<string | null>(null);
  const [formErr, setFormErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pb, sp] = await Promise.all([api.payback(groupBy), api.listAdSpend()]);
      setPayback(pb);
      setSpendRows(sp.items);
      if (pb.groups.length > 0) {
        setSelectedGroup((prev) => (pb.groups.some((g) => g.group === prev) ? prev : pb.groups[0].group));
      } else {
        setSelectedGroup('');
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load CAC payback curves.');
    } finally {
      setLoading(false);
    }
  }, [groupBy]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeGroup = useMemo(() => {
    if (!payback) return null;
    return payback.groups.find((g) => g.group === selectedGroup) ?? payback.groups[0] ?? null;
  }, [payback, selectedGroup]);

  // Multi-group comparison chart data (top 5 groups)
  const comparisonChartData = useMemo(() => {
    if (!payback) return [];
    const shown = payback.groups.slice(0, 5);
    return payback.days.map((day, i) => {
      const pt: Record<string, number | string | null> = { day };
      for (const g of shown) {
        pt[g.group] = g.curve[i]?.margin_ltv ?? null;
      }
      return pt;
    });
  }, [payback]);

  const resetForm = () => {
    setEditingId(null);
    setSpendAmount('');
    setSpendNotes('');
    setFormErr(null);
  };

  const handleSaveSpend = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormErr(null);
    setFormMsg(null);
    const num = Number(spendAmount);
    if (!Number.isFinite(num) || num < 0) {
      setFormErr('Spend must be a valid non-negative number.');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        spend_date: spendDate,
        channel: spendChannel.trim(),
        spend: num,
        notes: spendNotes.trim(),
      };
      if (editingId) {
        await api.updateAdSpend(editingId, payload);
        setFormMsg('Updated ad spend entry — CAC payback curves recalculated.');
      } else {
        await api.createAdSpend(payload);
        setFormMsg('Added ad spend entry — CAC payback curves recalculated.');
      }
      resetForm();
      await load();
      onDataChanged();
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : 'Failed to save ad spend.');
    } finally {
      setSaving(false);
    }
  };

  const handleDeleteSpend = async (id: string) => {
    setFormErr(null);
    setFormMsg(null);
    try {
      await api.deleteAdSpend(id);
      setFormMsg('Deleted ad spend record.');
      await load();
      onDataChanged();
    } catch (err) {
      setFormErr(err instanceof Error ? err.message : 'Failed to delete ad spend.');
    }
  };

  const startEdit = (row: AdSpendItem) => {
    setEditingId(row.id);
    setSpendDate(row.spend_date);
    setSpendChannel(row.channel);
    setSpendAmount(String(row.spend));
    setSpendNotes(row.notes);
    setFormErr(null);
    setFormMsg(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            CAC Payback Curves &amp; Ad Spend
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
            Track cumulative gross-margin LTV against CAC with interpolated breakeven day markers.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg border border-obsidian-border bg-obsidian-elevated p-1 gap-1">
            {(['channel', 'cohort'] as const).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setGroupBy(mode)}
                className={`px-3 py-1 rounded-md text-xs font-medium capitalize ${
                  groupBy === mode ? 'bg-emerald-500 text-[#041b11] font-semibold' : 'text-obsidian-muted hover:text-obsidian-text'
                }`}
              >
                By {mode}
              </button>
            ))}
          </div>
          <CsvExportButton href={`/api/payback?group_by=${groupBy}&format=csv`} label="Export Payback CSV" />
        </div>
      </div>

      {loading ? (
        <LoadingState label="Computing CAC payback curves..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : !payback || payback.groups.length === 0 ? (
        <EmptyState
          title="No payback data available"
          description="Import orders and log channel ad spend below to measure CAC payback."
        />
      ) : (
        <>
          {payback.blended && (
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
              <KpiCard
                label="Blended CAC"
                value={fmtCurrencyExact(payback.blended.cac)}
                sublabel={`${fmtCurrency(payback.blended.total_ad_spend, 0)} spend / ${fmtNumber(payback.blended.customers)} cust.`}
              />
              <KpiCard
                label="Blended Breakeven Day"
                value={
                  payback.blended.breakeven_day !== null
                    ? `Day ${Math.round(payback.blended.breakeven_day)}`
                    : 'Not reached'
                }
                sublabel="Where cumulative gross-margin LTV >= CAC"
                accent="emerald"
              />
              <KpiCard
                label="Blended 180d Margin LTV:CAC"
                value={fmtRatio(payback.blended.ltv_cac_180d)}
                sublabel={`180d Margin LTV ${fmtCurrencyExact(payback.blended.margin_ltv_180d)}`}
              />
              <KpiCard
                label="Blended 365d Margin LTV:CAC"
                value={fmtRatio(payback.blended.ltv_cac_365d)}
                sublabel={`365d Margin LTV ${fmtCurrencyExact(payback.blended.margin_ltv_365d)}`}
                accent="emerald"
              />
            </div>
          )}

          {/* Focused Group Payback Curve with Breakeven Day Marker */}
          {activeGroup && (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
              <div className="card p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-obsidian-text">
                      Payback Curve &amp; Breakeven Marker — {activeGroup.group}
                    </h2>
                    <p className="text-xs text-obsidian-muted">
                      CAC {fmtCurrencyExact(activeGroup.cac)} · Breakeven:{' '}
                      <span className="font-mono text-emerald-600 dark:text-emerald-400">
                        {activeGroup.breakeven_day === 0
                          ? 'Day 0 (Organic / Instant)'
                          : activeGroup.breakeven_day !== null
                            ? `Day ${activeGroup.breakeven_day.toFixed(1)}`
                            : 'Not reached within 365d'}
                      </span>
                    </p>
                  </div>
                  <select
                    aria-label="Select payback group"
                    value={activeGroup.group}
                    onChange={(e) => setSelectedGroup(e.target.value)}
                    className="input-field text-xs py-1.5"
                  >
                    {payback.groups.map((g) => (
                      <option key={g.group} value={g.group}>
                        {g.group}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={activeGroup.curve} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="day"
                        type="number"
                        domain={[0, 365]}
                        tickFormatter={(d) => `${d}d`}
                        tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        tickFormatter={(v) => fmtCurrency(Number(v), 0)}
                        tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        width={56}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: 'var(--tooltip-bg)',
                          border: '1px solid var(--tooltip-border)',
                          borderRadius: '0.5rem',
                          fontSize: '12px',
                        }}
                        labelFormatter={(d) => `Day ${d}`}
                        formatter={(val: number, name: string) => [fmtCurrencyExact(val), name]}
                      />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      {activeGroup.cac > 0 && (
                        <ReferenceLine
                          y={activeGroup.cac}
                          stroke="#f59e0b"
                          strokeDasharray="5 4"
                          label={{
                            value: `CAC ${fmtCurrencyExact(activeGroup.cac)}`,
                            position: 'insideTopRight',
                            fill: '#f59e0b',
                            fontSize: 11,
                          }}
                        />
                      )}
                      {activeGroup.breakeven_day !== null && activeGroup.breakeven_day > 0 && (
                        <ReferenceLine
                          x={activeGroup.breakeven_day}
                          stroke="#10b981"
                          strokeDasharray="4 4"
                          label={{
                            value: `Breakeven D${Math.round(activeGroup.breakeven_day)}`,
                            position: 'insideTopLeft',
                            fill: '#10b981',
                            fontSize: 11,
                          }}
                        />
                      )}
                      <Line
                        type="monotone"
                        dataKey="margin_ltv"
                        name="Cumulative Gross-Margin LTV"
                        stroke="#10b981"
                        strokeWidth={2.5}
                        dot={{ r: 3 }}
                        connectNulls
                      />
                      <Line
                        type="monotone"
                        dataKey="revenue_ltv"
                        name="Cumulative Revenue LTV"
                        stroke="#38bdf8"
                        strokeWidth={1.75}
                        strokeDasharray="4 3"
                        dot={false}
                        connectNulls
                      />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              {/* Multi-Group Comparison */}
              <div className="card p-5 space-y-4">
                <div>
                  <h2 className="text-sm font-semibold text-obsidian-text">
                    Gross-Margin LTV Comparison ({groupBy === 'channel' ? 'All Channels' : 'Earliest 5 Cohorts'})
                  </h2>
                  <p className="text-xs text-obsidian-muted">Cumulative gross-margin LTV over days 0–365</p>
                </div>
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={comparisonChartData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                      <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" vertical={false} />
                      <XAxis
                        dataKey="day"
                        tickFormatter={(d) => `${d}d`}
                        tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        tickFormatter={(v) => fmtCurrency(Number(v), 0)}
                        tick={{ fill: 'var(--chart-axis)', fontSize: 11 }}
                        axisLine={false}
                        tickLine={false}
                        width={56}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: 'var(--tooltip-bg)',
                          border: '1px solid var(--tooltip-border)',
                          borderRadius: '0.5rem',
                          fontSize: '12px',
                        }}
                        labelFormatter={(d) => `Day ${d}`}
                        formatter={(val: number, name: string) => [fmtCurrencyExact(val), name]}
                      />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      {payback.groups.slice(0, 5).map((g, idx) => (
                        <Line
                          key={g.group}
                          type="monotone"
                          dataKey={g.group}
                          stroke={LINE_COLORS[idx % LINE_COLORS.length]}
                          strokeWidth={2}
                          dot={false}
                          connectNulls
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}

          {/* Payback Summary Table */}
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold text-obsidian-text">
              Payback Summary Table ({groupBy === 'channel' ? 'By Channel' : 'By Acquisition Cohort'})
            </h2>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                    <th className="py-2 pr-3 font-medium capitalize">{groupBy}</th>
                    <th className="py-2 px-2 font-medium text-right">Customers</th>
                    <th className="py-2 px-2 font-medium text-right">Ad Spend</th>
                    <th className="py-2 px-2 font-medium text-right">CAC</th>
                    <th className="py-2 px-2 font-medium text-right">Breakeven Day</th>
                    <th className="py-2 px-2 font-medium text-right">90d Margin LTV</th>
                    <th className="py-2 px-2 font-medium text-right">180d Margin LTV</th>
                    <th className="py-2 px-2 font-medium text-right">365d Margin LTV</th>
                    <th className="py-2 pl-2 font-medium text-right">180d LTV:CAC</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-border">
                  {payback.groups.map((g) => (
                    <tr
                      key={g.group}
                      onClick={() => setSelectedGroup(g.group)}
                      className={`cursor-pointer hover:bg-obsidian-elevated/60 ${
                        activeGroup?.group === g.group ? 'bg-emerald-500/5' : ''
                      }`}
                    >
                      <td className="py-2.5 pr-3 font-medium text-obsidian-text">{g.group}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtNumber(g.customers)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrency(g.total_ad_spend, 0)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(g.cac)}</td>
                      <td className="py-2.5 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                        {g.breakeven_day === 0
                          ? 'Day 0'
                          : g.breakeven_day !== null
                            ? fmtDays(g.breakeven_day)
                            : 'Not reached'}
                      </td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(g.margin_ltv_90d)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(g.margin_ltv_180d)}</td>
                      <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(g.margin_ltv_365d)}</td>
                      <td className="py-2.5 pl-2 text-right font-mono">{fmtRatio(g.ltv_cac_180d)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Ad Spend Input & Ledger */}
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-obsidian-text">Ad Spend Input &amp; Ledger</h2>
                <p className="text-xs text-obsidian-muted">
                  Add, edit, or delete channel ad spend records to update CAC, payback curves, and P&amp;L contribution margin.
                </p>
              </div>
              <CsvExportButton href="/api/ad-spend?format=csv" label="Export Spend CSV" />
            </div>

            <form onSubmit={handleSaveSpend} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
              <div>
                <label className="block text-[11px] font-medium text-obsidian-muted mb-1">Date</label>
                <input
                  type="date"
                  value={spendDate}
                  onChange={(e) => setSpendDate(e.target.value)}
                  required
                  className="input-field w-full text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-obsidian-muted mb-1">Channel</label>
                <input
                  type="text"
                  value={spendChannel}
                  onChange={(e) => setSpendChannel(e.target.value)}
                  placeholder="Meta Ads"
                  required
                  className="input-field w-full text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-obsidian-muted mb-1">Spend ($)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={spendAmount}
                  onChange={(e) => setSpendAmount(e.target.value)}
                  placeholder="250.00"
                  required
                  className="input-field w-full text-xs font-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] font-medium text-obsidian-muted mb-1">Notes</label>
                <input
                  type="text"
                  value={spendNotes}
                  onChange={(e) => setSpendNotes(e.target.value)}
                  placeholder="Optional campaign note"
                  className="input-field w-full text-xs"
                />
              </div>
              <div className="flex items-center gap-2">
                <button type="submit" disabled={saving} className="btn-primary text-xs inline-flex items-center gap-1.5 flex-1 justify-center">
                  <Plus className="w-3.5 h-3.5" />
                  {editingId ? 'Save Edit' : 'Add Spend'}
                </button>
                {editingId && (
                  <button type="button" onClick={resetForm} className="btn-secondary p-2" title="Cancel edit">
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </form>

            {formErr && <div className="text-xs text-rose-500">{formErr}</div>}
            {formMsg && <div className="text-xs text-emerald-600 dark:text-emerald-400">{formMsg}</div>}

            {spendRows.length === 0 ? (
              <EmptyState
                title="No ad spend entries yet"
                description="Log your first channel spend row above to calculate CAC and breakeven payback days."
              />
            ) : (
              <div className="overflow-x-auto max-h-80 overflow-y-auto">
                <table className="w-full text-xs">
                  <thead className="sticky top-0 bg-obsidian-surface">
                    <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                      <th className="py-2 pr-3 font-medium">Date</th>
                      <th className="py-2 px-2 font-medium">Channel</th>
                      <th className="py-2 px-2 font-medium text-right">Spend</th>
                      <th className="py-2 px-2 font-medium">Notes</th>
                      <th className="py-2 pl-2 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-obsidian-border">
                    {spendRows.slice(0, 60).map((row) => (
                      <tr key={row.id} className="hover:bg-obsidian-elevated/40">
                        <td className="py-2 pr-3 font-mono text-obsidian-text">{row.spend_date}</td>
                        <td className="py-2 px-2 text-obsidian-text">{row.channel}</td>
                        <td className="py-2 px-2 text-right font-mono">{fmtCurrencyExact(row.spend)}</td>
                        <td className="py-2 px-2 text-obsidian-muted truncate max-w-[220px]">{row.notes || '—'}</td>
                        <td className="py-2 pl-2 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => startEdit(row)}
                              className="p-1 rounded hover:bg-obsidian-elevated text-obsidian-muted hover:text-obsidian-text"
                              aria-label={`Edit spend ${row.id}`}
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleDeleteSpend(row.id)}
                              className="p-1 rounded hover:bg-rose-500/15 text-obsidian-muted hover:text-rose-500"
                              aria-label={`Delete spend ${row.id}`}
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
