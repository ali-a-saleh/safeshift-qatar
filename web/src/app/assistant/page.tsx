import type { Metadata } from "next";
import { Assistant } from "@/components/assistant";

export const metadata: Metadata = {
  title: "Ask SafeShift",
  description: "Ask about heat stress at work sites in Qatar, in Arabic or English.",
};

export default function AssistantPage() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 pt-8 pb-24 sm:px-6 md:pb-8">
      <div>
        <h1 className="font-condensed text-4xl font-bold">
          Ask SafeShift <span lang="ar" dir="rtl" className="ms-2 font-sans text-3xl font-semibold text-ink-soft">اسأل سيف شفت</span>
        </h1>
        <p className="mt-2 max-w-[62ch] text-lg text-ink-soft">
          Questions about heat stress at work sites in Qatar, answered from SafeShift&apos;s own
          forecasts, rules and accuracy checks.
        </p>
      </div>
      <Assistant />
      <p className="max-w-[66ch] text-sm text-ink-soft">
        Answers are written by Google Gemini (free tier) from SafeShift&apos;s data. Google may use
        questions sent to its free tier to improve its products, so don&apos;t include names or other
        personal details. Answers can be wrong: check the planner before acting, and follow your
        site&apos;s heat-stress plan. In an emergency call 999.
      </p>
    </main>
  );
}
