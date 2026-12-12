import { Download } from 'lucide-react';

interface CsvExportButtonProps {
  href: string;
  label?: string;
}

export function CsvExportButton({ href, label = 'Export CSV' }: CsvExportButtonProps) {
  return (
    <a
      href={href}
      download
      className="btn-secondary inline-flex items-center gap-1.5 text-xs py-1.5 px-3 shrink-0"
    >
      <Download className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
      <span>{label}</span>
    </a>
  );
}
