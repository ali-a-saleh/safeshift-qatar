import type { Metadata } from "next";
import { Mark } from "@/components/header";
import { LoginForm } from "@/components/login-form";

export const metadata: Metadata = { title: "Log in" };

export default function LoginPage() {
  return (
    <main className="flex flex-1 items-start justify-center px-4 py-12 pb-24">
      <div className="w-full max-w-sm rounded-lg bg-white p-7 shadow-[0_6px_24px_rgb(13_53_64/0.12)]">
        <Mark className="h-9 w-9" />
        <h1 className="mt-3 font-condensed text-3xl font-bold">Log in to SafeShift</h1>
        <p className="mt-1 mb-6 text-ink-soft">
          An account keeps your work sites in one place. The map and planner work without one.
        </p>
        <LoginForm />
      </div>
    </main>
  );
}
