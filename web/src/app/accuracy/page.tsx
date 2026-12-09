import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { AccuracyView } from "@/components/accuracy-view";
import { Disclaimer } from "@/components/header";
import { getAccuracy } from "@/lib/accuracy";

export const metadata: Metadata = {
  title: "Accuracy",
  description: "How SafeShift's heat-stress forecast compares with what Doha's airports measured.",
};

async function Content() {
  const a = await getAccuracy();
  if (!a) {
    return (
      <p className="text-lg text-ink-soft">
        The accuracy report isn&apos;t available right now. The server may be starting up; try again
        in a minute, or read <Link href="/about" className="text-ink underline">how it works</Link>.
      </p>
    );
  }
  return <AccuracyView a={a} />;
}

export default function AccuracyPage() {
  return (
    <>
      <main className="mx-auto w-full max-w-4xl flex-1 px-4 py-10 sm:px-6">
        <Suspense fallback={<p className="text-ink-soft">Loading the accuracy report…</p>}>
          <Content />
        </Suspense>
      </main>
      <Disclaimer />
    </>
  );
}
