"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { WAKING, useSlow } from "@/lib/use-slow";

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
  const slow = useSlow(busy);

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
      <label className="block font-medium">
        Email
        <input name="email" type="email" required autoComplete="email" className="mt-1 block w-full rounded-md border border-ink/25 bg-white px-3 py-2" />
      </label>
      <label className="block font-medium">
        Password
        <input
          name="password"
          type="password"
          required
          minLength={mode === "register" ? 10 : undefined}
          maxLength={128}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          className="mt-1 block w-full rounded-md border border-ink/25 bg-white px-3 py-2"
        />
        {mode === "register" && <span className="text-sm font-normal text-ink-soft">At least 10 characters.</span>}
      </label>
      {error && (
        <p role="alert" className="border-l-4 border-stop bg-stop/10 p-2">
          {error}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        className="w-full rounded-md bg-ink py-2.5 font-medium text-white hover:bg-ink/90 disabled:opacity-50"
      >
        {mode === "login" ? "Log in" : "Create account"}
      </button>
      {slow && (
        <p role="status" className="text-sm text-ink-soft">
          {WAKING}
        </p>
      )}
      <p className="text-center text-ink-soft">
        {mode === "login" ? "No account yet? " : "Already registered? "}
        <button
          type="button"
          className="font-medium text-ink underline"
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
