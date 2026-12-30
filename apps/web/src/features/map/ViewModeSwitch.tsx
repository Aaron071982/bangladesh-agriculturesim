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
    <fieldset data-testid="view-mode-switch" className="flex items-center gap-2 text-sm">
      <legend className="sr-only">Map view mode</legend>
      <label className="flex items-center gap-1">
        <input
          type="radio"
          name="view-mode"
          value="2d"
          checked={mode === "2d"}
          onChange={() => onChange("2d")}
        />
        2D
      </label>
      <label className="flex items-center gap-1">
        <input
          type="radio"
          name="view-mode"
          value="3d"
          checked={mode === "3d"}
          onChange={() => onChange("3d")}
        />
        3D
      </label>
    </fieldset>
  );
}
