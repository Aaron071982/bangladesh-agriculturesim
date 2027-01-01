"use client";

import type { ReactNode } from "react";
import { Theme } from "@astryxdesign/core/theme";

import { bdtwinTheme } from "@/themes/bdtwin/bdtwin";

/** Wraps Astryx components. Only new UI sits inside it, so older pages keep their own styles. */
export function AstryxTheme({ children }: { children: ReactNode }) {
  return (
    <Theme theme={bdtwinTheme} mode="light">
      {children}
    </Theme>
  );
}
