import type { Metadata } from "next";
import { Disclaimer } from "@/components/header";
import { Sites } from "@/components/sites";

export const metadata: Metadata = { title: "My sites" };

export default function SitesPage() {
  return (
    <>
      <main className="mx-auto w-full max-w-6xl flex-1 space-y-6 px-4 py-8 sm:px-6">
        <div>
          <h1 className="font-condensed text-4xl font-bold">My sites</h1>
          <p className="mt-1 text-lg text-ink-soft">Today at each of your sites. Open one for the full three days.</p>
        </div>
        <Sites />
      </main>
      <Disclaimer />
    </>
  );
}
