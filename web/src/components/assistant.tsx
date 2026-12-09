"use client";

// Ask SafeShift: a chat that answers from the site's own forecasts, rules and accuracy data,
// in Arabic or English. Each message sets its own text direction (dir="auto").

import { Fragment, useEffect, useRef, useState } from "react";
import { ApiError, api, type ChatMessage } from "@/lib/api";
import { WAKING, useSlow } from "@/lib/use-slow";

type Turn = ChatMessage & { sources?: string[] };

const STARTERS = [
  "When can my crew work outside in Lusail tomorrow?",
  "How much of Qatar is at stop right now?",
  "ما هي ساعات العمل الآمنة في الوكرة اليوم؟",
  "متى يبدأ حظر العمل وقت الظهيرة في الصيف؟",
];

const MAX_TURNS = 12; // the API accepts at most 12 messages

/** Minimal formatting for model text: paragraphs, "- " lists, **bold** and *italic*. Builds React nodes, never HTML. */
export function Formatted({ text }: { text: string }) {
  const bold = (s: string) =>
    s.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g).map((part, i) =>
      part.startsWith("**") && part.endsWith("**") ? (
        <strong key={i}>{part.slice(2, -2)}</strong>
      ) : part.length > 2 && part.startsWith("*") && part.endsWith("*") ? (
        <em key={i}>{part.slice(1, -1)}</em>
      ) : (
        <Fragment key={i}>{part}</Fragment>
      ),
    );
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) {
      blocks.push({ list: false, lines: [] });
      continue;
    }
    const item = /^[-*•]\s+/.test(line);
    const last = blocks[blocks.length - 1];
    if (last && last.list === item && last.lines.length) last.lines.push(item ? line.replace(/^[-*•]\s+/, "") : line);
    else blocks.push({ list: item, lines: [item ? line.replace(/^[-*•]\s+/, "") : line] });
  }
  return (
    <>
      {blocks
        .filter((b) => b.lines.length)
        .map((b, i) =>
          b.list ? (
            <ul key={i} dir="auto" className="my-2 list-disc space-y-1 ps-5">
              {b.lines.map((l, j) => (
                <li key={j} dir="auto">
                  {bold(l)}
                </li>
              ))}
            </ul>
          ) : (
            <p key={i} dir="auto" className="my-2 first:mt-0 last:mb-0">
              {b.lines.map((l, j) => (
                <Fragment key={j}>
                  {j > 0 && <br />}
                  {bold(l)}
                </Fragment>
              ))}
            </p>
          ),
        )}
    </>
  );
}

export function Assistant() {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const slow = useSlow(busy, 6000);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [turns, busy]);

  const send = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    const next: Turn[] = [...turns, { role: "user", content: q }];
    setTurns(next);
    setDraft("");
    setError(null);
    setBusy(true);
    try {
      const history = next.slice(-MAX_TURNS).map(({ role, content }) => ({ role, content }));
      const a = await api.assistant(history);
      setTurns((t) => [...t, { role: "assistant", content: a.answer, sources: a.sources }]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {turns.length === 0 && (
        <div>
          <p className="text-ink-soft">Try one of these, or ask your own:</p>
          <div className="mt-3 grid gap-2 sm:grid-cols-2">
            {STARTERS.map((s) => (
              <button
                key={s}
                type="button"
                dir="auto"
                onClick={() => send(s)}
                className="rounded-md border border-ink/15 bg-white px-4 py-3 text-start hover:border-ink"
              >
                {s}
              </button>
            ))}
          </div>
        </div>
      )}

      <ol className="flex flex-col gap-4" aria-live="polite">
        {turns.map((t, i) => (
          <li key={i} className={t.role === "user" ? "self-end" : "self-start"}>
            {/* Outside the bubble: this English label would otherwise set the bubble's direction. */}
            <span className="sr-only">{t.role === "user" ? "You:" : "SafeShift:"}</span>
            <div
              dir="auto"
              className={
                t.role === "user"
                  ? "max-w-[38rem] rounded-lg bg-ink px-4 py-2.5 text-white"
                  : "max-w-[42rem] rounded-lg border border-rule bg-white px-4 py-3 text-[17px] leading-relaxed"
              }
            >
              {t.role === "user" ? t.content : <Formatted text={t.content} />}
            </div>
            {t.sources && t.sources.length > 0 && (
              <p className="mt-1.5 flex flex-wrap items-center gap-1.5 text-sm text-ink-soft">
                Based on
                {t.sources.map((s) => (
                  <span key={s} className="rounded bg-ink/8 px-1.5 py-0.5 text-ink">
                    {s}
                  </span>
                ))}
              </p>
            )}
          </li>
        ))}
        {busy && (
          <li className="self-start text-ink-soft" role="status">
            {slow ? WAKING : "Checking the forecast…"}
          </li>
        )}
      </ol>

      {error && (
        <p role="alert" className="border-l-4 border-stop bg-stop/10 p-3">
          {error}
        </p>
      )}

      <div ref={end} />

      <form
        className="sticky bottom-16 flex items-end gap-2 rounded-lg bg-white p-2 shadow-[0_6px_24px_rgb(13_53_64/0.14)] md:bottom-4"
        onSubmit={(e) => {
          e.preventDefault();
          void send(draft);
        }}
      >
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <textarea
          id="question"
          dir="auto"
          rows={1}
          maxLength={1000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              void send(draft);
            }
          }}
          placeholder="Ask in English or Arabic… / اسأل بالعربية أو الإنجليزية"
          className="max-h-40 min-h-11 flex-1 resize-y rounded-md px-3 py-2.5 outline-none"
        />
        <button
          type="submit"
          disabled={busy || !draft.trim()}
          className="h-11 rounded-md bg-ink px-5 font-medium text-white hover:bg-ink/90 disabled:opacity-40"
        >
          Ask
        </button>
      </form>
    </div>
  );
}
