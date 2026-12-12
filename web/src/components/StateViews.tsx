import { AlertTriangle, Inbox, RefreshCw } from 'lucide-react';
import type { ReactNode } from 'react';

export function LoadingState({ label = 'Loading analytics...' }: { label?: string }) {
  return (
    <div className="card p-8 flex flex-col items-center justify-center gap-3 text-center">
      <RefreshCw className="w-5 h-5 text-emerald-500 animate-spin" />
      <p className="text-sm text-obsidian-muted">{label}</p>
    </div>
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="card p-4 border-rose-500/40 bg-rose-500/10 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-start gap-2.5 text-sm text-rose-700 dark:text-rose-300">
        <AlertTriangle className="w-4 h-4 mt-0.5 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary text-xs py-1.5 px-3">
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="card p-10 flex flex-col items-center justify-center text-center gap-3">
      <div className="w-10 h-10 rounded-full bg-obsidian-elevated border border-obsidian-border flex items-center justify-center text-obsidian-muted">
        <Inbox className="w-5 h-5" />
      </div>
      <div className="space-y-1 max-w-md">
        <h3 className="text-sm font-semibold text-obsidian-text">{title}</h3>
        <p className="text-xs text-obsidian-muted leading-relaxed">{description}</p>
      </div>
      {action && <div className="mt-1">{action}</div>}
    </div>
  );
}
