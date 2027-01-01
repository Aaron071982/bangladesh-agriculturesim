"use client";

import { createContext, useCallback, useContext, useEffect, useSyncExternalStore, type ReactNode } from "react";

import { MAP_MESSAGES } from "./mapMessages";

export type Locale = "en" | "bn";

const STORAGE_KEY = "bdtwin_locale";
const listeners = new Set<() => void>();

function readLocale(): Locale {
  if (typeof window === "undefined") return "en";
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    return raw === "bn" ? "bn" : "en";
  } catch {
    return "en";
  }
}

function subscribe(cb: () => void): () => void {
  listeners.add(cb);
  const onStorage = (ev: StorageEvent) => {
    if (ev.key === STORAGE_KEY) cb();
  };
  if (typeof window !== "undefined") window.addEventListener("storage", onStorage);
  return () => {
    listeners.delete(cb);
    if (typeof window !== "undefined") window.removeEventListener("storage", onStorage);
  };
}

function writeLocale(next: Locale): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, next);
  } catch {
    // Ignore storage quota / privacy mode errors.
  }
  for (const cb of listeners) cb();
}

const MESSAGES = {
  en: {
    appTitle: "Bangladesh Agricultural Digital Twin",
    appSubtitle: "Decision-support prototype · not an official government system",
    skipToContent: "Skip to main content",
    bannerPrefix: "Phases 3-6 — Full National Digital Twin Prototype (Internal Review).",
    bannerBody:
      "Official BRRI/BBS rice, WFP food prices, FAOSTAT producer prices & food balance sheets, 30-year FAO-56 water/drought, FAO EVE flood exposure, SoilGrids 2.0 topsoil, and reproducible policy simulations are live on localhost. Not scientifically peer-reviewed (SCI-08), legally approved (GOV-01), or government-certified.",
    footerText:
      "Every figure must cite its dataset, unit and data nature (observed, estimated, forecast or scenario). See",
    footerCatalog: "Data & provenance",
    navOverview: "National overview",
    navOverviewDesc: "Platform & national KPIs",
    navMap: "Map workspace",
    navMapDesc: "2D/3D national map & overlays",
    navGeography: "Administrative units",
    navGeographyDesc: "Divisions, districts, upazilas",
    navCrops: "Crop intelligence",
    navCropsDesc: "Rice trends, climate & forecasts",
    navEconomics: "Economics & finance",
    navEconomicsDesc: "WFP prices, forecasts, margin & NPV",
    navWater: "Water, climate & soil",
    navWaterDesc: "FAO-56 irrigation, drought, flood & soil",
    navFood: "Food security",
    navFoodDesc: "National food balance & import gap",
    navScenarios: "Scenario lab",
    navScenariosDesc: "Policy simulation & trade-off briefs",
    navAnalytics: "Advanced analytics",
    navAnalyticsDesc: "Alerts, drivers, timeline, LP & sensitivity",
    navDatasets: "Data & provenance",
    navDatasetsDesc: "Dataset catalog and licences",
    navSystem: "System status",
    navSystemDesc: "Service health",
    plannedTag: "Planned",
    cropsTitle: "Crop intelligence & forecasting",
    cropsSubtitle:
      "Official BRRI/BBS district rice series (2012-13 to 2023-24), NASA POWER agroclimatology (estimated), FAOSTAT reconciliation, and chronologically backtested Boro forecasts with uncertainty intervals.",
    pilotDistricts: "CROP-02 Pilot districts",
    districtFilter: "District",
    nationalAll: "National (all 64 districts)",
    cropSeason: "Rice season",
    metricLabel: "Metric",
    yieldMetric: "Yield (t/ha)",
    productionMetric: "Production (t, milled)",
    areaMetric: "Harvested area (ha)",
    modelSelect: "Forecast model",
    exportPdf: "Print / Export PDF",
    exportMarkdown: "Download Markdown",
    openCrops: "Open Crop & Forecast Workspace",
    nameBnMissing: "Verified Bangla name unavailable — showing English name.",
    menuOpen: "Menu",
    menuClose: "Close menu",
    ...MAP_MESSAGES.en,
  },
  bn: {
    appTitle: "বাংলাদেশ কৃষি ডিজিটাল টুইন",
    appSubtitle: "সিদ্ধান্ত-সহায়ক প্রোটোটাইপ · সরকারি অনুমোদিত সিস্টেম নয়",
    skipToContent: "মূল বিষয়বস্তুতে যান",
    bannerPrefix: "ধাপ ৩-৬ — পূর্ণাঙ্গ জাতীয় ডিজিটাল টুইন প্রোটোটাইপ (অভ্যন্তরীণ পর্যালোচনা)।",
    bannerBody:
      "সরকারি ব্রি/বিবিএস ধান, ডব্লিউএফপি বাজারমূল্য, এফএওস্ট্যাট খাদ্য ব্যালান্স, ৩০-বছরের এফএও-৫৬ সেচ ও খরা সূচক, বন্যা এক্সপোজার, মৃত্তিকা তথ্য এবং পুনরুৎপাদনযোগ্য নীতি সিমুলেশন সক্রিয় রয়েছে। এটি এখনো বৈজ্ঞানিকভাবে সমকক্ষ-পর্যালোচিত বা সরকারিভাবে সনদপ্রাপ্ত নয়।",
    footerText:
      "প্রতিটি সংখ্যার সাথে ডেটাসেট, একক এবং তথ্যের ধরন (পর্যবেক্ষিত, আনুমানিক, পূর্বাভাস বা পরিস্থিতি) উল্লেখ থাকে। দেখুন",
    footerCatalog: "ডেটা ও উৎসতালিকা",
    navOverview: "জাতীয় সারসংক্ষেপ",
    navOverviewDesc: "প্ল্যাটফর্ম ও জাতীয় সূচক",
    navMap: "মানচিত্র কর্মক্ষেত্র",
    navMapDesc: "২ডি/৩ডি জাতীয় মানচিত্র",
    navGeography: "প্রশাসনিক ইউনিট",
    navGeographyDesc: "বিভাগ, জেলা ও উপজেলা",
    navCrops: "শস্য বিশ্লেষণ ও পূর্বাভাস",
    navCropsDesc: "ধানের প্রবণতা, জলবায়ু ও পূর্বাভাস",
    navEconomics: "অর্থনীতি ও বাজার বিশ্লেষণ",
    navEconomicsDesc: "বাজারমূল্য, পূর্বাভাস, মুনাফা ও এনপিভি",
    navWater: "পানি, জলবায়ু ও মৃত্তিকা",
    navWaterDesc: "এফএও-৫৬ সেচ, খরা, বন্যা ও মাটি",
    navFood: "খাদ্য নিরাপত্তা ও ব্যালান্স",
    navFoodDesc: "জাতীয় খাদ্য ব্যালান্স ও স্বয়ংসম্পূর্ণতা",
    navScenarios: "নীতি পরিস্থিতি ল্যাব",
    navScenariosDesc: "নীতি সিমুলেশন ও তুলনামূলক প্রতিবেদন",
    navAnalytics: "উন্নত বিশ্লেষণ ও সতর্কতা",
    navAnalyticsDesc: "সতর্কতা, প্রভাবক, সময়রেখা ও অপ্টিমাইজার",
    navDatasets: "ডেটা ও উৎসতালিকা",
    navDatasetsDesc: "ডেটাসেট ক্যাটালগ ও লাইসেন্স",
    navSystem: "সিস্টেম অবস্থা",
    navSystemDesc: "সেবা স্বাস্থ্য",
    plannedTag: "পরিকল্পিত",
    cropsTitle: "শস্য বিশ্লেষণ ও বোরো পূর্বাভাস",
    cropsSubtitle:
      "সরকারি ব্রি/বিবিএস জেলাভিত্তিক ধানের পরিসংখ্যান (২০১২-১৩ থেকে ২০২৩-২৪), নাসা পাওয়ার জলবায়ু (আনুমানিক), এফএওস্ট্যাট সামঞ্জস্য এবং অনিশ্চয়তা সীমাসহ বোরো পূর্বাভাস।",
    pilotDistricts: "পাইলট জেলা (CROP-02)",
    districtFilter: "জেলা নির্বাচন",
    nationalAll: "জাতীয় (সকল ৬৪ জেলা)",
    cropSeason: "ধানের মৌসুম",
    metricLabel: "সূচক",
    yieldMetric: "ফলন (টন/হেক্টর)",
    productionMetric: "উৎপাদন (মেট্রিক টন, চাল)",
    areaMetric: "আবাদি জমি (হেক্টর)",
    modelSelect: "পূর্বাভাস মডেল",
    exportPdf: "পিডিএফ প্রিন্ট / রপ্তানি",
    exportMarkdown: "মার্কডাউন ডাউনলোড",
    openCrops: "শস্য ও পূর্বাভাস কর্মক্ষেত্র খুলুন",
    nameBnMissing: "যাচাইকৃত বাংলা নাম উপলব্ধ নয় — ইংরেজি নাম প্রদর্শিত হচ্ছে।",
    menuOpen: "মেনু",
    menuClose: "মেনু বন্ধ করুন",
    ...MAP_MESSAGES.bn,
  },
} as const;

