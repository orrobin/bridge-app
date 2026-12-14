"use client";

import { useEffect, useState } from "react";
import AuthForm from "@/components/AuthForm";
import ConsentForm from "@/components/ConsentForm";
import UploadForm from "@/components/UploadForm";
import ResultsView from "@/components/ResultsView";
import { secondaryButton } from "@/components/ui";
import { AnalyzeResponse, ApiError, analyze, deleteAccount, errorMessage, getMe } from "@/lib/api";

type Step = "loading" | "auth" | "consent" | "upload" | "analyzing" | "results";

const TOKEN_KEY = "bridge.token";

export default function Home() {
  const [step, setStep] = useState<Step>("loading");
  const [token, setToken] = useState<string | null>(null);
  const [email, setEmail] = useState<string | null>(null);
  const [result, setResult] = useState<AnalyzeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function enterWithToken(newToken: string) {
    try {
      const me = await getMe(newToken);
      localStorage.setItem(TOKEN_KEY, newToken);
      setToken(newToken);
      setEmail(me.email);
      setStep(me.has_current_consent ? "upload" : "consent");
    } catch {
      localStorage.removeItem(TOKEN_KEY);
      setStep("auth");
    }
  }

  useEffect(() => {
    // Returning users skip sign-in (and consent, if it's still current).
    const bootstrap = async () => {
      const saved = localStorage.getItem(TOKEN_KEY);
      if (saved) {
        await enterWithToken(saved);
      } else {
        setStep("auth");
      }
    };
    void bootstrap();
  }, []);

  function logout() {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setEmail(null);
    setResult(null);
    setError(null);
    setStep("auth");
  }

  async function handleDeleteAccount() {
    if (!token) return;
    if (!window.confirm("למחוק את החשבון וכל השיחות שהעלית? אי אפשר לבטל את זה.")) return;
    try {
      await deleteAccount(token);
      logout();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function handleUploaded(threadId: string) {
    setStep("analyzing");
    setError(null);
    try {
      const response = await analyze(token!, threadId);
      setResult(response);
      setStep("results");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        logout();
        return;
      }
      setError(errorMessage(err));
      setStep("upload");
    }
  }

  function startOver() {
    setResult(null);
    setError(null);
    setStep("upload");
  }

  return (
    <>
      {token && (
        <header className="border-b border-stone-200 dark:border-stone-800">
          <div className="mx-auto flex max-w-3xl items-center justify-between gap-3 px-4 py-3">
            <span className="text-lg font-bold">Bridge</span>
            <div className="flex items-center gap-2 text-sm">
              {email && (
                <span className="hidden text-stone-500 sm:inline" dir="ltr">
                  {email}
                </span>
              )}
              <button onClick={logout} className={secondaryButton}>
                יציאה
              </button>
              <button
                onClick={handleDeleteAccount}
                className="rounded-lg px-3 py-2 text-sm text-red-700 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950"
              >
                מחיקת חשבון
              </button>
            </div>
          </div>
        </header>
      )}

      <main className="flex flex-1 flex-col items-center justify-center px-4 py-10">
        {step === "loading" && <p className="text-stone-500">טוען…</p>}

        {step === "auth" && <AuthForm onAuthenticated={enterWithToken} />}

        {step === "consent" && token && (
          <ConsentForm token={token} onConsented={() => setStep("upload")} />
        )}

        {(step === "upload" || step === "analyzing") && token && (
          <div className="flex w-full flex-col items-center gap-4">
            <UploadForm token={token} disabled={step === "analyzing"} onUploaded={handleUploaded} />
            {step === "analyzing" && (
              <div className="flex items-center gap-2 text-stone-600 dark:text-stone-400" role="status">
                <span className="h-4 w-4 animate-spin rounded-full border-2 border-rose-600 border-t-transparent" />
                מנתח את השיחה. זה לוקח כמה שניות…
              </div>
            )}
            {error && (
              <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950 dark:text-red-200">
                {error}
              </p>
            )}
          </div>
        )}

        {step === "results" && result && <ResultsView result={result} onStartOver={startOver} />}
      </main>

      <footer className="px-4 pb-6 text-center text-xs leading-relaxed text-stone-500">
        Bridge הוא כלי עזר לתקשורת, לא טיפול ולא ייעוץ מקצועי. במצוקה אפשר לפנות לער&quot;ן בטלפון 1201,
        בכל שעה.
      </footer>
    </>
  );
}
