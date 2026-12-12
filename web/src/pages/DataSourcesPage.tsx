import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, CloudDownload, Database, Download, RotateCcw, Upload } from 'lucide-react';
import { api } from '../api';
import type { RoutePath } from '../components/Sidebar';
import { ErrorBanner, LoadingState } from '../components/StateViews';
import type { HealthResponse } from '../types';
import { fmtNumber } from '../utils/format';

interface DataSourcesPageProps {
  onDataChanged: () => void;
  onNavigate: (r: RoutePath) => void;
}

export function DataSourcesPage({ onDataChanged, onNavigate }: DataSourcesPageProps) {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvMode, setCsvMode] = useState<'replace' | 'append'>('replace');
  const [uploading, setUploading] = useState(false);

  const [syncMode, setSyncMode] = useState<'replace' | 'append'>('replace');
  const [syncing, setSyncing] = useState(false);
  const [resetting, setResetting] = useState(false);

  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const h = await api.health();
      setHealth(h);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to inspect data source status.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) {
      setActionErr('Choose a Shopify Orders CSV file first.');
      return;
    }
    setUploading(true);
    setActionErr(null);
    setStatusMsg(null);
    try {
      const res = await api.uploadShopifyCsv(csvFile, csvMode);
      setStatusMsg(
        `Imported ${fmtNumber(res.orders_imported)} orders (${fmtNumber(res.customers_imported)} customers, ${fmtNumber(res.line_items_imported)} line items) via CSV (${res.mode}).`
      );
      setCsvFile(null);
      await load();
      onDataChanged();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : 'CSV import failed.');
    } finally {
      setUploading(false);
    }
  };

  const handleShopifySync = async () => {
    setSyncing(true);
    setActionErr(null);
    setStatusMsg(null);
    try {
      const res = await api.syncShopify(syncMode, 10);
      setStatusMsg(
        `Synced ${fmtNumber(res.orders_imported)} Shopify orders (${fmtNumber(res.customers_imported)} customers) across ${res.pages_fetched} page(s).`
      );
      await load();
      onDataChanged();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : 'Shopify Admin API sync failed.');
    } finally {
      setSyncing(false);
    }
  };

  const handleResetDemo = async () => {
    setResetting(true);
    setActionErr(null);
    setStatusMsg(null);
    try {
      const res = await api.resetDemo();
      setStatusMsg(
        `Reset deterministic demo store: ${fmtNumber(res.customers)} customers and ${fmtNumber(res.orders)} orders.`
      );
      await load();
      onDataChanged();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : 'Demo reset failed.');
    } finally {
      setResetting(false);
    }
  };

  if (loading) return <LoadingState label="Checking local DuckDB warehouse..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">Data Sources &amp; Sync</h1>
        <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
          Run on the deterministic demo store, upload a Shopify Orders CSV export, or pull live orders via Shopify Admin API.
        </p>
      </div>

      {statusMsg && (
        <div className="card p-3.5 border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}
      {actionErr && <ErrorBanner message={actionErr} />}

      {/* Current Warehouse Banner */}
      {health && (
        <div className="card p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-lg bg-emerald-500/15 border border-emerald-500/35 flex items-center justify-center text-emerald-500">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <div className="text-sm font-semibold text-obsidian-text flex items-center gap-2">
                <span>Active DuckDB Dataset: {health.brand_name}</span>
                <span className="px-2 py-0.5 rounded-full text-[10px] font-mono uppercase bg-obsidian-elevated border border-obsidian-border text-obsidian-muted">
                  source: {health.data_source}
                </span>
              </div>
              <div className="text-xs text-obsidian-muted mt-0.5">
                {fmtNumber(health.customer_count)} customers · {fmtNumber(health.order_count)} orders ·{' '}
                {health.min_date ?? '—'} to {health.max_date ?? '—'}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={() => void handleResetDemo()}
            disabled={resetting}
            className="btn-secondary text-xs inline-flex items-center gap-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            {resetting ? 'Resetting...' : 'Reset Deterministic Demo Store'}
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Shopify Orders CSV Upload */}
        <form onSubmit={handleUpload} className="card p-5 space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-obsidian-text flex items-center gap-2">
                <Upload className="w-4 h-4 text-emerald-500" />
                Upload Shopify Orders CSV Export
              </h2>
              <p className="text-xs text-obsidian-muted mt-1">
                Accepts native Shopify Admin → Orders → Export CSV files (multi-line orders, discounts, refunds, tags, SKUs).
              </p>
            </div>
            <a
              href="/api/data/template"
              download
              className="btn-secondary text-xs py-1.5 px-2.5 inline-flex items-center gap-1 shrink-0"
            >
              <Download className="w-3.5 h-3.5" />
              Template
            </a>
          </div>

          <div className="space-y-3">
            <input
              type="file"
              accept=".csv,text/csv"
              onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
              className="block w-full text-xs text-obsidian-muted file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border file:border-obsidian-border file:bg-obsidian-elevated file:text-obsidian-text hover:file:border-emerald-500/50"
            />
            <div className="flex flex-wrap items-center gap-4 text-xs">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="csvMode"
                  checked={csvMode === 'replace'}
                  onChange={() => setCsvMode('replace')}
                />
                <span>Replace existing orders</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="csvMode"
                  checked={csvMode === 'append'}
                  onChange={() => setCsvMode('append')}
                />
                <span>Append / upsert orders</span>
              </label>
            </div>
          </div>

          <button type="submit" disabled={uploading || !csvFile} className="btn-primary text-xs">
            {uploading ? 'Importing CSV...' : 'Import Orders CSV'}
          </button>
        </form>

        {/* Live Shopify Admin API Sync */}
        <div className="card p-5 space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-obsidian-text flex items-center gap-2">
              <CloudDownload className="w-4 h-4 text-emerald-500" />
              Live Shopify Admin API Sync
            </h2>
            <p className="text-xs text-obsidian-muted mt-1">
              Pull historical orders, refunds, line items, and selling-plan subscription flags directly from your Shopify store.
            </p>
          </div>

          <div className="rounded-lg border border-obsidian-border bg-obsidian-elevated/60 p-3 text-xs space-y-1">
            <div className="flex items-center justify-between">
              <span className="text-obsidian-muted">Connection status</span>
              <span
                className={`font-semibold ${
                  health?.live_keys_configured ? 'text-emerald-600 dark:text-emerald-400' : 'text-amber-600 dark:text-amber-400'
                }`}
              >
                {health?.live_keys_configured ? 'Credentials Configured' : 'Not Configured (Demo Mode)'}
              </span>
            </div>
            <p className="text-[11px] text-obsidian-muted">
              Set <code className="font-mono">SHOPIFY_STORE_DOMAIN</code> and{' '}
              <code className="font-mono">SHOPIFY_ACCESS_TOKEN</code> in Settings to enable live sync.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-4 text-xs">
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="radio"
                name="syncMode"
                checked={syncMode === 'replace'}
                onChange={() => setSyncMode('replace')}
              />
              <span>Replace local orders</span>
            </label>
            <label className="inline-flex items-center gap-1.5 cursor-pointer">
              <input
                type="radio"
                name="syncMode"
                checked={syncMode === 'append'}
                onChange={() => setSyncMode('append')}
              />
              <span>Append / upsert</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void handleShopifySync()}
              disabled={syncing}
              className="btn-primary text-xs"
            >
              {syncing ? 'Syncing Shopify...' : 'Sync Shopify Orders Now'}
            </button>
            <button type="button" onClick={() => onNavigate('/settings')} className="btn-secondary text-xs">
              Configure API Keys
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
