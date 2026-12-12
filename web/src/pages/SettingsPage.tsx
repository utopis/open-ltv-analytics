import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, KeyRound, Save, ShieldCheck } from 'lucide-react';
import { api } from '../api';
import { ErrorBanner, LoadingState } from '../components/StateViews';
import type { SettingsResponse } from '../types';

export function SettingsPage({ onSettingsSaved }: { onSettingsSaved: () => void }) {
  const [data, setData] = useState<SettingsResponse | null>(null);
  const [formValues, setFormValues] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveMsg, setSaveMsg] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.settings();
      setData(res);
      const init: Record<string, string> = {};
      for (const s of res.settings) {
        init[s.key] = s.secret ? '' : s.masked_value;
      }
      setFormValues(init);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load settings.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!data) return;
    setSaving(true);
    setSaveErr(null);
    setSaveMsg(null);
    try {
      const payload: Record<string, string> = {};
      for (const s of data.settings) {
        const val = (formValues[s.key] ?? '').trim();
        // Only send secret fields when user actually typed a new value
        if (s.secret) {
          if (val !== '') payload[s.key] = val;
        } else {
          payload[s.key] = val;
        }
      }
      const res = await api.saveSettings(payload);
      setData({
        settings: res.settings,
        integrations: res.integrations,
        cost_settings: data.cost_settings,
        live_keys_configured: res.live_keys_configured,
      });
      const cleared: Record<string, string> = {};
      for (const s of res.settings) {
        cleared[s.key] = s.secret ? '' : s.masked_value;
      }
      setFormValues(cleared);
      setSaveMsg(`Saved ${res.count} setting(s) locally to .env. Secret keys are stored masked and never echoed back.`);
      onSettingsSaved();
    } catch (err) {
      setSaveErr(err instanceof Error ? err.message : 'Failed to save settings.');
    } finally {
      setSaving(false);
    }
  };

  if (loading) return <LoadingState label="Loading configuration and integration status..." />;
  if (error) return <ErrorBanner message={error} onRetry={() => void load()} />;
  if (!data) return null;

  const groups = [
    { id: 'general', title: 'Store Identity' },
    { id: 'shopify', title: 'Shopify Admin API (Live Orders)' },
    { id: 'ad_platforms', title: 'Optional Ad Platform Credentials' },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl sm:text-2xl font-semibold tracking-tight text-obsidian-text">Settings &amp; Integrations</h1>
        <p className="text-xs sm:text-sm text-obsidian-muted mt-1">
          Keys are validated, written locally to <code className="font-mono">.env</code>, and always masked on read.
        </p>
      </div>

      {saveMsg && (
        <div className="card p-3.5 border-emerald-500/40 bg-emerald-500/10 text-xs text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{saveMsg}</span>
        </div>
      )}
      {saveErr && <ErrorBanner message={saveErr} />}

      {/* Integration Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {data.integrations.map((item) => {
          const isReady = item.configured;
          return (
            <div key={item.id} className="card p-4 space-y-2 flex flex-col justify-between">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-obsidian-muted uppercase tracking-wide">
                    {item.category}
                  </span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      isReady
                        ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400 border border-emerald-500/30'
                        : 'bg-obsidian-elevated text-obsidian-muted border border-obsidian-border'
                    }`}
                  >
                    {item.status.replace('_', ' ')}
                  </span>
                </div>
                <h3 className="text-sm font-semibold text-obsidian-text">{item.name}</h3>
                <p className="text-xs text-obsidian-muted leading-relaxed">{item.detail}</p>
              </div>
              <div className="text-[11px] text-obsidian-muted/80 pt-2 border-t border-obsidian-border">
                {item.docs_hint}
              </div>
            </div>
          );
        })}
      </div>

      {/* Masked .env Credentials Form */}
      <form onSubmit={handleSave} className="card p-5 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-obsidian-border pb-4">
          <div className="flex items-center gap-2.5">
            <ShieldCheck className="w-5 h-5 text-emerald-500 shrink-0" />
            <div>
              <h2 className="text-sm font-semibold text-obsidian-text">Local Environment Configuration (.env)</h2>
              <p className="text-xs text-obsidian-muted">
                Leave secret fields blank to preserve existing values. Newline and control characters are rejected.
              </p>
            </div>
          </div>
          <button type="submit" disabled={saving} className="btn-primary text-xs inline-flex items-center gap-1.5">
            <Save className="w-3.5 h-3.5" />
            {saving ? 'Saving...' : 'Save Settings'}
          </button>
        </div>

        {groups.map((grp) => {
          const rows = data.settings.filter((s) => s.group === grp.id);
          return (
            <div key={grp.id} className="space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-obsidian-muted flex items-center gap-1.5">
                <KeyRound className="w-3.5 h-3.5 text-emerald-500" />
                {grp.title}
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {rows.map((row) => (
                  <div key={row.key} className="space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor={`set-${row.key}`} className="text-xs font-medium text-obsidian-text">
                        {row.label}
                      </label>
                      {row.configured && row.secret && (
                        <span className="text-[10px] font-mono text-emerald-600 dark:text-emerald-400">
                          Saved: {row.masked_value}
                        </span>
                      )}
                    </div>
                    <input
                      id={`set-${row.key}`}
                      type={row.secret ? 'password' : 'text'}
                      autoComplete="off"
                      value={formValues[row.key] ?? ''}
                      onChange={(e) => setFormValues((prev) => ({ ...prev, [row.key]: e.target.value }))}
                      placeholder={row.secret && row.configured ? 'Leave blank to keep saved secret' : row.placeholder}
                      className="input-field w-full text-xs font-mono"
                    />
                    <p className="text-[11px] text-obsidian-muted">{row.help}</p>
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </form>
    </div>
  );
}
