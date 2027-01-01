"use client";

import Link from "next/link";

export function ReportActions({ code, boundaryVersion }: { code: string; boundaryVersion: string }) {
  return (
    <div className="no-print flex flex-wrap gap-2">
      <button
        type="button"
        onClick={() => window.print()}
        data-testid="print-pdf-button"
        className="rounded-md bg-brand-700 px-3 py-1.5 text-sm font-semibold text-white hover:bg-brand-800"
      >
        Print / Save as PDF
      </button>
      <a
        href={`/api/v1/reports/district/${encodeURIComponent(code)}/markdown?boundary_version=${encodeURIComponent(boundaryVersion)}`}
        download={`bdtwin-district-${code}.md`}
        data-testid="download-md-button"
        className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-semibold text-slate-800 hover:bg-slate-50"
      >
        Download Markdown (.md)
      </a>
      <Link
        href={`/crops?unit=${encodeURIComponent(code)}`}
        className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-brand-800 hover:bg-slate-50"
      >
        Open in Crop Workspace
      </Link>
    </div>
  );
}
