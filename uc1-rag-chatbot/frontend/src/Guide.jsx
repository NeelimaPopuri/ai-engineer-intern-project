import { Ban, CalendarClock, HelpCircle, Lightbulb, Library, MousePointerClick } from "lucide-react";

// Example questions are taken from the evaluation set (data/eval_questions.json), so each one is
// known to be answerable from the library. Each one also sets the date it makes sense for.
function examples(today) {
  return [
    {
      title: "Who must report?",
      items: [
        {
          q: "What net turnover and employee numbers can Member States use to exempt undertakings from the sustainability reporting measures?",
          asOf: "2026-06-01",
        },
      ],
    },
    {
      title: "When must they report?",
      items: [
        {
          q: "Which companies had to report in 2026 under the original timetable, and what did the stop-the-clock directive change?",
          asOf: "2025-06-01",
        },
      ],
    },
    {
      title: "What must be reported?",
      items: [{ q: "From which financial year do the revised ESRS apply?", asOf: today }],
    },
  ];
}

const GLOSSARY = [
  ["CSRD", "EU law on who must publish a sustainability report."],
  ["ESRS", "The standards for what goes in that report."],
  ["Omnibus I", "2026 law that cut who must report and what."],
  ["Stop-the-clock", "2025 law that delayed reporting start dates."],
  ["Undertaking", "Legal word for a company."],
  ["Version in force", "The text of a law that applied on a given day."],
];

const OVERVIEW = [
  {
    icon: HelpCircle,
    title: "Why",
    points: [
      "EU companies must publish a yearly sustainability report.",
      "The rules changed several times since 2022.",
      "The right answer depends on the date.",
    ],
  },
  {
    icon: Library,
    title: "What",
    points: [
      "Answers questions on CSRD and ESRS rules.",
      "Uses 10 official EU documents only.",
      "Shows the exact passage behind every answer.",
      "Legal text outranks guidance pages.",
    ],
  },
  {
    icon: CalendarClock,
    title: "How",
    points: [
      "Pick a date: it uses the law version in force that day.",
      "Pick a jurisdiction: EU only for now (EU = All).",
      "Ask, then check the cited passages.",
    ],
  },
];

function Tile({ icon: Icon, title, points }) {
  return (
    <div className="rounded-lg border border-white/10 bg-black/20 p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
        <Icon size={16} strokeWidth={2} aria-hidden="true" /> {title}
      </h3>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-300">
        {points.map((p) => (
          <li key={p}>{p}</li>
        ))}
      </ul>
    </div>
  );
}

export default function Guide({ today, onPick }) {
  return (
    <div className="flex flex-col gap-5">
      <section className="panel p-5">
        <h2 className="text-base font-semibold">What is this tool?</h2>
        <p className="mt-1 text-sm text-slate-300">Answers EU sustainability-reporting questions, with sources.</p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {OVERVIEW.map((t) => (
            <Tile key={t.title} {...t} />
          ))}
        </div>
      </section>

      <section className="panel p-5">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <MousePointerClick size={16} strokeWidth={2} aria-hidden="true" /> What you can ask
        </h2>
        <p className="mt-1 text-xs text-slate-400">Click an example, then press Ask.</p>
        <div className="mt-4 grid gap-4 sm:grid-cols-3">
          {examples(today).map((group) => (
            <div key={group.title}>
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400">{group.title}</h3>
              <ul className="mt-2 space-y-2">
                {group.items.map((item) => (
                  <li key={item.q}>
                    <button
                      type="button"
                      onClick={() => onPick(item)}
                      className="w-full rounded-md border border-white/10 bg-black/20 p-3 text-left text-xs leading-relaxed text-slate-200 hover:border-orange-400/60"
                    >
                      {item.q}
                      <span className="mt-1 block text-[11px] text-slate-500">as of {item.asOf}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
        <p className="mt-4 rounded-md bg-white/5 p-3 text-xs leading-relaxed text-slate-300">
          <strong className="text-slate-100">Try this:</strong> ask the first question as of 2026-06-01, then as of 2024-06-01. The
          answer changes with the date.
        </p>
      </section>

      <section className="grid gap-3 sm:grid-cols-2">
        <div className="panel p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Lightbulb size={16} strokeWidth={2} aria-hidden="true" /> A good question
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-300">
            <li>Names a rule or article ("Article 29b", "ESRS 1").</li>
            <li>Asks for one thing: a number, date, requirement or change.</li>
            <li>Uses the date your question is about.</li>
          </ul>
        </div>
        <div className="panel p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Ban size={16} strokeWidth={2} aria-hidden="true" /> Not for this tool
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-300">
            <li>General knowledge or news (it will decline).</li>
            <li>National laws (only EU texts are loaded).</li>
            <li>Legal advice on your own company.</li>
          </ul>
        </div>
      </section>

      <details className="panel p-5">
        <summary className="cursor-pointer text-sm font-semibold">Words you will see</summary>
        <dl className="mt-3 space-y-2 text-xs leading-relaxed text-slate-300">
          {GLOSSARY.map(([term, meaning]) => (
            <div key={term}>
              <dt className="inline font-semibold text-slate-100">{term}: </dt>
              <dd className="inline">{meaning}</dd>
            </div>
          ))}
        </dl>
      </details>
    </div>
  );
}
