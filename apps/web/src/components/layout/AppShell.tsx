"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { useLocale } from "@/lib/i18n/LocaleContext";

import { SideNav } from "./SideNav";

export function AppShell({ children }: { children: ReactNode }) {
  const { locale, setLocale, t } = useLocale();

  return (
    <div className="flex min-h-screen flex-col overflow-x-clip bg-canvas text-ink">
      <a
        href="#main-content"
        className="sr-only z-50 rounded-md border border-brand-700 bg-surface px-4 py-2 font-medium text-brand-900 focus:not-sr-only focus:fixed focus:left-2 focus:top-2"
      >
        {t("skipToContent")}
      </a>
      <header className="sticky top-0 z-30 border-b border-brand-950/40 bg-brand-900 text-surface-raised">
        <div className="flex min-h-15 items-center justify-between gap-3 py-2.5 pl-4 pr-24 lg:px-6">
          <Link href="/" className="group flex items-center gap-3.5 transition-opacity hover:opacity-95">
            <span
              aria-hidden="true"
              className="inline-block h-6 w-9 shrink-0 rounded-[3px] bg-brand-700 ring-1 ring-surface-raised/35 transition-transform duration-300 group-hover:scale-[1.03]"
              style={{
                backgroundImage:
                  "radial-gradient(circle at 44% 50%, var(--color-alert-600) 0 32%, transparent 33%)",
              }}
            />
            <span className="leading-tight">
              <span className="font-display block text-base font-semibold tracking-tight text-surface-raised sm:text-lg">
                {t("appTitle")}
              </span>
              <span className="block text-[11px] font-medium text-brand-100/85">
                {t("appSubtitle")}
              </span>
            </span>
          </Link>

          <div className="flex items-center gap-3">
            <div className="hidden items-center gap-2 rounded-full border border-surface-raised/15 bg-brand-950/45 px-3 py-1 text-[11px] font-medium text-brand-100 md:inline-flex">
              <span
                aria-hidden="true"
                className="bd-pulse-dot inline-block h-1.5 w-1.5 rounded-full bg-emerald-400"
              />
              <span>64 Districts · Load-Balanced</span>
            </div>

            <div
              role="group"
              aria-label="Language"
              className="no-print inline-flex shrink-0 overflow-hidden rounded-lg border border-surface-raised/25 bg-brand-950/50 p-0.5 text-xs font-semibold"
            >
              <button
                type="button"
                data-testid="locale-en"
                aria-pressed={locale === "en"}
                onClick={() => setLocale("en")}
                className={`rounded-md px-2.5 py-1 transition-colors duration-150 ${
                  locale === "en"
                    ? "bg-surface text-brand-900"
                    : "text-surface-raised/85 hover:bg-surface-raised/10 hover:text-surface-raised"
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
                className={`rounded-md px-2.5 py-1 transition-colors duration-150 ${
                  locale === "bn"
                    ? "bg-surface text-brand-900"
                    : "text-surface-raised/85 hover:bg-surface-raised/10 hover:text-surface-raised"
                }`}
              >
                বাংলা
              </button>
            </div>
          </div>
        </div>
      </header>
      <div
        role="note"
        className="no-print border-b border-border-warm bg-gold-100/70 px-4 py-2 text-xs text-gold-800 sm:px-6 sm:text-[13px]"
      >
        <strong className="font-semibold text-ink">{t("bannerPrefix")}</strong> {t("bannerBody")}
      </div>
      <div className="flex flex-1 flex-col lg:flex-row">
        <SideNav />
        <main
          id="main-content"
          tabIndex={-1}
          className="bd-page-enter min-w-0 flex-1 bg-canvas p-4 sm:p-6 lg:p-8"
        >
          {children}
        </main>
      </div>
      <footer className="no-print border-t border-border-warm bg-surface px-4 py-3.5 text-xs text-ink-muted sm:px-6">
        {t("footerText")}{" "}
        <Link className="font-medium text-brand-700 underline underline-offset-2 hover:text-brand-900" href="/datasets">
          {t("footerCatalog")}
        </Link>
        .
      </footer>
    </div>
  );
}
