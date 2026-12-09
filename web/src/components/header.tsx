"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";

const LINKS = [
  { href: "/", label: "Map" },
  { href: "/plan", label: "Plan a site" },
  { href: "/sites", label: "My sites" },
];

export function Header() {
  const path = usePathname();
  const { user, logout } = useAuth();
  return (
    <header className="flex items-center gap-6 border-b border-neutral-200 px-4 py-3 dark:border-neutral-800">
      <Link href="/" className="font-semibold tracking-tight">
        SafeShift <span className="text-red-600">Qatar</span>
      </Link>
      <nav className="flex gap-4 text-sm">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path === l.href ? "page" : undefined}
            className="text-neutral-600 hover:text-neutral-950 aria-[current=page]:font-semibold aria-[current=page]:text-neutral-950 dark:text-neutral-400 dark:hover:text-white dark:aria-[current=page]:text-white"
          >
            {l.label}
          </Link>
        ))}
      </nav>
      <div className="ml-auto text-sm">
        {user ? (
          <span className="flex items-center gap-3">
            <span className="hidden text-neutral-500 sm:inline">{user.email}</span>
            <button type="button" onClick={logout} className="underline">
              Log out
            </button>
          </span>
        ) : (
          <Link href="/login" className="underline">
            Log in
          </Link>
        )}
      </div>
    </header>
  );
}

export function Disclaimer() {
  return (
    <footer className="mt-auto border-t border-neutral-200 px-4 py-4 text-xs text-neutral-500 dark:border-neutral-800">
      Forecasts are planning estimates from weather models, not on-site measurements. Rules follow
      Qatar Ministerial Decision No. 17 of 2021. Always follow your site&apos;s heat-stress plan and
      measure on site.
    </footer>
  );
}
