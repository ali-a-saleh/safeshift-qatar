import type { Metadata } from "next";
import { LoginForm } from "@/components/login-form";

export const metadata: Metadata = { title: "Log in" };

export default function LoginPage() {
  return (
    <main className="mx-auto w-full max-w-sm flex-1 space-y-6 px-4 py-10">
      <div>
        <h1 className="text-2xl font-semibold">Log in</h1>
        <p className="text-sm text-neutral-600 dark:text-neutral-400">
          An account lets you save work sites. The map and planner work without one.
        </p>
      </div>
      <LoginForm />
    </main>
  );
}
