import { CalendarClock, HelpCircle, Library } from "lucide-react";

// Same question, two dates, three possible outcomes. Each row was checked on both dates against the live
// backend: out of scope (refused both times), law not yet in force (refused, then answered), and law
// amended (original CSRD in 2024, Omnibus I in 2026, so the answer changes).
const DATE_PAIRS = [
  {
    outcome: "No answer on either date",
    label: "US SEC climate rules",
    q: "What are the SEC climate disclosure rules in the United States?",
    dates: [
      { asOf: "2024-06-01", result: "Not in library" },
      { asOf: "2026-06-01", result: "Not in library" },
    ],
  },
  {
    outcome: "Answer on one date only",
    label: "Exemption thresholds",
    q: "What net turnover and employee numbers can Member States use to exempt undertakings from the sustainability reporting measures?",
    dates: [
      { asOf: "2024-06-01", result: "Not in the law yet" },
      { asOf: "2026-06-01", result: "EUR 450m, 1,000 staff" },
    ],
  },
  {
    outcome: "Different answer per date",
    label: "Employee threshold",
    q: "How many employees must an undertaking have for the sustainability reporting rules to apply?",
    dates: [
      { asOf: "2024-06-01", result: "More than 500" },
      { asOf: "2026-06-01", result: "More than 1,000" },
    ],
  },
];

const OVERVIEW = [
  { icon: HelpCircle, title: "Why", points: ["EU reporting rules changed several times since 2022.", "The answer depends on the date."] },
  { icon: Library, title: "What", points: ["Answers from 10 official EU documents only.", "Shows the passage behind every answer."] },
  { icon: CalendarClock, title: "How", points: ["Pick a date, then ask.", "Check the cited sources."] },
];

export default function Guide({ onPick }) {
  return (
    <section className="panel p-4">
      <div className="grid gap-4 sm:grid-cols-3">
        {OVERVIEW.map(({ icon: Icon, title, points }) => (
          <div key={title}>
            <h2 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-300">
              <Icon size={14} strokeWidth={2} aria-hidden="true" /> {title}
            </h2>
            <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-xs leading-snug text-slate-400">
              {points.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          </div>
        ))}
      </div>

      <h2 className="mt-4 text-xs font-semibold uppercase tracking-wide text-slate-300">Same question, different dates</h2>
      <p className="mt-0.5 text-[11px] text-slate-500">Pick a date to load the question, press Ask, then try the other date.</p>
      <ul className="mt-2 space-y-2">
        {DATE_PAIRS.map((pair) => (
          <li key={pair.q} className="flex flex-wrap items-center gap-2 rounded-md border border-white/10 bg-black/20 p-2">
            <span className="min-w-[9rem] flex-1 text-xs text-slate-200" title={pair.q}>
              <span className="block text-[10px] font-semibold uppercase tracking-wide text-orange-300/80">{pair.outcome}</span>
              {pair.label}
            </span>
            {pair.dates.map((d) => (
              <button
                key={d.asOf}
                type="button"
                onClick={() => onPick({ q: pair.q, asOf: d.asOf })}
                className="rounded border border-white/10 px-2 py-1 text-left text-[11px] leading-tight text-slate-300 hover:border-orange-400/60"
              >
                <span className="block font-medium text-slate-100">{d.asOf}</span>
                {d.result}
              </button>
            ))}
          </li>
        ))}
      </ul>

      <p className="mt-3 text-[11px] text-slate-500">
        Not for general knowledge, national laws or legal advice on your own company.
      </p>
    </section>
  );
}
