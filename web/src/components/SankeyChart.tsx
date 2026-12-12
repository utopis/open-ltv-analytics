import { useState } from 'react';
import type { ProductJourneyResponse } from '../types';

const PALETTE = [
  '#10b981',
  '#38bdf8',
  '#a78bfa',
  '#f59e0b',
  '#fb7185',
  '#34d399',
  '#60a5fa',
  '#c084fc',
];

interface SankeyChartProps {
  sankey: ProductJourneyResponse['sankey'];
}

export function SankeyChart({ sankey }: SankeyChartProps) {
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);

  if (!sankey.nodes.length || !sankey.links.length) {
    return null;
  }

  const width = 920;
  const leftNodes = sankey.nodes
    .map((n, idx) => ({ ...n, idx }))
    .filter((n) => n.side === 'source');
  const rightNodes = sankey.nodes
    .map((n, idx) => ({ ...n, idx }))
    .filter((n) => n.side === 'target');

  const leftTotals = new Map<number, number>();
  const rightTotals = new Map<number, number>();
  for (const link of sankey.links) {
    leftTotals.set(link.source, (leftTotals.get(link.source) ?? 0) + link.value);
    rightTotals.set(link.target, (rightTotals.get(link.target) ?? 0) + link.value);
  }

  const totalFlow = Math.max(
    1,
    Array.from(leftTotals.values()).reduce((a, b) => a + b, 0)
  );

  const nodePad = 14;
  const maxSideCount = Math.max(leftNodes.length, rightNodes.length, 1);
  const height = Math.max(360, maxSideCount * 48 + 40);
  const topPad = 24;
  const usableHeight = height - topPad * 2;
  const leftX = 215;
  const rightX = width - 230;
  const barWidth = 14;

  const computeLayout = (
    nodes: Array<{ idx: number; name: string }>,
    totals: Map<number, number>
  ) => {
    const gapTotal = Math.max(0, nodes.length - 1) * nodePad;
    const scale = (usableHeight - gapTotal) / totalFlow;
    let y = topPad;
    const map = new Map<number, { y: number; h: number; label: string; total: number; color: string }>();
    nodes.forEach((n, i) => {
      const val = totals.get(n.idx) ?? 0;
      const h = Math.max(12, val * scale);
      const cleanLabel = n.name.replace(/^(1st|2nd):\s*/, '');
      map.set(n.idx, {
        y,
        h,
        label: cleanLabel,
        total: val,
        color: PALETTE[i % PALETTE.length],
      });
      y += h + nodePad;
    });
    return { map, scale };
  };

  const leftLayout = computeLayout(leftNodes, leftTotals);
  const rightLayout = computeLayout(rightNodes, rightTotals);

  const srcOffsets = new Map<number, number>();
  const tgtOffsets = new Map<number, number>();

  const ribbons = sankey.links.map((link, i) => {
    const s = leftLayout.map.get(link.source);
    const t = rightLayout.map.get(link.target);
    if (!s || !t) return null;

    const sOff = srcOffsets.get(link.source) ?? 0;
    const tOff = tgtOffsets.get(link.target) ?? 0;

    const sH = Math.max(2, (link.value / Math.max(s.total, 1)) * s.h);
    const tH = Math.max(2, (link.value / Math.max(t.total, 1)) * t.h);

    srcOffsets.set(link.source, sOff + sH);
    tgtOffsets.set(link.target, tOff + tH);

    const x0 = leftX + barWidth;
    const x1 = rightX;
    const xm = (x0 + x1) / 2;

    const sy0 = s.y + sOff;
    const sy1 = sy0 + sH;
    const ty0 = t.y + tOff;
    const ty1 = ty0 + tH;

    const path = `M ${x0} ${sy0} C ${xm} ${sy0}, ${xm} ${ty0}, ${x1} ${ty0} L ${x1} ${ty1} C ${xm} ${ty1}, ${xm} ${sy1}, ${x0} ${sy1} Z`;

    return {
      idx: i,
      path,
      color: s.color,
      link,
    };
  });

  const activeLink = hoveredIdx !== null ? sankey.links[hoveredIdx] : null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-obsidian-muted min-h-[24px]">
        <div className="flex items-center gap-4">
          <span className="font-semibold text-obsidian-text">1st Order Primary Product</span>
          <span>→</span>
          <span className="font-semibold text-obsidian-text">2nd Order Primary Product</span>
        </div>
        {activeLink ? (
          <div className="font-mono text-emerald-600 dark:text-emerald-400">
            {activeLink.source_label} → {activeLink.target_label}: {activeLink.value} customers (
            {activeLink.transition_pct.toFixed(1)}%, avg {activeLink.avg_days_between.toFixed(0)}d)
          </div>
        ) : (
          <span>Hover any ribbon to inspect transition volume &amp; days between orders</span>
        )}
      </div>

      <div className="w-full overflow-x-auto">
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="w-full min-w-[640px] h-auto select-none"
          role="img"
          aria-label="First-order to second-order product journey Sankey diagram"
        >
          {/* Flow Ribbons */}
          {ribbons.map((r) => {
            if (!r) return null;
            const isHovered = hoveredIdx === r.idx;
            const dimmed = hoveredIdx !== null && !isHovered;
            return (
              <path
                key={r.idx}
                d={r.path}
                fill={r.color}
                fillOpacity={isHovered ? 0.65 : dimmed ? 0.1 : 0.3}
                stroke={isHovered ? r.color : 'none'}
                strokeWidth={isHovered ? 1 : 0}
                className="transition-all duration-150 cursor-pointer"
                onMouseEnter={() => setHoveredIdx(r.idx)}
                onMouseLeave={() => setHoveredIdx(null)}
              />
            );
          })}

          {/* Left Source Nodes */}
          {leftNodes.map((n) => {
            const box = leftLayout.map.get(n.idx);
            if (!box) return null;
            const label = box.label.length > 26 ? `${box.label.slice(0, 25)}…` : box.label;
            return (
              <g key={`l-${n.idx}`}>
                <rect x={leftX} y={box.y} width={barWidth} height={box.h} rx={3} fill={box.color} />
                <text
                  x={leftX - 8}
                  y={box.y + box.h / 2}
                  textAnchor="end"
                  dominantBaseline="middle"
                  fill="var(--text-primary)"
                  fontSize="11.5"
                  fontWeight="500"
                >
                  {label}
                </text>
                <text
                  x={leftX - 8}
                  y={box.y + box.h / 2 + 13}
                  textAnchor="end"
                  dominantBaseline="middle"
                  fill="var(--text-muted)"
                  fontSize="10"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {box.total} buyers
                </text>
              </g>
            );
          })}

          {/* Right Target Nodes */}
          {rightNodes.map((n) => {
            const box = rightLayout.map.get(n.idx);
            if (!box) return null;
            const label = box.label.length > 26 ? `${box.label.slice(0, 25)}…` : box.label;
            return (
              <g key={`r-${n.idx}`}>
                <rect x={rightX} y={box.y} width={barWidth} height={box.h} rx={3} fill={box.color} />
                <text
                  x={rightX + barWidth + 8}
                  y={box.y + box.h / 2}
                  textAnchor="start"
                  dominantBaseline="middle"
                  fill="var(--text-primary)"
                  fontSize="11.5"
                  fontWeight="500"
                >
                  {label}
                </text>
                <text
                  x={rightX + barWidth + 8}
                  y={box.y + box.h / 2 + 13}
                  textAnchor="start"
                  dominantBaseline="middle"
                  fill="var(--text-muted)"
                  fontSize="10"
                  fontFamily="JetBrains Mono, monospace"
                >
                  {box.total} orders
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
