const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(
  path: string,
  options: RequestInit & { token?: string } = {}
): Promise<T> {
  const { token, headers, ...rest } = options;
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
  });
  } catch {
    throw new ApiError(0, "network");
  }

  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }));
    const detail =
      typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? "");
    throw new ApiError(response.status, detail || "Request failed");
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export function signup(email: string, password: string) {
  return request<{ id: string; email: string; is_active: boolean }>("/auth/signup", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function login(email: string, password: string) {
  return request<TokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export interface ConsentNotice {
  notice_version: string;
  notice_text: string;
}

export function getConsentNotice(lang = "he") {
  return request<ConsentNotice>(`/consent/notice?lang=${lang}`);
}

export interface Me {
  id: string;
  email: string;
  has_current_consent: boolean;
}

export function getMe(token: string) {
  return request<Me>("/auth/me", { token });
}

export function deleteAccount(token: string) {
  return request<void>("/auth/me", { method: "DELETE", token });
}

export function recordConsent(
  token: string,
  jurisdiction: string,
  isAdultConfirmed: boolean,
  otherPartyNoticeAck: boolean
) {
  return request("/consent", {
    method: "POST",
    token,
    body: JSON.stringify({
      jurisdiction,
      is_adult_confirmed: isAdultConfirmed,
      other_party_notice_ack: otherPartyNoticeAck,
    }),
  });
}

export interface RedactedTurn {
  speaker: string;
  text: string;
}

export interface UploadResponse {
  id: string;
  thread_id: string;
  turns: RedactedTurn[];
  expires_at: string;
}

export function uploadChat(token: string, rawText: string) {
  return request<UploadResponse>("/upload", {
    method: "POST",
    token,
    body: JSON.stringify({ raw_text: rawText }),
  });
}

export interface Hypothesis {
  claim: string;
  confidence: "low" | "medium" | "high";
  counter_evidence: string;
  citations: string[];
}

export interface EmotionalRead {
  read: string;
  confidence: "low" | "medium" | "high";
  counter_read: string;
}

export interface StrategyOption {
  message: string;
  reasoning: string;
  citations: string[];
  is_meeting_suggestion: boolean;
}

export interface StrategyOutput {
  options: StrategyOption[];
  disinterest_detected: boolean;
  mutual_signals_detected: boolean;
}

export interface SourceRef {
  id: string;
  title: string;
}

export interface AnalyzeResponse {
  safety_stopped: boolean;
  safety_message: string | null;
  safety_category: string | null;
  language: "he" | "en";
  total_turns: number;
  analyzed_turns: number;
  sources: SourceRef[];
  hypotheses: Hypothesis[];
  emotional_reads: EmotionalRead[];
  strategy: StrategyOutput | null;
}

export function analyze(token: string, threadId: string) {
  return request<AnalyzeResponse>("/analyze", {
    method: "POST",
    token,
    body: JSON.stringify({ thread_id: threadId, locale: "he" }),
  });
}

/** Turn an API error into a short Hebrew message for the screen. */
export function errorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) return "משהו השתבש. נסה שוב.";
  const detail = err.message.toLowerCase();
  if (err.status === 0) return "אין חיבור לשרת. בדוק את האינטרנט ונסה שוב.";
  if (err.status === 401) {
    return detail.includes("invalid email")
      ? "האימייל או הסיסמה לא נכונים."
      : "פג תוקף ההתחברות. התחבר שוב.";
  }
  if (err.status === 429) return "יותר מדי ניסיונות. חכה קצת ונסה שוב.";
  if (detail.includes("already registered")) return "האימייל הזה כבר רשום. נסה להתחבר.";
  if (err.status === 422 && detail.includes("two distinct")) {
    return "צריך שיחה עם לפחות שני משתתפים.";
  }
  if (err.status === 422 && detail.includes("string_too_long")) {
    return "השיחה ארוכה מדי. הדבק רק את החלק האחרון שלה.";
  }
  if (err.status === 422 && (detail.includes("speaker") || detail.includes("empty"))) {
    return "לא הצלחנו לזהות מי כתב כל הודעה. כל שורה צריכה להתחיל ב'שם: הודעה', או להדביק ייצוא מוואטסאפ.";
  }
  if (err.status === 422) return "משהו בטקסט לא תקין. בדוק ונסה שוב.";
  if (err.status === 403) return "צריך לאשר את התנאים לפני ניתוח.";
  if (err.status >= 500) return "תקלה בשרת. נסה שוב בעוד רגע.";
  return "משהו השתבש. נסה שוב.";
}
