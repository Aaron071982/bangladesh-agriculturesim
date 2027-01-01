"use client";

import { Button } from "@astryxdesign/core/Button";
import { SegmentedControl, SegmentedControlItem } from "@astryxdesign/core/SegmentedControl";

import { useLocale } from "@/lib/i18n/LocaleContext";

import type { AdminMapLevel } from "../types";

export function LevelSwitch({
  level,
  isManual,
  onChange,
}: {
  level: AdminMapLevel;
  isManual: boolean;
  /** null goes back to following the zoom. */
  onChange: (level: AdminMapLevel | null) => void;
}) {
  const { t } = useLocale();
  return (
    <div className="flex items-center gap-1">
      <SegmentedControl label={t("mapLevel")} value={level} onChange={(v) => onChange(v as AdminMapLevel)}>
        <SegmentedControlItem value="division" label={t("mapLevelDivision")} />
        <SegmentedControlItem value="district" label={t("mapLevelDistrict")} />
        <SegmentedControlItem value="upazila" label={t("mapLevelUpazila")} />
      </SegmentedControl>
      {isManual && <Button variant="ghost" label={t("mapFollowZoom")} onClick={() => onChange(null)} />}
    </div>
  );
}
