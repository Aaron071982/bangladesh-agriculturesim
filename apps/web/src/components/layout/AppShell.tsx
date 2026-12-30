"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { useLocale } from "@/lib/i18n/LocaleContext";

import { SideNav } from "./SideNav";

export function AppShell({ children }: { children: ReactNode }) {
  const { locale, setLocale, t } = useLocale();

  return (
    <div className="flex min-h-screen flex-col overflow-x-clip">
      <a
        href="#main-content"
        className="sr-only z-50 bg-white px-4 py-2 text-brand-800 focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        {t("skipToContent")}
      </a>
      <header className="sticky top-0 z-30 bg-brand-800 text-white shadow">
        <div className="flex min-h-14 items-center justify-between gap-3 py-2 pl-4 pr-24 lg:pr-4">
          <Link href="/" className="flex items-center gap-3">
            <span
              aria-hidden="true"
              className="inline-block h-6 w-9 shrink-0 rounded-sm bg-brand-700 ring-1 ring-white/40"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 45% 50%, var(--color-alert-600) 0 32%, transparent 33%)",
              }}
            />
            <span className="leading-tight">
              <span className="block text-sm font-semibold sm:text-base">{t("appTitle")}</span>
              <span className="block text-[11px] text-brand-100">{t("appSubtitle")}</span>
            </span>
          </Link>

          <div
            role="group"
            aria-label="Language"
            className="no-print inline-flex shrink-0 overflow-hidden rounded-md border border-white/30 bg-brand-900/40 text-xs font-semibold"
          >
            <button
              type="button"
              data-testid="locale-en"
              aria-pressed={locale === "en"}
              onClick={() => setLocale("en")}
              className={`px-2.5 py-1 transition ${
                locale === "en" ? "bg-white text-brand-900" : "text-white hover:bg-white/10"
              }`}
            >
              EN
            </button>
            <button
              type="button"
              data-testid="locale-bn"
              aria-pressed={locale === "bn"}
              onClick={() => setLocale("bn")}
              lang="bn"
              className={`px-2.5 py-1 transition ${
                locale === "bn" ? "bg-white text-brand-900" : "text-white hover:bg-white/10"
              }`}
            >
              বাংলা
            </button>
          </div>
        </div>
      </header>
      <div
        role="note"
        className="no-print border-b border-amber-300 bg-amber-50 px-4 py-2 text-sm text-amber-900"
      >
        <strong>{t("bannerPrefix")}</strong> {t("bannerBody")}
      </div>
      <div className="flex flex-1 flex-col lg:flex-row">
        <SideNav />
        <main id="main-content" tabIndex={-1} className="min-w-0 flex-1 p-4 sm:p-6 lg:p-8">
          {children}
        </main>
      </div>
      <footer className="no-print border-t border-slate-200 bg-white px-4 py-3 text-xs text-slate-600">
        {t("footerText")}{" "}
        <Link className="underline" href="/datasets">
          {t("footerCatalog")}
        </Link>
        .
      </footer>
    </div>
  );
}
