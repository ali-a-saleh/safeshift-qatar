import type { Metadata } from "next";
import { Suspense } from "react";
import { Disclaimer } from "@/components/header";
import { Planner } from "@/components/planner";

export const metadata: Metadata = { title: "Plan a site" };

export default function PlanPage() {
  return (
    <>
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-4 px-4 py-6">
        <h1 className="text-2xl font-semibold">Plan work at a site</h1>
        <p className="max-w-2xl text-neutral-600 dark:text-neutral-400">
          Hour-by-hour heat stress for the next few days, with the safest working window for each
          day.
        </p>
        <Suspense fallback={<p className="text-neutral-500">Loading…</p>}>
          <Planner />
        </Suspense>
      </main>
      <Disclaimer />
    </>
  );
}
