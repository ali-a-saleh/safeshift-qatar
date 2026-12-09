import type { Metadata } from "next";
import { Disclaimer } from "@/components/header";
import { Sites } from "@/components/sites";

export const metadata: Metadata = { title: "My sites" };

export default function SitesPage() {
  return (
    <>
      <main className="mx-auto w-full max-w-3xl flex-1 space-y-4 px-4 py-6">
        <h1 className="text-2xl font-semibold">My sites</h1>
        <Sites />
      </main>
      <Disclaimer />
    </>
  );
}
