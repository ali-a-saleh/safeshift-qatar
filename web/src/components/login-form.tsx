"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

/** Only same-site paths, so ?next= can't send someone to another website after login. */
export function safeNext(next: string | null): string {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : "/sites";
}

export function LoginForm() {
  const { login, register } = useAuth();
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <form
      className="space-y-4"
      onSubmit={async (e) => {
        e.preventDefault();
        const f = new FormData(e.currentTarget);
        const email = String(f.get("email"));
        const password = String(f.get("password"));
        setBusy(true);
        setError(null);
        try {
          await (mode === "login" ? login : register)(email, password);
          router.push(safeNext(new URLSearchParams(window.location.search).get("next")));
        } catch (err) {
          setError(err instanceof ApiError ? err.message : "Something went wrong.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <label className="block text-sm">
        Email
        <input name="email" type="email" required autoComplete="email" className="mt-1 block w-full rounded border px-3 py-2" />
      </label>
      <label className="block text-sm">
        Password
        <input
          name="password"
          type="password"
          required
          minLength={mode === "register" ? 10 : undefined}
          maxLength={128}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          className="mt-1 block w-full rounded border px-3 py-2"
        />
        {mode === "register" && <span className="text-xs text-neutral-500">At least 10 characters.</span>}
      </label>
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="w-full rounded bg-neutral-900 py-2 font-medium text-white disabled:opacity-50 dark:bg-white dark:text-neutral-900"
      >
        {mode === "login" ? "Log in" : "Create account"}
      </button>
      <p className="text-center text-sm">
        {mode === "login" ? "No account yet? " : "Already registered? "}
        <button
          type="button"
          className="underline"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError(null);
          }}
        >
          {mode === "login" ? "Create one" : "Log in"}
        </button>
      </p>
    </form>
  );
}
