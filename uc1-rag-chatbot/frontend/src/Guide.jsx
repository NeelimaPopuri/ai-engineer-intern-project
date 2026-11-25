import { Ban, CalendarClock, Globe, Lightbulb, Library, MousePointerClick } from "lucide-react";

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
        {
          q: "What did Omnibus I say about limiting scope to undertakings with more than 1 000 employees?",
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
      items: [
        { q: "What are the cross-cutting standards ESRS 1 and ESRS 2?", asOf: "2024-06-01" },
        { q: "From which financial year do the revised ESRS apply?", asOf: today },
      ],
    },
    {
      title: "Who checks the report?",
      items: [{ q: "What does the Directive say about limited assurance standards for auditors?", asOf: "2026-06-01" }],
    },
  ];
}

const GLOSSARY = [
  ["CSRD", "Corporate Sustainability Reporting Directive: the EU law that says which companies must publish a sustainability report."],
  ["ESRS", "European Sustainability Reporting Standards: the detailed rules for what goes into that report."],
  ["Omnibus I", "A 2026 EU law that changed who must report and what they must report, to reduce the burden on companies."],
  ["Stop-the-clock", "A 2025 EU law that postponed the reporting start dates for later groups of companies."],
  ["Undertaking", "The legal word for a company or business."],
  ["Version in force", "The text of a law that applied on a given day. Laws are amended, so each amendment creates a new version."],
];

function Tile({ icon: Icon, title, children }) {
  return (
    <div className="rounded-lg border border-white/10 bg-black/20 p-4">
      <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-100">
        <Icon size={16} strokeWidth={2} aria-hidden="true" /> {title}
      </h3>
      <p className="mt-2 text-xs leading-relaxed text-slate-300">{children}</p>
    </div>
  );
}

export default function Guide({ today, onPick }) {
  return (
    <div className="flex flex-col gap-5">
      <section className="panel p-5">
        <h2 className="text-base font-semibold">What is this tool?</h2>
        <p className="mt-2 text-sm leading-relaxed text-slate-300">
          Large companies in the EU must publish a yearly report on their environmental, social and governance impact. The rules for
          that report sit in a set of EU laws and standards, and they have changed several times since 2022. This tool answers
          questions about those rules and shows the exact passage it used, so you can check every answer yourself.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          <Tile icon={Library} title="What it knows">
            10 official EU documents: the reporting law (CSRD) in three versions, two laws that amended it (stop-the-clock and Omnibus I),
            the reporting standards (ESRS) in two versions, and three Commission and EFRAG pages. Nothing outside these. Legal text always
            outranks news and guidance pages.
          </Tile>
          <Tile icon={CalendarClock} title="Why it asks for a date">
            Rules change, so the same question can have a different answer in 2024 and in 2026. Pick the date you care about, such as the
            end of the year you are reporting on, and the tool uses the version of each law that applied on that day.
          </Tile>
          <Tile icon={Globe} title="Why it asks for a jurisdiction">
            A law applies to one legal area. Jurisdiction limits the search to that area. This library holds EU texts only, so "EU" and
            "All" give the same results today. National laws can be added later.
          </Tile>
        </div>
      </section>

      <section className="panel p-5">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <MousePointerClick size={16} strokeWidth={2} aria-hidden="true" /> What you can ask
        </h2>
        <p className="mt-1 text-xs text-slate-400">Click an example to fill the question and set a suitable date. Then press Ask.</p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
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
          <strong className="text-slate-100">Try this:</strong> ask the first question as of 2026-06-01, then change the date to 2024-06-01
          and ask again. The date decides which version of the law answers.
        </p>
      </section>

      <section className="grid gap-3 sm:grid-cols-2">
        <div className="panel p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Lightbulb size={16} strokeWidth={2} aria-hidden="true" /> A good question
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-300">
            <li>Names a rule, a standard or an article, such as "Article 29b" or "ESRS 1".</li>
            <li>Says what you want to know: a number, a date, a requirement or a change.</li>
            <li>Sets the date to the day your question is about.</li>
          </ul>
        </div>
        <div className="panel p-5">
          <h2 className="flex items-center gap-2 text-sm font-semibold">
            <Ban size={16} strokeWidth={2} aria-hidden="true" /> Not for this tool
          </h2>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-xs leading-relaxed text-slate-300">
            <li>General knowledge, such as capitals, weather or news. It will decline.</li>
            <li>Laws of a single country. Only EU texts are loaded.</li>
            <li>Legal advice about your own company. It reads the rules and does not decide your case.</li>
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
