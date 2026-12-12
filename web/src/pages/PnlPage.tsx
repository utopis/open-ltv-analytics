import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Pencil, Plus, Save, Trash2, X } from 'lucide-react';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { CostSettings, PnlResponse, SkuCostItem } from '../types';
import { fmtCompactCurrency, fmtCurrency, fmtCurrencyExact, fmtNumber, fmtPercent, fmtRatio } from '../utils/format';

export function PnlPage({ onDataChanged }: { onDataChanged: () => void }) {
  const [granularity, setGranularity] = useState<'monthly' | 'daily'>('monthly');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [pnl, setPnl] = useState<PnlResponse | null>(null);
  const [skuItems, setSkuItems] = useState<SkuCostItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Cost Settings form
  const [costForm, setCostForm] = useState<CostSettings | null>(null);
  const [costSaving, setCostSaving] = useState(false);
  const [costMsg, setCostMsg] = useState<string | null>(null);
  const [costErr, setCostErr] = useState<string | null>(null);

  // SKU COGS CRUD form
  const [editingSku, setEditingSku] = useState<string | null>(null);
  const [skuCode, setSkuCode] = useState('');
  const [skuName, setSkuName] = useState('');
  const [skuCategory, setSkuCategory] = useState('Core');
  const [skuPrice, setSkuPrice] = useState('');
  const [skuCogs, setSkuCogs] = useState('');
  const [skuSaving, setSkuSaving] = useState(false);
  const [skuMsg, setSkuMsg] = useState<string | null>(null);
  const [skuErr, setSkuErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [pnlRes, skuRes] = await Promise.all([
        api.pnl(granularity, startDate || undefined, endDate || undefined),
        api.listSkuCosts(),
      ]);
      setPnl(pnlRes);
      setCostForm(pnlRes.cost_settings);
      setSkuItems(skuRes.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load P&L data.');
    } finally {
      setLoading(false);
    }
  }, [granularity, startDate, endDate]);

  useEffect(() => {
    void load();
  }, [load]);

  const pnlCsvUrl = useMemo(() => {
    const qs = new URLSearchParams({ granularity, format: 'csv' });
    if (startDate) qs.set('start_date', startDate);
    if (endDate) qs.set('end_date', endDate);
    return `/api/pnl?${qs.toString()}`;
  }, [granularity, startDate, endDate]);

  const handleSaveCostSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!costForm) return;
    setCostSaving(true);
    setCostErr(null);
    setCostMsg(null);
    try {
      await api.updateCostSettings(costForm);
      setCostMsg('Cost model saved — P&L, gross-margin LTV, and payback updated.');
      await load();
      onDataChanged();
    } catch (err) {
      setCostErr(err instanceof Error ? err.message : 'Failed to update cost settings.');
    } finally {
      setCostSaving(false);
    }
  };

  const resetSkuForm = () => {
    setEditingSku(null);
    setSkuCode('');
    setSkuName('');
    setSkuCategory('Core');
    setSkuPrice('');
    setSkuCogs('');
    setSkuErr(null);
  };

  const startEditSku = (item: SkuCostItem) => {
    setEditingSku(item.sku);
    setSkuCode(item.sku);
    setSkuName(item.product_name);
    setSkuCategory(item.category);
    setSkuPrice(String(item.unit_price));
    setSkuCogs(String(item.cogs));
    setSkuErr(null);
    setSkuMsg(null);
  };

  const handleSaveSku = async (e: React.FormEvent) => {
    e.preventDefault();
    setSkuErr(null);
    setSkuMsg(null);
    const priceNum = Number(skuPrice || 0);
    const cogsNum = Number(skuCogs);
    if (!Number.isFinite(cogsNum) || cogsNum < 0 || !Number.isFinite(priceNum) || priceNum < 0) {
      setSkuErr('Unit price and COGS must be non-negative numbers.');
      return;
    }
    setSkuSaving(true);
    try {
      if (editingSku) {
        await api.updateSkuCost(editingSku, {
          product_name: skuName.trim(),
          category: skuCategory.trim() || 'Core',
          unit_price: priceNum,
          cogs: cogsNum,
        });
        setSkuMsg(`Updated COGS for ${editingSku}.`);
      } else {
        await api.createSkuCost({
          sku: skuCode.trim(),
          product_name: skuName.trim(),
          category: skuCategory.trim() || 'Core',
          unit_price: priceNum,
          cogs: cogsNum,
        });
        setSkuMsg(`Saved COGS for ${skuCode.trim()}.`);
      }
      resetSkuForm();
      await load();
      onDataChanged();
    } catch (err) {
      setSkuErr(err instanceof Error ? err.message : 'Failed to save SKU COGS.');
    } finally {
      setSkuSaving(false);
    }
  };

  const handleDeleteSku = async (sku: string) => {
    setSkuErr(null);
    setSkuMsg(null);
    try {
      await api.deleteSkuCost(sku);
      setSkuMsg(`Removed custom COGS override for ${sku} (falls back to default COGS %).`);
      await load();
      onDataChanged();
    } catch (err) {
      setSkuErr(err instanceof Error ? err.message : 'Failed to delete SKU cost.');
    }
  };

  const chartRows = useMemo(() => {
    if (!pnl) return [];
    // Show last 90 days in daily view so chart stays crisp
    return granularity === 'daily' ? pnl.rows.slice(-90) : pnl.rows;
  }, [pnl, granularity]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Daily / Monthly P&amp;L &amp; SKU COGS
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
            Revenue, discounts, refunds, SKU COGS, shipping, payment fees, ad spend, and contribution margin.
          </p>
        </div>
        <CsvExportButton href={pnlCsvUrl} label={`Export ${granularity === 'daily' ? 'Daily' : 'Monthly'} P&L CSV`} />
      </div>

      {/* Filters */}
      <div className="card p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="inline-flex rounded-lg border border-obsidian-border bg-obsidian-elevated p-1 gap-1">
          {(['monthly', 'daily'] as const).map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => setGranularity(g)}
              className={`px-3 py-1.5 rounded-md text-xs font-medium capitalize ${
                granularity === g ? 'bg-emerald-500 text-[#041b11] font-semibold' : 'text-obsidian-muted hover:text-obsidian-text'
              }`}
            >
              {g} P&amp;L
            </button>
          ))}
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <label className="text-obsidian-muted">From</label>
          <input
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
            className="input-field text-xs py-1.5"
          />
          <label className="text-obsidian-muted">To</label>
          <input
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
            className="input-field text-xs py-1.5"
          />
          {(startDate || endDate) && (
            <button
              type="button"
              onClick={() => {
                setStartDate('');
                setEndDate('');
              }}
              className="btn-secondary text-xs py-1.5 px-2.5"
            >
              Clear
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <LoadingState label="Calculating P&L statement..." />
      ) : error ? (
        <ErrorBanner message={error} onRetry={() => void load()} />
      ) : !pnl || pnl.rows.length === 0 ? (
        <EmptyState
          title="No P&L rows in this date range"
          description="Clear the date filter or import order & ad spend records."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <KpiCard
              label="Net Revenue"
              value={fmtCompactCurrency(pnl.totals.net_revenue)}
              sublabel={`Gross ${fmtCompactCurrency(pnl.totals.gross_revenue)} · Disc ${fmtCompactCurrency(pnl.totals.discounts)} · Ref ${fmtCompactCurrency(pnl.totals.refunds)}`}
            />
            <KpiCard
              label="Gross Profit"
              value={fmtCompactCurrency(pnl.totals.gross_profit)}
              sublabel={`COGS ${fmtCompactCurrency(pnl.totals.cogs)} · Ship+Fees ${fmtCompactCurrency(pnl.totals.shipping_cost + pnl.totals.payment_fees + pnl.totals.handling_cost)}`}
            />
            <KpiCard
              label="Ad Spend"
              value={fmtCompactCurrency(pnl.totals.ad_spend)}
              sublabel={`Blended MER: ${fmtRatio(pnl.totals.mer)}`}
            />
            <KpiCard
              label="Contribution Margin"
              value={fmtCompactCurrency(pnl.totals.contribution_margin)}
              sublabel={`${fmtPercent(pnl.totals.contribution_margin_pct)} of net revenue`}
              accent={pnl.totals.contribution_margin >= 0 ? 'emerald' : 'rose'}
            />
          </div>

          {/* P&L Chart */}
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold text-obsidian-text">
              {granularity === 'daily' ? 'Daily (Last 90 Days)' : 'Monthly'} Revenue, Costs &amp; Contribution Margin
            </h2>
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartRows} margin={{ top: 8, right: 12, left: 0, bottom: 0 }}>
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
                    formatter={(val: number, name: string) => [fmtCurrency(val, 0), name]}
                  />
                  <Legend wrapperStyle={{ fontSize: '11px' }} />
                  <Bar dataKey="net_revenue" name="Net Revenue" fill="#38bdf8" fillOpacity={0.75} radius={[3, 3, 0, 0]} />
                  <Bar dataKey="ad_spend" name="Ad Spend" fill="#f59e0b" fillOpacity={0.8} radius={[3, 3, 0, 0]} />
                  <Line type="monotone" dataKey="contribution_margin" name="Contribution Margin" stroke="#10b981" strokeWidth={2.5} dot={false} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* P&L Statement Table */}
          <div className="card p-5 space-y-3">
            <h2 className="text-sm font-semibold text-obsidian-text">P&amp;L Statement Breakdown</h2>
            <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
              <table className="w-full text-xs whitespace-nowrap">
                <thead className="sticky top-0 bg-obsidian-surface z-10">
                  <tr className="border-b border-obsidian-border text-obsidian-muted text-right">
                    <th className="py-2 pr-3 text-left font-medium">Period</th>
                    <th className="py-2 px-2 font-medium">Orders</th>
                    <th className="py-2 px-2 font-medium">Gross Rev</th>
                    <th className="py-2 px-2 font-medium">Discounts</th>
                    <th className="py-2 px-2 font-medium">Refunds</th>
                    <th className="py-2 px-2 font-medium">Net Rev</th>
                    <th className="py-2 px-2 font-medium">COGS</th>
                    <th className="py-2 px-2 font-medium">Ship+Handle</th>
                    <th className="py-2 px-2 font-medium">Pay Fees</th>
                    <th className="py-2 px-2 font-medium">Ad Spend</th>
                    <th className="py-2 px-2 font-medium">Contrib. Margin</th>
                    <th className="py-2 pl-2 font-medium">CM %</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-obsidian-border font-mono">
                  <tr className="bg-obsidian-elevated/70 font-semibold">
                    <td className="py-2.5 pr-3 text-left font-sans text-obsidian-text">Total</td>
                    <td className="py-2.5 px-2 text-right">{fmtNumber(pnl.totals.orders)}</td>
                    <td className="py-2.5 px-2 text-right">{fmtCurrency(pnl.totals.gross_revenue)}</td>
                    <td className="py-2.5 px-2 text-right text-amber-500">-{fmtCurrency(pnl.totals.discounts)}</td>
                    <td className="py-2.5 px-2 text-right text-rose-500">-{fmtCurrency(pnl.totals.refunds)}</td>
                    <td className="py-2.5 px-2 text-right">{fmtCurrency(pnl.totals.net_revenue)}</td>
                    <td className="py-2.5 px-2 text-right">{fmtCurrency(pnl.totals.cogs)}</td>
                    <td className="py-2.5 px-2 text-right">
                      {fmtCurrency(pnl.totals.shipping_cost + pnl.totals.handling_cost)}
                    </td>
                    <td className="py-2.5 px-2 text-right">{fmtCurrency(pnl.totals.payment_fees)}</td>
                    <td className="py-2.5 px-2 text-right">{fmtCurrency(pnl.totals.ad_spend)}</td>
                    <td
                      className={`py-2.5 px-2 text-right ${
                        pnl.totals.contribution_margin >= 0
                          ? 'text-emerald-600 dark:text-emerald-400'
                          : 'text-rose-500'
                      }`}
                    >
                      {fmtCurrency(pnl.totals.contribution_margin)}
                    </td>
                    <td className="py-2.5 pl-2 text-right">{fmtPercent(pnl.totals.contribution_margin_pct)}</td>
                  </tr>
                  {[...pnl.rows].reverse().map((row) => (
                    <tr key={row.period} className="hover:bg-obsidian-elevated/40">
                      <td className="py-2 pr-3 text-left text-obsidian-text">{row.period}</td>
                      <td className="py-2 px-2 text-right">{fmtNumber(row.orders)}</td>
                      <td className="py-2 px-2 text-right">{fmtCurrency(row.gross_revenue)}</td>
                      <td className="py-2 px-2 text-right text-obsidian-muted">{fmtCurrency(row.discounts)}</td>
                      <td className="py-2 px-2 text-right text-obsidian-muted">{fmtCurrency(row.refunds)}</td>
                      <td className="py-2 px-2 text-right text-obsidian-text">{fmtCurrency(row.net_revenue)}</td>
                      <td className="py-2 px-2 text-right">{fmtCurrency(row.cogs)}</td>
                      <td className="py-2 px-2 text-right">{fmtCurrency(row.shipping_cost + row.handling_cost)}</td>
                      <td className="py-2 px-2 text-right">{fmtCurrency(row.payment_fees)}</td>
                      <td className="py-2 px-2 text-right">{fmtCurrency(row.ad_spend)}</td>
                      <td
                        className={`py-2 px-2 text-right font-medium ${
                          row.contribution_margin >= 0 ? 'text-emerald-600 dark:text-emerald-400' : 'text-rose-500'
                        }`}
                      >
                        {fmtCurrency(row.contribution_margin)}
                      </td>
                      <td className="py-2 pl-2 text-right">{fmtPercent(row.contribution_margin_pct)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          {/* Editable Cost Settings */}
          {costForm && (
            <form onSubmit={handleSaveCostSettings} className="card p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-obsidian-text">Variable Order Cost Settings</h2>
                  <p className="text-xs text-obsidian-muted">
                    Applied dynamically across P&amp;L, gross-margin LTV, and CAC payback calculations.
                  </p>
                </div>
                <button type="submit" disabled={costSaving} className="btn-primary text-xs inline-flex items-center gap-1.5">
                  <Save className="w-3.5 h-3.5" />
                  {costSaving ? 'Saving...' : 'Save Cost Settings'}
                </button>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
                <div>
                  <label className="block text-[11px] text-obsidian-muted mb-1">Shipping Cost / Order ($)</label>
                  <input
                    type="number"
                    step="0.05"
                    min="0"
                    max="200"
                    value={costForm.shipping_cost_per_order}
                    onChange={(e) => setCostForm({ ...costForm, shipping_cost_per_order: Number(e.target.value) })}
                    className="input-field w-full text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-obsidian-muted mb-1">Pick &amp; Pack / Order ($)</label>
                  <input
                    type="number"
                    step="0.05"
                    min="0"
                    max="100"
                    value={costForm.handling_cost_per_order}
                    onChange={(e) => setCostForm({ ...costForm, handling_cost_per_order: Number(e.target.value) })}
                    className="input-field w-full text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-obsidian-muted mb-1">Payment Fee % (e.g. 0.029)</label>
                  <input
                    type="number"
                    step="0.001"
                    min="0"
                    max="0.25"
                    value={costForm.payment_fee_pct}
                    onChange={(e) => setCostForm({ ...costForm, payment_fee_pct: Number(e.target.value) })}
                    className="input-field w-full text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-obsidian-muted mb-1">Payment Fixed Fee ($)</label>
                  <input
                    type="number"
                    step="0.05"
                    min="0"
                    max="10"
                    value={costForm.payment_fee_fixed}
                    onChange={(e) => setCostForm({ ...costForm, payment_fee_fixed: Number(e.target.value) })}
                    className="input-field w-full text-xs font-mono"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-obsidian-muted mb-1">Fallback COGS % (0–0.99)</label>
                  <input
                    type="number"
                    step="0.01"
                    min="0"
                    max="0.99"
                    value={costForm.default_cogs_pct}
                    onChange={(e) => setCostForm({ ...costForm, default_cogs_pct: Number(e.target.value) })}
                    className="input-field w-full text-xs font-mono"
                  />
                </div>
              </div>
              {costErr && <div className="text-xs text-rose-500">{costErr}</div>}
              {costMsg && <div className="text-xs text-emerald-600 dark:text-emerald-400">{costMsg}</div>}
            </form>
          )}

          {/* Editable SKU COGS Table */}
          <div className="card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-obsidian-text">Editable COGS per SKU</h2>
                <p className="text-xs text-obsidian-muted">
                  Override landed unit cost for every SKU. Changes immediately flow into P&amp;L and gross-margin LTV.
                </p>
              </div>
              <CsvExportButton href="/api/sku-costs?format=csv" label="Export SKU COGS CSV" />
            </div>

            <form onSubmit={handleSaveSku} className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
              <div>
                <label className="block text-[11px] text-obsidian-muted mb-1">SKU</label>
                <input
                  type="text"
                  value={skuCode}
                  onChange={(e) => setSkuCode(e.target.value)}
                  disabled={Boolean(editingSku)}
                  placeholder="SOL-NEW-01"
                  required
                  className="input-field w-full text-xs font-mono disabled:opacity-60"
                />
              </div>
              <div className="lg:col-span-2">
                <label className="block text-[11px] text-obsidian-muted mb-1">Product Name</label>
                <input
                  type="text"
                  value={skuName}
                  onChange={(e) => setSkuName(e.target.value)}
                  placeholder="Product title"
                  required
                  className="input-field w-full text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] text-obsidian-muted mb-1">Unit Price ($)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={skuPrice}
                  onChange={(e) => setSkuPrice(e.target.value)}
                  placeholder="48.00"
                  className="input-field w-full text-xs font-mono"
                />
              </div>
              <div>
                <label className="block text-[11px] text-obsidian-muted mb-1">Unit COGS ($)</label>
                <input
                  type="number"
                  step="0.01"
                  min="0"
                  value={skuCogs}
                  onChange={(e) => setSkuCogs(e.target.value)}
                  placeholder="11.50"
                  required
                  className="input-field w-full text-xs font-mono"
                />
              </div>
              <div className="flex items-center gap-2">
                <button type="submit" disabled={skuSaving} className="btn-primary text-xs flex-1 inline-flex items-center justify-center gap-1">
                  <Plus className="w-3.5 h-3.5" />
                  {editingSku ? 'Update' : 'Save SKU'}
                </button>
                {editingSku && (
                  <button type="button" onClick={resetSkuForm} className="btn-secondary p-2" title="Cancel edit">
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
            </form>

            {skuErr && <div className="text-xs text-rose-500">{skuErr}</div>}
            {skuMsg && <div className="text-xs text-emerald-600 dark:text-emerald-400">{skuMsg}</div>}

            {skuItems.length === 0 ? (
              <EmptyState title="No SKUs recorded" description="Add a SKU cost above or import orders." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                      <th className="py-2 pr-3 font-medium">SKU</th>
                      <th className="py-2 px-2 font-medium">Product</th>
                      <th className="py-2 px-2 font-medium text-right">Avg Price</th>
                      <th className="py-2 px-2 font-medium text-right">Unit COGS</th>
                      <th className="py-2 px-2 font-medium text-right">Gross Margin</th>
                      <th className="py-2 px-2 font-medium text-right">Units Sold</th>
                      <th className="py-2 px-2 font-medium text-right">Revenue</th>
                      <th className="py-2 pl-2 font-medium text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-obsidian-border">
                    {skuItems.map((item) => (
                      <tr key={item.sku} className="hover:bg-obsidian-elevated/40">
                        <td className="py-2.5 pr-3 font-mono font-medium text-obsidian-text">{item.sku}</td>
                        <td className="py-2.5 px-2 text-obsidian-text">
                          {item.product_name}
                          {!item.has_custom_cogs && (
                            <span className="ml-2 text-[10px] px-1.5 py-0.5 rounded bg-obsidian-elevated text-obsidian-muted border border-obsidian-border">
                              default %
                            </span>
                          )}
                        </td>
                        <td className="py-2.5 px-2 text-right font-mono">{fmtCurrencyExact(item.unit_price)}</td>
                        <td className="py-2.5 px-2 text-right font-mono font-semibold text-obsidian-text">
                          {fmtCurrencyExact(item.cogs)}
                        </td>
                        <td className="py-2.5 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                          {fmtPercent(item.gross_margin_pct)}
                        </td>
                        <td className="py-2.5 px-2 text-right font-mono text-obsidian-muted">{fmtNumber(item.units_sold)}</td>
                        <td className="py-2.5 px-2 text-right font-mono">{fmtCurrency(item.total_revenue)}</td>
                        <td className="py-2.5 pl-2 text-right">
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => startEditSku(item)}
                              className="p-1 rounded hover:bg-obsidian-elevated text-obsidian-muted hover:text-obsidian-text"
                              aria-label={`Edit COGS for ${item.sku}`}
                            >
                              <Pencil className="w-3.5 h-3.5" />
                            </button>
                            {item.has_custom_cogs && (
                              <button
                                type="button"
                                onClick={() => void handleDeleteSku(item.sku)}
                                className="p-1 rounded hover:bg-rose-500/15 text-obsidian-muted hover:text-rose-500"
                                aria-label={`Delete custom COGS for ${item.sku}`}
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            )}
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
