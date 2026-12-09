import type { Status } from "@/lib/api";
import { STATUS } from "@/lib/format";

/** Coloured pill with the status word, so meaning never depends on colour alone. */
export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS[status];
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-semibold text-white"
      style={{ backgroundColor: s.colour }}
    >
      {s.label}
    </span>
  );
}

export function Legend({ compact = false }: { compact?: boolean }) {
  return (
    <ul className={compact ? "flex flex-wrap gap-3 text-xs" : "space-y-1.5 text-sm"}>
      {(Object.keys(STATUS) as Status[]).map((k) => (
        <li key={k} className="flex items-center gap-2">
          <span
            aria-hidden
            className="inline-block h-3 w-3 rounded-full"
            style={{ backgroundColor: STATUS[k].colour }}
          />
          <span className="font-medium">{STATUS[k].label}</span>
          {!compact && <span className="text-neutral-500">{STATUS[k].text}</span>}
        </li>
      ))}
    </ul>
  );
}
