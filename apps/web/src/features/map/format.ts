import { MAP_MESSAGES } from "@/lib/i18n/mapMessages";
import type { Locale } from "@/lib/i18n/LocaleContext";

const INTL: Record<Locale, string> = { en: "en-GB", bn: "bn-BD" };

/** At most two decimals, or enough to show a small value as something other than zero. */
export function formatValue(value: number, locale: Locale, signDisplay: "auto" | "exceptZero" = "auto"): string {
  const size = Math.abs(value);
  const options: Intl.NumberFormatOptions =
    size > 0 && size < 0.1
      ? { maximumSignificantDigits: 2 }
      : { maximumFractionDigits: size >= 10_000 ? 0 : 2 };
  return new Intl.NumberFormat(INTL[locale], {
    ...options,
    signDisplay,
    numberingSystem: locale === "bn" ? "beng" : "latn",
  }).format(value);
}

/** The same, with a plus sign for increases. */
export const formatChange = (value: number, locale: Locale) => formatValue(value, locale, "exceptZero");

const UNITS_BN: Record<string, string> = {
  "t/ha": "টন/হেক্টর",
  t: "টন",
  ha: "হেক্টর",
  km: "কিমি",
  km2: "বর্গকিমি",
  "km/km2": "কিমি/বর্গকিমি",
  months: "মাস",
  index: "সূচক",
  mm: "মিমি",
  m: "মি",
  "BDT/kg": "টাকা/কেজি",
  "g/kg": "গ্রাম/কেজি",
  "kg/dm3": "কেজি/ডেসিমি³",
  "dS/m": "ডেসি-সিমেন্স/মি",
  "Strahler order": "(স্ট্রাহলার ক্রম)",
  "BDT/ha": "টাকা/হেক্টর",
  "10^6 m3": "মিলিয়ন ঘনমিটার",
  "10^6 BDT": "মিলিয়ন টাকা",
};
const UNITS_EN: Record<string, string> = {
  km2: "km²",
  "km/km2": "km/km²",
  "kg/dm3": "kg/dm³",
  "Strahler order": "(Strahler order)",
  "10^6 m3": "million m³",
  "10^6 BDT": "million BDT",
};

export function formatUnit(unit: string, locale: Locale): string {
  return (locale === "bn" ? UNITS_BN[unit] : UNITS_EN[unit]) ?? unit;
}

const MONTH = /^(\d{4})-(\d{2})(?:-D([123]))?$/;

/**
 * Period codes as people write them. A crop season such as `2011-12` looks like a month, so the
 * group decides.
 */
export function formatPeriod(period: string, locale: Locale, group?: string): string {
  if (period === "static") return MAP_MESSAGES[locale].mapUndated;
  const match = group === "crops" ? null : MONTH.exec(period);
  const month = Number(match?.[2]);
  if (!match || month < 1 || month > 12) {
    return locale === "bn" ? period.replace(/\d/g, (d) => "০১২৩৪৫৬৭৮৯"[Number(d)]!) : period;
  }
  const date = new Date(Date.UTC(Number(match[1]), month - 1, 1));
  const name = new Intl.DateTimeFormat(INTL[locale], {
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(date);
  if (!match[3]) return name;
  const third = Number(match[3]);
  const lastDay = new Date(Date.UTC(Number(match[1]), month, 0)).getUTCDate();
  const end = third === 3 ? lastDay : third * 10;
  return `${formatValue(third * 10 - 9, locale)}–${formatValue(end, locale)} ${name}`;
}
