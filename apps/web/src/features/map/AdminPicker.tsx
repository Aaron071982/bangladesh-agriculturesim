"use client";

import type { KeyboardEvent } from "react";

import type { AdminUnit } from "@/lib/api/schemas";

const LEVEL_LABEL: Record<string, string> = {
  division: "Divisions",
  district: "Districts",
  upazila: "ADM3 units",
};

export function AdminPicker({
  units,
  selectedCode,
  onSelect,
  labelledBy,
  valueText,
}: {
  units: AdminUnit[];
  selectedCode: string | null;
  onSelect: (code: string) => void;
  labelledBy?: string;
  /** Text of the mapped value, so that it can be read without the colours. */
  valueText?: (code: string) => string;
}) {
  if (units.length === 0) {
    return <p className="text-sm text-slate-600">No administrative units are available to list.</p>;
  }
  const level = units[0]?.level ?? "district";
  const onListKeyDown = (event: KeyboardEvent<HTMLUListElement>) => {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp" && event.key !== "Home" && event.key !== "End") {
      return;
    }
    const options = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('[role="option"]')];
    if (options.length === 0) return;
    const index = options.findIndex((option) => option === document.activeElement);
    event.preventDefault();
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? options.length - 1
          : event.key === "ArrowDown"
            ? Math.min(index < 0 ? 0 : index + 1, options.length - 1)
            : Math.max(index < 0 ? 0 : index - 1, 0);
    options[next]?.focus();
  };
  return (
    <ul
      role="listbox"
      aria-labelledby={labelledBy}
      aria-label={LEVEL_LABEL[level] ?? "Administrative units"}
      className="max-h-72 overflow-auto rounded-md border border-slate-200"
      onKeyDown={onListKeyDown}
    >
      {units.map((unit) => {
        const selected = unit.code === selectedCode;
        return (
          <li key={unit.code} role="presentation">
            <button
              type="button"
              role="option"
              aria-selected={selected}
              onClick={() => onSelect(unit.code)}
              className={`flex w-full items-start justify-between gap-2 px-3 py-2 text-left text-sm ${
                selected ? "bg-brand-50 font-semibold text-brand-900" : "text-slate-800 hover:bg-slate-50"
              }`}
            >
              <span>
                {unit.name_en}
                <span className="mt-0.5 block font-mono text-xs font-normal text-slate-600">{unit.code}</span>
              </span>
              <span className="text-right text-xs font-normal text-slate-600">
                {unit.parent?.name_en}
                {valueText && <span className="mt-0.5 block tabular-nums text-slate-900">{valueText(unit.code)}</span>}
              </span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}
