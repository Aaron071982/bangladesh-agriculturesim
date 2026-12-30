import type { Metadata } from "next";
import { Suspense } from "react";

import { ErrorNotice, PageHeader } from "@/components/ui/Panel";
import { FoodSecurityWorkspace } from "@/features/food-security/FoodSecurityWorkspace";
import { getFoodBalanceSummary } from "@/lib/api/endpoints";

export const metadata: Metadata = { title: "Food security & national balance" };
export const dynamic = "force-dynamic";

export default async function FoodSecurityPage() {
  const summaryRes = await getFoodBalanceSummary();
  return (
    <>
      <PageHeader
        title="Food security & national balance"
        description="Official FAOSTAT Bangladesh Food Balance Sheets (2010–2024): domestic production, imports, domestic supply, caloric availability, self-sufficiency ratio (SSR), and import dependency ratio (IDR) feeding the Phase 6 policy simulator."
      />
      {!summaryRes.ok ? (
        <ErrorNotice failure={summaryRes} what="food balance summary" />
      ) : (
        <Suspense
          fallback={
            <div className="rounded-lg border border-slate-200 bg-surface p-6 text-sm text-slate-600">
              Loading national food balance workspace…
            </div>
          }
        >
          <FoodSecurityWorkspace summary={summaryRes.data.data} />
        </Suspense>
      )}
    </>
  );
}
