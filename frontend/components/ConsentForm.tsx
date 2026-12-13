"use client";

import { useEffect, useState } from "react";
import { ConsentNotice, errorMessage, getConsentNotice, recordConsent } from "@/lib/api";
import { card, errorText, input, primaryButton } from "./ui";

const JURISDICTIONS = [
  { value: "IL", label: "ישראל" },
  { value: "EU", label: "האיחוד האירופי" },
  { value: "UK", label: "בריטניה" },
  { value: "US", label: "ארצות הברית" },
  { value: "OTHER", label: "אחר" },
];

export default function ConsentForm({
  token,
  onConsented,
}: {
  token: string;
  onConsented: () => void;
}) {
  const [notice, setNotice] = useState<ConsentNotice | null>(null);
  const [jurisdiction, setJurisdiction] = useState("IL");
  const [isAdultConfirmed, setIsAdultConfirmed] = useState(false);
  const [otherPartyAck, setOtherPartyAck] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    getConsentNotice("he").then(setNotice).catch(() => setNotice(null));
  }, []);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      await recordConsent(token, jurisdiction, isAdultConfirmed, otherPartyAck);
      onConsented();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className={`${card} mx-auto max-w-lg`}>
      <h2 className="mb-3 text-xl font-semibold">לפני שמתחילים</h2>

      <div className="mb-4 whitespace-pre-line rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm leading-relaxed text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100">
        {notice?.notice_text ??
          "לפני הניתוח אנחנו מסירים שמות ופרטים מזהים. האדם השני בשיחה לא הסכים שינתחו אותה, ולכן אנחנו שומרים עליו מינימום מידע ולא בונים עליו פרופיל."}
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <label className="text-sm font-medium">
          איפה אתה גר
          <select
            value={jurisdiction}
            onChange={(e) => setJurisdiction(e.target.value)}
            className={`${input} mt-1`}
          >
            {JURISDICTIONS.map((j) => (
              <option key={j.value} value={j.value}>
                {j.label}
              </option>
            ))}
          </select>
        </label>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={isAdultConfirmed}
            onChange={(e) => setIsAdultConfirmed(e.target.checked)}
            className="mt-1 h-4 w-4 accent-rose-600"
          />
          <span>אני בן או בת 18 ומעלה.</span>
        </label>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            checked={otherPartyAck}
            onChange={(e) => setOtherPartyAck(e.target.checked)}
            className="mt-1 h-4 w-4 accent-rose-600"
          />
          <span>קראתי והבנתי את ההודעה על האדם השני בשיחה.</span>
        </label>

        {error && <p className={errorText}>{error}</p>}

        <button
          type="submit"
          disabled={!isAdultConfirmed || !otherPartyAck || submitting}
          className={primaryButton}
        >
          {submitting ? "שומר…" : "ממשיכים"}
        </button>
      </form>
    </div>
  );
}
