"use client";

import { useEffect, useState, type ComponentType } from "react";

import { MAP_ENGINES } from "./engines";
import type { MapEngineId, MapEngineProps } from "./types";

type LoadState =
  | { engine: MapEngineId; status: "ready"; Engine: ComponentType<MapEngineProps> }
  | { engine: MapEngineId; status: "error"; message: string };

/**
 * Client-only host for a map engine. Engines are loaded lazily in the browser because WebGL
 * libraries (MapLibre, Cesium, deck.gl) cannot render during server-side rendering.
 */
export function MapViewport({ engine = "maplibre", ...props }: MapEngineProps & { engine?: MapEngineId }) {
  const [state, setState] = useState<LoadState | null>(null);

  useEffect(() => {
    let cancelled = false;
    MAP_ENGINES[engine]
      .load()
      .then((Engine) => {
        if (!cancelled) setState({ engine, status: "ready", Engine });
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setState({ engine, status: "error", message: err instanceof Error ? err.message : String(err) });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [engine]);

  if (state === null || state.engine !== engine) {
    return (
      <div className="flex min-h-72 items-center justify-center text-sm text-slate-600" aria-busy="true">
        Loading map…
      </div>
    );
  }
  if (state.status === "error") {
    return (
      <div
        role="alert"
        data-testid="map-engine-error"
        className="flex min-h-72 flex-col items-center justify-center gap-2 rounded-md border border-red-300 bg-red-50 p-4 text-center text-sm text-red-900"
      >
        <p className="font-medium">
          Map engine “{MAP_ENGINES[engine].label}” could not be loaded: {state.message}
        </p>
        <p className="text-xs text-red-800">
          Use the 2D view switch or select districts directly from the list and search box.
        </p>
      </div>
    );
  }
  const { Engine } = state;
  return <Engine {...props} />;
}
