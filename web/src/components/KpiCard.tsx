import type { ReactNode } from 'react';

interface KpiCardProps {
  label: string;
  value: string;
  sublabel?: string;
  accent?: 'default' | 'emerald' | 'amber' | 'rose';
  icon?: ReactNode;
}

export function KpiCard({ label, value, sublabel, accent = 'default', icon }: KpiCardProps) {
  const valueTone =
    accent === 'emerald'
      ? 'text-emerald-600 dark:text-emerald-400'
      : accent === 'amber'
        ? 'text-amber-600 dark:text-amber-400'
        : accent === 'rose'
          ? 'text-rose-600 dark:text-rose-400'
          : 'text-obsidian-text';

  return (
    <div className="card p-4 flex flex-col justify-between gap-2 min-w-0">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-obsidian-muted truncate">{label}</span>
        {icon && <span className="text-obsidian-muted shrink-0">{icon}</span>}
      </div>
      <div className={`text-2xl font-semibold tracking-tight font-mono truncate ${valueTone}`}>{value}</div>
      {sublabel && <div className="text-[11px] text-obsidian-muted truncate">{sublabel}</div>}
    </div>
  );
}
