import type { MapEngineProps } from "../types";

export function PlaceholderEngine({ viewState, layers }: MapEngineProps) {
  const visible = layers.filter((l) => l.visible && l.opacity > 0);
  return (
    <div
      data-testid="map-placeholder"
      role="img"
      aria-label="Map placeholder. No geography is drawn."
      className="flex h-full min-h-72 flex-col items-center justify-center gap-2 rounded-md border-2 border-dashed border-slate-300 bg-[repeating-linear-gradient(45deg,#f8fafc_0_12px,#f1f5f9_12px_24px)] p-6 text-center text-sm text-slate-700"
    >
      <p className="font-semibold">Map engine placeholder</p>
      <p>
        MapLibre GL JS (2D) and CesiumJS (3D) adapters will render here. No geography is drawn.
      </p>
      <p className="text-xs text-slate-600">
        Initial view: {viewState.center[1].toFixed(2)}°N, {viewState.center[0].toFixed(2)}°E · zoom{" "}
        {viewState.zoom}
      </p>
      <p className="text-xs text-slate-600">
        Configured layers: {visible.length ? visible.map((l) => l.title).join(", ") : "none"}
      </p>
    </div>
  );
}
