import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowUpDown } from 'lucide-react';
import { api } from '../api';
import { CsvExportButton } from '../components/CsvExportButton';
import { KpiCard } from '../components/KpiCard';
import { SankeyChart } from '../components/SankeyChart';
import { EmptyState, ErrorBanner, LoadingState } from '../components/StateViews';
import type { ProductJourneyResponse, ProductTransition } from '../types';
import { fmtCurrencyExact, fmtDays, fmtNumber, fmtPercent } from '../utils/format';

type SortKey = 'customers' | 'transition_pct' | 'avg_days_between' | 'avg_second_order_rev' | 'first_product';

export function JourneysPage() {
  const [data, setData] = useState<ProductJourneyResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>('customers');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('desc');
  const [search, setSearch] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.productJourney(1);
      setData(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load product journeys.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir(key === 'first_product' ? 'asc' : 'desc');
    }
  };

  const sortedRows = useMemo(() => {
    if (!data) return [];
    const q = search.trim().toLowerCase();
    const filtered = q
      ? data.transitions.filter(
          (t) =>
            t.first_product.toLowerCase().includes(q) ||
            t.second_product.toLowerCase().includes(q) ||
            t.first_sku.toLowerCase().includes(q) ||
            t.second_sku.toLowerCase().includes(q)
        )
      : data.transitions;

    return [...filtered].sort((a: ProductTransition, b: ProductTransition) => {
      const mul = sortDir === 'asc' ? 1 : -1;
      if (sortKey === 'first_product') {
        return a.first_product.localeCompare(b.first_product) * mul;
      }
      return (Number(a[sortKey]) - Number(b[sortKey])) * mul;
    });
  }, [data, search, sortKey, sortDir]);

  if (loading) return <LoadingState label="Mapping 1st-order to 2nd-order product flows..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data || data.transitions.length === 0) {
    return (
      <EmptyState
        title="No repeat product journeys found"
        description="Import orders with at least two orders per customer and SKU line items to visualize 1st → 2nd product transitions."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">
            Product Journey (1st Order → 2nd Order)
          </h1>
          <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
            Identify gateway products, same-SKU replenishment loops, and high-value cross-sell paths.
          </p>
        </div>
        <CsvExportButton href="/api/product-journey?format=csv" label="Export Journeys CSV" />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <KpiCard
          label="Repeat Journeys Analyzed"
          value={fmtNumber(data.summary.total_repeat_journeys)}
          sublabel={`${data.summary.unique_paths} unique SKU-to-SKU transitions`}
        />
        <KpiCard
          label="Cross-Sell Rate"
          value={fmtPercent(data.summary.cross_sell_pct)}
          sublabel="2nd order primary SKU differs from 1st"
          accent="emerald"
        />
        <KpiCard
          label="Same-SKU Reorder Rate"
          value={fmtPercent(data.summary.same_sku_reorder_pct)}
          sublabel="Direct replenishment of initial product"
        />
        <KpiCard
          label="Top Transition Path"
          value={data.summary.top_path ? `${fmtNumber(data.summary.top_path.customers)} buyers` : '—'}
          sublabel={
            data.summary.top_path
              ? `${data.summary.top_path.first_sku} → ${data.summary.top_path.second_sku} (${fmtPercent(data.summary.top_path.transition_pct)})`
              : ''
          }
          accent="emerald"
        />
      </div>

      {/* Sankey Diagram */}
      <div className="card p-5 space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-obsidian-text">Product Transition Sankey (Top 18 Flows)</h2>
          <p className="text-xs text-obsidian-muted">
            Ribbon width is proportional to repeat customer count moving from 1st-order primary product to 2nd-order primary product.
          </p>
        </div>
        <SankeyChart sankey={data.sankey} />
      </div>

      {/* Sortable Transitions Table */}
      <div className="card p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-semibold text-obsidian-text">All Product-to-Product Transitions</h2>
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Filter by product or SKU..."
            className="input-field text-xs w-full sm:w-64"
          />
        </div>

        {sortedRows.length === 0 ? (
          <EmptyState
            title="No matching product paths"
            description="Clear your search query to inspect all product transitions."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="border-b border-obsidian-border text-obsidian-muted text-left">
                  <th className="py-2 pr-3 font-medium">
                    <button
                      type="button"
                      onClick={() => toggleSort('first_product')}
                      className="inline-flex items-center gap-1 hover:text-obsidian-text"
                    >
                      1st Order Product <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                  <th className="py-2 px-2 font-medium">2nd Order Product</th>
                  <th className="py-2 px-2 font-medium text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort('customers')}
                      className="inline-flex items-center gap-1 hover:text-obsidian-text"
                    >
                      Customers <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                  <th className="py-2 px-2 font-medium text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort('transition_pct')}
                      className="inline-flex items-center gap-1 hover:text-obsidian-text"
                    >
                      Path % <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                  <th className="py-2 px-2 font-medium text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort('avg_days_between')}
                      className="inline-flex items-center gap-1 hover:text-obsidian-text"
                    >
                      Avg Days <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                  <th className="py-2 pl-2 font-medium text-right">
                    <button
                      type="button"
                      onClick={() => toggleSort('avg_second_order_rev')}
                      className="inline-flex items-center gap-1 hover:text-obsidian-text"
                    >
                      Avg 2nd Order Rev <ArrowUpDown className="w-3 h-3" />
                    </button>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-obsidian-border">
                {sortedRows.map((row) => (
                  <tr key={`${row.first_sku}->${row.second_sku}`} className="hover:bg-obsidian-elevated/40">
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-obsidian-text">{row.first_product}</div>
                      <div className="text-[11px] font-mono text-obsidian-muted">{row.first_sku}</div>
                    </td>
                    <td className="py-2.5 px-2">
                      <div className="font-medium text-obsidian-text">{row.second_product}</div>
                      <div className="text-[11px] font-mono text-obsidian-muted">{row.second_sku}</div>
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono font-semibold text-obsidian-text">
                      {fmtNumber(row.customers)}
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono text-emerald-600 dark:text-emerald-400">
                      {fmtPercent(row.transition_pct)}
                    </td>
                    <td className="py-2.5 px-2 text-right font-mono">{fmtDays(row.avg_days_between)}</td>
                    <td className="py-2.5 pl-2 text-right font-mono">{fmtCurrencyExact(row.avg_second_order_rev)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
