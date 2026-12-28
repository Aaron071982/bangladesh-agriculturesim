"use client";

export function PrintButton({ label = "Print / Save as PDF" }: { label?: string }) {
  return (
    <button
      type="button"
      data-testid="print-pdf-button"
      onClick={() => window.print()}
      className="rounded-md bg-brand-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-800"
    >
      {label}
    </button>
  );
}
