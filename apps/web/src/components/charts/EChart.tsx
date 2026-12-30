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
    const styledOption: echarts.EChartsCoreOption = {
      backgroundColor: "transparent",
      animationDuration: 520,
      animationEasing: "cubicOut",
      textStyle: {
        fontFamily: "var(--font-ui), Plus Jakarta Sans, sans-serif",
        color: "#16211b",
      },
      ...option,
    };
    chartRef.current?.setOption(styledOption, { notMerge: true });
  }, [option]);

  return (
    <section
      data-testid={testId}
      className="bd-card flex flex-col rounded-xl p-5"
    >
      <div className="mb-3 flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-display text-base font-semibold text-ink">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-ink-muted">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="rounded-md bg-surface-inset px-2 py-0.5 font-mono text-[11px] font-medium text-ink ring-1 ring-inset ring-border-warm">
            Unit: {unit}
          </span>
          {natures.map((n) => (
            <DataNatureBadge key={n} nature={n} />
          ))}
        </div>
      </div>

      <div
        ref={containerRef}
        role="img"
        aria-label={`${title} (${unit})`}
        className={`w-full ${heightClass}`}
      />

      <footer className="mt-3 border-t border-border-subtle pt-2.5 text-[11px] text-ink-muted">
        <p>
          <span className="font-semibold text-ink">Source:</span> {citation}
        </p>
        {note && <p className="mt-0.5 text-gold-800">{note}</p>}
      </footer>
    </section>
  );
}
