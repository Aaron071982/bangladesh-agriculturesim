import { useMemo } from "react";

import { classify, type Classification, type ClassifyMethod } from "../choropleth";
import type { ThematicLayer } from "../types";

/** Classes for the legend, and the same classes as colours for the map engine. */
export function useThematic(
  values: Record<string, number | null> | null,
  key: string,
  method: ClassifyMethod,
  diverging: boolean,
): { classification: Classification | null; thematic: ThematicLayer | null } {
  return useMemo(() => {
    if (!values) return { classification: null, thematic: null };
    const classification = classify(values, method, { diverging });
    const colorByCode: Record<string, string> = {};
    const noDataCodes: string[] = [];
    for (const [code, index] of Object.entries(classification.classByCode)) {
      if (index === null) noDataCodes.push(code);
      else colorByCode[code] = classification.classes[index]!.color;
    }
    return { classification, thematic: { key, colorByCode, noDataCodes, uncertainCodes: [] } };
  }, [values, key, method, diverging]);
}
