import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { LocaleProvider, useLocale } from "@/lib/i18n/LocaleContext";

function LocaleProbe() {
  const { locale, setLocale, t, formatPlaceName } = useLocale();
  const naogaon = formatPlaceName("Naogaon", "নওগাঁ");
  const unverified = formatPlaceName("Sample Upazila", null);
  return (
    <div>
      <span data-testid="locale">{locale}</span>
      <span data-testid="title">{t("appTitle")}</span>
      <span data-testid="naogaon">{naogaon.label}</span>
      <span data-testid="unverified">
        {unverified.label}:{String(unverified.isFallback)}
      </span>
      <button type="button" onClick={() => setLocale("bn")}>
        Switch BN
      </button>
      <button type="button" onClick={() => setLocale("en")}>
        Switch EN
      </button>
    </div>
  );
}

describe("LocaleProvider (A11Y-04)", () => {
  it("switches UI text to Bangla and falls back cleanly when name_bn is NULL", () => {
    render(
      <LocaleProvider>
        <LocaleProbe />
      </LocaleProvider>,
    );
    expect(screen.getByTestId("locale")).toHaveTextContent("en");
    expect(screen.getByTestId("naogaon")).toHaveTextContent("Naogaon");
    expect(screen.getByTestId("unverified")).toHaveTextContent("Sample Upazila:false");

    fireEvent.click(screen.getByText("Switch BN"));
    expect(screen.getByTestId("locale")).toHaveTextContent("bn");
    expect(screen.getByTestId("title")).toHaveTextContent("বাংলাদেশ কৃষি ডিজিটাল টুইন");
    expect(screen.getByTestId("naogaon")).toHaveTextContent("নওগাঁ");
    expect(screen.getByTestId("unverified")).toHaveTextContent("Sample Upazila:true");

    fireEvent.click(screen.getByText("Switch EN"));
    expect(screen.getByTestId("locale")).toHaveTextContent("en");
  });
});
