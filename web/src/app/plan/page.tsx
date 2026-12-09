import type { Metadata } from "next";
import { Suspense } from "react";
import { Disclaimer } from "@/components/header";
import { Planner } from "@/components/planner";

export const metadata: Metadata = { title: "Plan a site" };

export default function PlanPage() {
  return (
    <>
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-8 px-4 py-8 sm:px-6">
        <div className="max-w-2xl">
          <h1 className="font-condensed text-4xl font-bold">Plan work at a site</h1>
          <p className="mt-2 text-lg text-ink-soft">
            The next three days, hour by hour: when your crew can work, when to take extra care,
            and when work has to stop.
          </p>
        </div>
        <Suspense fallback={<p className="text-ink-soft">Loading…</p>}>
          <Planner />
        </Suspense>
      </main>
      <Disclaimer />
    </>
  );
}
