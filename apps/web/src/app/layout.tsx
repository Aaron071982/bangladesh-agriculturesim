import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";

import { AppShell } from "@/components/layout/AppShell";
import { LocaleProvider } from "@/lib/i18n/LocaleContext";

import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "Bangladesh Agricultural Digital Twin",
    template: "%s · Bangladesh Agricultural Digital Twin",
  },
  description:
    "Prototype agricultural intelligence and decision-support platform. Not an official source of statistics.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = {
  themeColor: "#00543e",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <LocaleProvider>
          <AppShell>{children}</AppShell>
        </LocaleProvider>
      </body>
    </html>
  );
}
