"use client";

import type { ViewMode } from "./types";

export function ViewModeSwitch({
  mode,
  onChange,
}: {
  mode: ViewMode;
  onChange: (mode: ViewMode) => void;
}) {
  return (
    <fieldset
      data-testid="view-mode-switch"
      className="inline-flex items-center rounded-lg border border-border-warm bg-surface p-0.5 text-xs font-semibold"
    >
      <legend className="sr-only">Map view mode</legend>
      <label
        className={`flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
          mode === "2d" ? "bg-brand-800 text-surface-raised" : "text-ink hover:bg-surface-inset"
        }`}
      >
        <input
          type="radio"
          name="view-mode"
          value="2d"
          checked={mode === "2d"}
          onChange={() => onChange("2d")}
          className="sr-only"
        />
        2D
      </label>
      <label
        className={`flex cursor-pointer items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
          mode === "3d" ? "bg-brand-800 text-surface-raised" : "text-ink hover:bg-surface-inset"
        }`}
      >
        <input
          type="radio"
          name="view-mode"
          value="3d"
          checked={mode === "3d"}
          onChange={() => onChange("3d")}
          className="sr-only"
        />
        3D
      </label>
    </fieldset>
  );
}
