"use client";

import { useRef, useState } from "react";
import { errorMessage, uploadChat } from "@/lib/api";
import { card, errorText, input, primaryButton, secondaryButton } from "./ui";

const MAX_CHARS = 100_000;

const SAMPLE_CHAT = `13.12.2026, 21:02 - נועה: היי! היה ממש כיף אתמול בהרצאה
13.12.2026, 21:05 - דניאל: גם לי! לא ציפיתי שזה יהיה כל כך מעניין
13.12.2026, 21:06 - נועה: חחח נכון, במיוחד החלק על הזיכרון
13.12.2026, 21:30 - דניאל: אגב, ראיתי שיש עוד הרצאה בסדרה בשבוע הבא
13.12.2026, 21:41 - נועה: באמת? על מה?
13.12.2026, 21:43 - דניאל: על קבלת החלטות. בא לך לבוא?
13.12.2026, 22:10 - נועה: אולי, תלוי בעבודה. אני אעדכן`;

export default function UploadForm({
  token,
  disabled,
  onUploaded,
}: {
  token: string;
  disabled?: boolean;
  onUploaded: (threadId: string) => void;
}) {
  const [rawText, setRawText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  async function handleFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    // Long exports: keep the most recent part, which is what gets analyzed.
    setRawText(text.length > MAX_CHARS ? text.slice(-MAX_CHARS) : text);
    e.target.value = "";
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const result = await uploadChat(token, rawText);
      setRawText("");
      onUploaded(result.thread_id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  const busy = submitting || disabled;

  return (
    <div className={`${card} mx-auto max-w-2xl`}>
      <h2 className="mb-1 text-xl font-semibold">הדבק את השיחה</h2>
      <p className="mb-4 text-sm text-stone-600 dark:text-stone-400">
        שמות, טלפונים ומיילים מוסרים לפני שמשהו נשמר או נשלח לניתוח.
      </p>

      <details className="mb-4 rounded-lg bg-stone-100 p-3 text-sm dark:bg-stone-800">
        <summary className="cursor-pointer font-medium">איך מייצאים שיחה מוואטסאפ?</summary>
        <ol className="mt-2 list-decimal space-y-1 pe-1 ps-5">
          <li>פותחים את השיחה בוואטסאפ.</li>
          <li>
            באנדרואיד: ⋮ ← עוד ← ייצוא צ&apos;אט. באייפון: לוחצים על השם ← ייצוא צ&apos;אט.
          </li>
          <li>בוחרים &quot;ללא מדיה&quot; ושומרים את הקובץ.</li>
          <li>מעלים את קובץ ה-txt כאן, או מעתיקים ומדביקים את הטקסט.</li>
        </ol>
        <p className="mt-2 text-stone-600 dark:text-stone-400">
          אפשר גם לכתוב ידנית, שורה לכל הודעה: &quot;שם: הודעה&quot;.
        </p>
      </details>

      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        <textarea
          required
          rows={10}
          dir="auto"
          maxLength={MAX_CHARS}
          value={rawText}
          onChange={(e) => setRawText(e.target.value)}
          placeholder={"נועה: היי, איך היה היום?\nדניאל: עמוס אבל טוב! ואצלך?"}
          className={`${input} bidi-auto font-mono text-sm`}
        />
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={fileInput}
            type="file"
            accept=".txt,text/plain"
            onChange={handleFile}
            className="hidden"
          />
          <button type="button" onClick={() => fileInput.current?.click()} className={secondaryButton}>
            העלאת קובץ txt
          </button>
          <button type="button" onClick={() => setRawText(SAMPLE_CHAT)} className={secondaryButton}>
            לנסות עם שיחה לדוגמה
          </button>
          <span className="ms-auto text-xs text-stone-500" dir="ltr">
            {rawText.length.toLocaleString()} / {MAX_CHARS.toLocaleString()}
          </span>
        </div>
        {error && <p className={errorText}>{error}</p>}
        <button type="submit" disabled={busy || !rawText.trim()} className={primaryButton}>
          {busy ? "מנתח…" : "נתח את השיחה"}
        </button>
      </form>
    </div>
  );
}
