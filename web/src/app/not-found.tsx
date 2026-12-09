import Link from "next/link";

export default function NotFound() {
  return (
    <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-16 sm:px-6">
      <h1 className="font-condensed text-5xl font-bold">This page doesn&apos;t exist</h1>
      <p className="mt-3 text-lg text-ink-soft">
        The link may be old or mistyped. Here&apos;s where to go instead:
      </p>
      <ul className="mt-6 space-y-2 text-lg">
        <li>
          <Link href="/" className="underline">
            The heat map of Qatar
          </Link>
        </li>
        <li>
          <Link href="/plan" className="underline">
            Plan work at a site
          </Link>
        </li>
        <li>
          <Link href="/assistant" className="underline">
            Ask a question
          </Link>
        </li>
      </ul>
    </main>
  );
}
