"use client";

import { useRef, useState, useSyncExternalStore } from "react";

const subscribeNoop = () => () => {};
const getClientHydrated = () => true;
const getServerHydrated = () => false;

import type { SearchHit } from "@/lib/api/schemas";

const LEVEL_LABEL: Record<string, string> = {
  division: "Division",
  district: "District",
  upazila: "Upazila / city corporation",
};

/** Stable ids — a single search control exists on the map workspace. */
const INPUT_ID = "admin-unit-search-input";
const LIST_ID = "admin-unit-search-list";

export function AdminSearch({
  query,
  onQueryChange,
  hits,
  loading,
  onSelect,
}: {
  query: string;
  onQueryChange: (value: string) => void;
  hits: SearchHit[];
  loading: boolean;
  onSelect: (code: string) => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [active, setActive] = useState(0);
  const [dismissed, setDismissed] = useState(false);
  const hydrated = useSyncExternalStore(subscribeNoop, getClientHydrated, getServerHydrated);

  const open = query.trim().length > 0 && !dismissed;
  const boundedActive = hits.length === 0 ? 0 : Math.min(active, hits.length - 1);
  // Defer activedescendant until after hydration — avoids SSR/client ARIA attribute skew.
  const activeOptionId =
    hydrated && open && hits[boundedActive] ? `${LIST_ID}-opt-${hits[boundedActive].code}` : undefined;

  const select = (code: string) => {
    onSelect(code);
    setDismissed(true);
    inputRef.current?.focus();
  };

  return (
    <div className="relative">
      <label htmlFor={INPUT_ID} className="mb-1 block text-sm font-medium text-slate-800">
        Search administrative units
      </label>
      <input
        ref={inputRef}
        id={INPUT_ID}
        // type=text avoids browser-specific type=search chrome that can skew SSR/client DOM.
        type="text"
        autoComplete="off"
        spellCheck={false}
        {...(hydrated
          ? {
              role: "combobox" as const,
              "aria-expanded": open,
              "aria-controls": LIST_ID,
              "aria-autocomplete": "list" as const,
              "aria-activedescendant": activeOptionId,
            }
          : { "aria-label": "Search administrative units" })}
        placeholder="Name, historical alias, or source code"
        value={query}
        onChange={(event) => {
          setDismissed(false);
          setActive(0);
          onQueryChange(event.target.value);
        }}
        onKeyDown={(event) => {
          if (!open) return;
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setActive((i) => Math.min(i + 1, Math.max(hits.length - 1, 0)));
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActive((i) => Math.max(i - 1, 0));
          } else if (event.key === "Enter" && hits[boundedActive]) {
            event.preventDefault();
            select(hits[boundedActive].code);
          } else if (event.key === "Escape") {
            setDismissed(true);
          }
        }}
        className="w-full rounded-md border border-slate-300 bg-surface px-3 py-2 text-sm text-slate-900"
      />
      {loading && (
        <p className="mt-1 text-xs text-slate-600" aria-live="polite">
          Searching…
        </p>
      )}
      {open && hits.length === 0 && !loading && (
        <p
          id={LIST_ID}
          role="status"
          className="absolute z-20 mt-1 w-full rounded-md border border-slate-200 bg-surface px-3 py-2 text-sm text-slate-600 shadow-lg"
        >
          No matching administrative units.
        </p>
      )}
      {open && hits.length > 0 && (
        <ul
          id={LIST_ID}
          role="listbox"
          aria-label="Administrative search results"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-md border border-slate-200 bg-surface shadow-lg"
        >
          {hits.map((hit, index) => (
            <li key={`${hit.code}-${hit.matched_on}`} role="presentation">
              <button
                type="button"
                role="option"
                aria-selected={index === boundedActive}
                id={`${LIST_ID}-opt-${hit.code}`}
                className={`flex w-full flex-col items-start px-3 py-2 text-left text-sm ${
                  index === boundedActive ? "bg-brand-50 text-brand-900" : "text-slate-800"
                }`}
                onMouseEnter={() => setActive(index)}
                onClick={() => select(hit.code)}
              >
                <span className="font-medium">{hit.name_en}</span>
                <span className="text-xs text-slate-600">
                  {LEVEL_LABEL[hit.level] ?? hit.level}
                  {hit.parent ? ` · ${hit.parent.name_en}` : ""}
                  {` · ${hit.code}`}
                  {` · matched on ${hit.matched_on.replace("_", " ")}`}
                </span>
                {!hit.name_bn_available && (
                  <span className="text-xs text-slate-500">Bangla name not supplied by the source</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
