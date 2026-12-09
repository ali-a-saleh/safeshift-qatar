"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useAuth } from "@/lib/auth";

const LINKS = [
  { href: "/", label: "Map", short: "Map" },
  { href: "/plan", label: "Plan a site", short: "Plan" },
  { href: "/sites", label: "My sites", short: "Sites" },
  { href: "/assistant", label: "Ask", short: "Ask" },
  { href: "/accuracy", label: "Accuracy", short: "Accuracy" },
  { href: "/about", label: "How it works", short: "About" },
];

/** The mark: a heat-stress warning sign reduced to a sun inside a rounded triangle. */
export function Mark({ className = "h-6 w-6" }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <path d="M16 3 L30 27.5 H2 Z" fill="#F2A900" stroke="#F2A900" strokeWidth="3" strokeLinejoin="round" />
      <circle cx="16" cy="19" r="4.2" fill="#0D3540" />
      {[0, 60, 120, 180, 240, 300].map((a) => (
        <rect key={a} x="15.2" y="10.6" width="1.6" height="3" rx="0.8" fill="#0D3540" transform={`rotate(${a} 16 19)`} />
      ))}
    </svg>
  );
}

export function Header() {
  const path = usePathname();
  const { user, logout } = useAuth();
  return (
    <header className="flex h-14 shrink-0 items-center gap-6 bg-ink px-4 text-white sm:px-6">
      <Link href="/" className="flex items-center gap-2" aria-label="SafeShift Qatar, home">
        <Mark />
        <span className="font-condensed text-xl font-semibold tracking-wide">
          SafeShift <span className="font-medium text-white/60">Qatar</span>
        </span>
      </Link>
      <nav className="hidden gap-1 text-[15px] md:flex">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path === l.href ? "page" : undefined}
            className="rounded px-3 py-1.5 text-white/70 hover:text-white aria-[current=page]:bg-white/10 aria-[current=page]:text-white"
          >
            {l.label}
          </Link>
        ))}
      </nav>
      <div className="ml-auto flex items-center gap-3 text-sm">
        {user ? (
          <>
            <span className="hidden text-white/60 lg:inline">{user.email}</span>
            <button type="button" onClick={logout} className="rounded px-3 py-1.5 text-white/80 hover:bg-white/10">
              Log out
            </button>
          </>
        ) : (
          <Link href="/login" className="rounded bg-white px-3 py-1.5 font-medium text-ink hover:bg-white/90">
            Log in
          </Link>
        )}
      </div>
      <nav className="fixed inset-x-0 bottom-0 z-20 flex justify-around border-t border-white/10 bg-ink py-2 text-xs md:hidden">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={path === l.href ? "page" : undefined}
            className="px-1.5 py-1 text-white/70 aria-[current=page]:font-semibold aria-[current=page]:text-white"
          >
            {l.short}
          </Link>
        ))}
      </nav>
    </header>
  );
}

export function Disclaimer() {
  return (
    <footer className="mt-auto border-t border-rule px-4 pt-5 pb-20 text-sm text-ink-soft sm:px-6 md:pb-6">
      <p className="max-w-3xl">
        SafeShift forecasts heat stress from weather models to help plan work. It is not an on-site
        measurement. The rules follow Qatar&apos;s Ministerial Decision No. 17 of 2021; your site&apos;s
        heat-stress plan and on-site readings come first.
      </p>
    </footer>
  );
}