export type MessageKey = keyof typeof MESSAGES.en;
type MessageValues = Record<string, string | number>;

function message(locale: Locale, key: MessageKey, values: MessageValues = {}): string {
  return MESSAGES[locale][key].replace(/\{(\w+)\}/g, (slot, name: string) => String(values[name] ?? slot));
}

interface LocaleContextValue {
  locale: Locale;
  setLocale: (next: Locale) => void;
  t: (key: MessageKey, values?: MessageValues) => string;
  formatPlaceName: (nameEn: string, nameBn?: string | null) => { label: string; isFallback: boolean };
}

const LocaleContext = createContext<LocaleContextValue>({
  locale: "en",
  setLocale: () => {},
  t: (key, values) => message("en", key, values),
  formatPlaceName: (nameEn) => ({ label: nameEn, isFallback: false }),
});

export function LocaleProvider({ children }: { children: ReactNode }) {
  const locale = useSyncExternalStore(subscribe, readLocale, (): Locale => "en");

  useEffect(() => {
    document.documentElement.lang = locale;
  }, [locale]);

  const setLocale = useCallback((next: Locale) => {
    writeLocale(next);
  }, []);

  const t = useCallback(
    (key: MessageKey, values?: MessageValues) => message(locale, key, values),
    [locale],
  );

  const formatPlaceName = useCallback(
    (nameEn: string, nameBn?: string | null) => {
      if (locale === "bn") {
        if (nameBn && nameBn.trim().length > 0) {
          return { label: nameBn, isFallback: false };
        }
        return { label: nameEn, isFallback: true };
      }
      return { label: nameEn, isFallback: false };
    },
    [locale],
  );

  return (
    <LocaleContext.Provider value={{ locale, setLocale, t, formatPlaceName }}>
      {children}
    </LocaleContext.Provider>
  );
}

export function useLocale(): LocaleContextValue {
  return useContext(LocaleContext);
}
