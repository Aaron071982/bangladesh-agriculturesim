"use client";

import { useEffect, useRef } from "react";
import * as echarts from "echarts";

import { DataNatureBadge } from "@/components/ui/Badges";
import type { DataNature } from "@/lib/api/schemas";

export interface ProvenanceChartProps {
  title: string;
  subtitle?: string;
  unit: string;
  natures: DataNature[];
  citation: string;
  note?: string;
  option: echarts.EChartsCoreOption;
  heightClass?: string;
  testId?: string;
}

/** The bare chart. `label` describes it to screen readers; give the values as text elsewhere. */
export function ChartCanvas({
  option,
  label,
  className,
}: {
  option: echarts.EChartsCoreOption;
  label: string;
  className: string;
}) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const instance = echarts.init(el, undefined, { renderer: "svg" });
    chartRef.current = instance;

    const ro =
      typeof ResizeObserver !== "undefined"
        ? new ResizeObserver(() => {
            instance.resize();
          })
        : null;
    ro?.observe(el);

    return () => {
      ro?.disconnect();
      instance.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    chartRef.current?.setOption(option, { notMerge: true });
  }, [option]);

  return <div ref={containerRef} role="img" aria-label={label} className={`w-full ${className}`} />;
}

export function ProvenanceChart({
  title,
  subtitle,
  unit,
  natures,
  citation,
  note,
  option,
  heightClass = "h-72",
  testId,
}: ProvenanceChartProps) {
  return (
    <section
      data-testid={testId}
      className="flex flex-col rounded-lg border border-slate-200 bg-white p-4 shadow-sm"
    >
      <div className="mb-2 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
          {subtitle && <p className="text-xs text-slate-600">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] font-medium text-slate-800 ring-1 ring-inset ring-slate-300">
            Unit: {unit}
          </span>
          {natures.map((n) => (
            <DataNatureBadge key={n} nature={n} />
          ))}
        </div>
      </div>

      <ChartCanvas option={option} label={`${title} (${unit})`} className={heightClass} />

      <footer className="mt-2 border-t border-slate-100 pt-2 text-[11px] text-slate-600">
        <p>
          <span className="font-semibold text-slate-700">Source:</span> {citation}
        </p>
        {note && <p className="mt-0.5 text-amber-800">{note}</p>}
      </footer>
    </section>
  );
}
