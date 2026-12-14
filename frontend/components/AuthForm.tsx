"use client";

import { useState } from "react";
import { errorMessage, login, signup } from "@/lib/api";
import { card, errorText, input, primaryButton } from "./ui";

export default function AuthForm({ onAuthenticated }: { onAuthenticated: (token: string) => void }) {
  const [mode, setMode] = useState<"login" | "signup">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "signup") {
        await signup(email, password);
      }
      const { access_token } = await login(email, password);
      onAuthenticated(access_token);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto w-full max-w-md">
      <div className="mb-6 text-center">
        <h1 className="text-3xl font-bold">Bridge</h1>
        <p className="mt-2 text-stone-600 dark:text-stone-400">
          מדביקים שיחה, מבינים מה קורה בה, ומקבלים הצעות למה לכתוב הלאה. בלי ניחושים ובלי מניפולציות.
        </p>
      </div>
      <div className={card}>
        <h2 className="mb-4 text-xl font-semibold">{mode === "signup" ? "הרשמה" : "התחברות"}</h2>
        <form onSubmit={handleSubmit} className="flex flex-col gap-3">
          <label className="text-sm font-medium">
            אימייל
            <input
              type="email"
              required
              dir="ltr"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={`${input} mt-1`}
            />
          </label>
          <label className="text-sm font-medium">
            סיסמה {mode === "signup" && <span className="text-stone-500">(לפחות 8 תווים)</span>}
            <input
              type="password"
              required
              minLength={mode === "signup" ? 8 : 1}
              dir="ltr"
              autoComplete={mode === "signup" ? "new-password" : "current-password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`${input} mt-1`}
            />
          </label>
          {error && <p className={errorText}>{error}</p>}
          <button type="submit" disabled={submitting} className={primaryButton}>
            {submitting ? "רגע…" : mode === "signup" ? "יצירת חשבון" : "כניסה"}
          </button>
        </form>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "signup" ? "login" : "signup");
            setError(null);
          }}
          className="mt-4 text-sm text-rose-700 underline-offset-2 hover:underline dark:text-rose-400"
        >
          {mode === "signup" ? "כבר יש לך חשבון? להתחברות" : "אין לך חשבון? להרשמה"}
        </button>
      </div>
    </div>
  );
}
