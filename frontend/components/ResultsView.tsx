"use client";

import { useState } from "react";
import { AnalyzeResponse, SourceRef } from "@/lib/api";
import { card, primaryButton, secondaryButton } from "./ui";

const CONFIDENCE: Record<string, { label: string; style: string }> = {
  low: { label: "ביטחון נמוך", style: "bg-stone-100 text-stone-700 dark:bg-stone-800 dark:text-stone-300" },
  medium: { label: "ביטחון בינוני", style: "bg-sky-100 text-sky-800 dark:bg-sky-950 dark:text-sky-200" },
  high: { label: "ביטחון גבוה", style: "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-200" },
};

function ConfidenceBadge({ confidence }: { confidence: string }) {
  const c = CONFIDENCE[confidence] ?? CONFIDENCE.low;
  return (
    <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${c.style}`}>{c.label}</span>
  );
}

function Citations({ citations, sources }: { citations: string[]; sources: SourceRef[] }) {
  const titles = citations
    .map((id) => sources.find((s) => s.id === id)?.title)
    .filter((t): t is string => Boolean(t));
  if (titles.length === 0) return null;
  return (
    <p className="mt-2 text-xs text-stone-500" dir="auto">
      מבוסס על: {titles.join(" · ")}
    </p>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setCopied(true);
          setTimeout(() => setCopied(false), 1500);
        } catch {
          setCopied(false);
        }
      }}
      className="shrink-0 rounded-md border border-stone-300 px-2 py-1 text-xs hover:bg-stone-100 dark:border-stone-700 dark:hover:bg-stone-800"
    >
      {copied ? "הועתק ✓" : "העתק"}
    </button>
  );
}

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className={card}>
      <h2 className="text-lg font-semibold">{title}</h2>
      {subtitle && <p className="mt-1 text-sm text-stone-500">{subtitle}</p>}
      <div className="mt-4 flex flex-col gap-3">{children}</div>
    </section>
  );
}

export default function ResultsView({
  result,
  onStartOver,
}: {
  result: AnalyzeResponse;
  onStartOver: () => void;
}) {
  if (result.safety_stopped) {
    return (
      <div className={`${card} mx-auto max-w-xl`}>
        <h2 className="mb-3 text-xl font-semibold">עצרנו את הניתוח הזה</h2>
        <div className="whitespace-pre-line rounded-lg border border-red-200 bg-red-50 p-4 leading-relaxed text-red-900 dark:border-red-900 dark:bg-red-950 dark:text-red-100">
          {result.safety_message}
        </div>
        <button onClick={onStartOver} className={`${secondaryButton} mt-4`}>
          חזרה להתחלה
        </button>
      </div>
    );
  }

  const truncated = result.total_turns > result.analyzed_turns;

  return (
    <div className="mx-auto flex w-full max-w-2xl flex-col gap-5">
      {truncated && (
        <p className="rounded-lg bg-stone-100 px-3 py-2 text-sm text-stone-600 dark:bg-stone-800 dark:text-stone-300">
          השיחה ארוכה, אז ניתחנו את {result.analyzed_turns} ההודעות האחרונות מתוך {result.total_turns}.
        </p>
      )}

      {result.strategy && (
        <Section title="מה אפשר לכתוב עכשיו" subtitle="הצעות כנות, בלי טריקים. בחר מה שמרגיש לך נכון ושנה כרצונך.">
          {result.strategy.disinterest_detected && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
              נראה שהצד השני אמר שהוא לא מעוניין. ההצעות כאן הן לסיום מכבד ונעים, לא לניסיון לשכנע.
            </p>
          )}
          {result.strategy.options.length === 0 && (
            <p className="text-sm text-stone-500">אין לנו הצעה טובה לשיחה הזו כרגע.</p>
          )}
          {result.strategy.options.map((o, i) => (
            <div key={i} className="rounded-xl border border-stone-200 p-4 dark:border-stone-800">
              <div className="flex items-start justify-between gap-3">
                <p className="bidi-auto text-base font-medium">{o.message}</p>
                <CopyButton text={o.message} />
              </div>
              <p className="mt-2 text-sm text-stone-600 dark:text-stone-400">{o.reasoning}</p>
              {o.is_meeting_suggestion && (
                <span className="mt-2 inline-block rounded-full bg-emerald-100 px-2 py-0.5 text-xs text-emerald-800 dark:bg-emerald-950 dark:text-emerald-200">
                  הצעה להיפגש
                </span>
              )}
              <Citations citations={o.citations} sources={result.sources} />
            </div>
          ))}
        </Section>
      )}

      <Section title="מה עולה מהשיחה" subtitle="השערות, לא קביעות. מטקסט בלבד קשה לדעת בוודאות.">
        {result.hypotheses.map((h, i) => (
          <div key={i} className="rounded-xl border border-stone-200 p-4 dark:border-stone-800">
            <div className="flex items-start justify-between gap-3">
              <p>{h.claim}</p>
              <ConfidenceBadge confidence={h.confidence} />
            </div>
            <p className="mt-2 text-sm text-stone-600 dark:text-stone-400">
              <span className="font-medium">אבל ייתכן גם: </span>
              {h.counter_evidence}
            </p>
            <Citations citations={h.citations} sources={result.sources} />
          </div>
        ))}
      </Section>

      {result.emotional_reads.length > 0 && (
        <Section title="איך זה אולי מרגיש">
          {result.emotional_reads.map((r, i) => (
            <div key={i} className="rounded-xl border border-stone-200 p-4 dark:border-stone-800">
              <div className="flex items-start justify-between gap-3">
                <p>{r.read}</p>
                <ConfidenceBadge confidence={r.confidence} />
              </div>
              <p className="mt-2 text-sm text-stone-600 dark:text-stone-400">
                <span className="font-medium">אבל ייתכן גם: </span>
                {r.counter_read}
              </p>
            </div>
          ))}
        </Section>
      )}

      <button onClick={onStartOver} className={`${primaryButton} self-start`}>
        לנתח שיחה אחרת
      </button>
    </div>
  );
}
