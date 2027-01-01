import { defineTheme } from "@astryxdesign/core/theme";
import { neutralTheme } from "@astryxdesign/theme-neutral/built";

// The stack of --font-sans in globals.css. Theme tokens cannot refer to variables of the app.
const FONT =
  '"Inter", "Segoe UI", system-ui, -apple-system, "Noto Sans Bengali", "Helvetica Neue", Arial, sans-serif';

/** Astryx's neutral theme with this app's green, text colours and font. See globals.css. */
export const bdtwinTheme = defineTheme({
  name: "bdtwin",
  extends: neutralTheme,
  tokens: {
    "--color-accent": "#006a4e",
    "--color-accent-muted": "#e8f4ef",
    "--color-text-accent": "#00543e",
    "--color-icon-accent": "#006a4e",
    "--color-on-accent": "#ffffff",
    "--color-text-primary": "#0f172a",
    "--color-text-secondary": "#475569",
    "--font-family-body": FONT,
    "--font-family-heading": FONT,
  },
});
