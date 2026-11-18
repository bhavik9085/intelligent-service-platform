"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { useEffect, useMemo, useState } from "react";
import type { ConfirmedLocation } from "@/components/LocationPicker";
import {
  clearCustomerSession,
  customerAuthHeaders,
  loadCustomerSession,
  type CustomerSession,
} from "@/lib/customerSession";

const LocationPicker = dynamic(() => import("@/components/LocationPicker"), {
  ssr: false,
});

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const LEGACY_STORAGE_KEY = "matchsys.refinement.previousResponse";
const BRIEF_WIDTH = 380;
const BRIEF_PAD = 16;
const CHAT_GAP = 24;
const BRIEF_SLOT = BRIEF_WIDTH + BRIEF_PAD * 2;
const easeOut = [0.22, 1, 0.36, 1] as const;

type ParameterEntry = {
  value?: unknown;
  status?: string;
};

type RefinementSuccess = {
  status: "success";
  updated_request: {
    parameters?: Record<string, ParameterEntry | unknown>;
    service_specific_details?: Record<string, unknown>;
  };
  field_assessment?: {
    missing_mandatory?: string[];
    missing_conditional?: string[];
    missing_optional?: string[];
    ambiguous_parameters?: string[];
    missing_essential_information?: string[];
  };
  next_question?: { question: string | null };
  ui_actions?: { show_location_picker?: boolean };
  show_location_picker?: boolean;
  refinement_status: "refinement_in_progress" | "ready_for_review";
  ready_for_customer_review: boolean;
};

type ChatMessage = { role: string; text: string };

type StoredRequestDraft = {
  view: "home" | "chat";
  requestText: string;
  previousResponse: RefinementSuccess | null;
  chatHistory: ChatMessage[];
  confirmedLocation: ConfirmedLocation | null;
  briefHighlighted: boolean;
  /** Persisted after Find matching; chat history is kept for later weighting. */
  serviceRequestId?: string | null;
};

function draftStorageKey(userId: string): string {
  return `matchsys.request.draft.${userId}`;
}

function loadStoredDraft(userId: string): StoredRequestDraft | null {
  if (typeof window === "undefined") return null;
  // Drop the old global key so unfinished work is always user-scoped.
  window.localStorage.removeItem(LEGACY_STORAGE_KEY);

  const raw = window.localStorage.getItem(draftStorageKey(userId));
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as StoredRequestDraft;
    if (!parsed || (parsed.view !== "home" && parsed.view !== "chat")) {
      return null;
    }
    if (
      parsed.previousResponse &&
      parsed.previousResponse.status !== "success"
    ) {
      parsed.previousResponse = null;
    }
    if (!Array.isArray(parsed.chatHistory)) {
      parsed.chatHistory = [];
    }
    return parsed;
  } catch {
    window.localStorage.removeItem(draftStorageKey(userId));
    return null;
  }
}

function storeDraft(userId: string, draft: StoredRequestDraft) {
  window.localStorage.setItem(draftStorageKey(userId), JSON.stringify(draft));
}

function clearStoredDraft(userId: string) {
  window.localStorage.removeItem(draftStorageKey(userId));
}

const FIELD_ORDER = [
  "service_type",
  "service_description",
  "problem_statement",
  "requested_outcome",
  "location",
  "delivery_type",
  "timing",
  "budget",
  "urgency",
];

type SkillBrief = {
  name: string;
  score: number | null;
  reason: string;
};

type BriefRow = {
  key: string;
  label: string;
  value: string;
  skills?: SkillBrief[];
};

function formatSkillName(skill: string): string {
  const words = skill.replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
  if (!words) return skill;
  return words.replace(/\b\w/g, (char) => char.toUpperCase());
}

function asSkillList(value: unknown): SkillBrief[] | null {
  if (!Array.isArray(value) || value.length === 0) return null;
  const skills: SkillBrief[] = [];
  for (const item of value) {
    if (!item || typeof item !== "object" || Array.isArray(item)) return null;
    const record = item as Record<string, unknown>;
    if (typeof record.skill !== "string" || !record.skill.trim()) return null;
    const rawScore = record.relevance_score;
    const score =
      typeof rawScore === "number" && Number.isFinite(rawScore) ? rawScore : null;
    skills.push({
      name: formatSkillName(record.skill),
      score,
      reason: typeof record.reason === "string" ? record.reason.trim() : "",
    });
  }
  return skills;
}

function formatScalar(item: unknown): string {
  if (item == null || item === "") return "";
  if (typeof item === "string" || typeof item === "number" || typeof item === "boolean") {
    return String(item);
  }
  if (Array.isArray(item)) {
    return item.map(formatScalar).filter(Boolean).join(", ");
  }
  if (typeof item === "object") {
    const skill = asSkillList([item]);
    if (skill) {
      const entry = skill[0];
      return entry.score != null ? `${entry.name} (${entry.score})` : entry.name;
    }
    const obj = item as Record<string, unknown>;
    if (typeof obj.address === "string" && obj.address.trim()) return obj.address;
    return Object.entries(obj)
      .map(([field, nested]) => {
        const text = formatScalar(nested);
        return text ? `${field}: ${text}` : "";
      })
      .filter(Boolean)
      .join(" · ");
  }
  return "";
}

function parameterValue(entry: unknown): string {
  if (entry == null) return "";
  if (typeof entry !== "object" || Array.isArray(entry)) return formatScalar(entry);
  const record = entry as ParameterEntry & { status?: string };
  const status = record.status;
  const value = "value" in record ? record.value : entry;
  if (status && status !== "collected") {
    if (value == null || value === "") return "";
  }
  const skills = asSkillList(value);
  if (skills) {
    return skills
      .map((item) => (item.score != null ? `${item.name} (${item.score})` : item.name))
      .join(", ");
  }
  return formatScalar(value);
}

function parameterStatus(entry: unknown): string | undefined {
  if (!entry || typeof entry !== "object" || Array.isArray(entry)) return undefined;
  const status = (entry as ParameterEntry).status;
  return typeof status === "string" ? status : undefined;
}

function formatFieldLabel(key: string): string {
  return key.replace(/_/g, " ").toUpperCase();
}

function isParameterAvailable(
  key: string,
  entry: unknown,
  assessment: RefinementSuccess["field_assessment"]
): boolean {
  if ((assessment?.ambiguous_parameters ?? []).includes(key)) return false;
  const status = parameterStatus(entry);
  if (
    status === "not_collected" ||
    status === "unknown" ||
    status === "needs_clarification" ||
    status === "not_applicable"
  ) {
    return false;
  }
  return parameterValue(entry) !== "";
}

function isParameterRequired(
  key: string,
  entry: unknown,
  assessment: RefinementSuccess["field_assessment"]
): boolean {
  if (parameterStatus(entry) === "not_applicable") return false;
  if ((assessment?.missing_optional ?? []).includes(key)) return false;

  const requiredGap =
    (assessment?.missing_mandatory ?? []).includes(key) ||
    (assessment?.missing_conditional ?? []).includes(key) ||
    (assessment?.ambiguous_parameters ?? []).includes(key);

  if (requiredGap) return true;
  return isParameterAvailable(key, entry, assessment);
}

function buildBrief(response: RefinementSuccess | null): {
  rows: BriefRow[];
  progress: number;
} {
  if (!response) return { rows: [], progress: 0 };

  const parameters = response.updated_request?.parameters ?? {};
  const assessment = response.field_assessment;
  const keys = new Set(Object.keys(parameters));

  for (const key of [
    ...(assessment?.missing_mandatory ?? []),
    ...(assessment?.missing_conditional ?? []),
    ...(assessment?.ambiguous_parameters ?? []),
  ]) {
    if (key) keys.add(key);
  }

  const ordered = [...keys].sort((a, b) => {
    const ai = FIELD_ORDER.indexOf(a);
    const bi = FIELD_ORDER.indexOf(b);
    if (ai === -1 && bi === -1) return a.localeCompare(b);
    if (ai === -1) return 1;
    if (bi === -1) return -1;
    return ai - bi;
  });

  const rows: BriefRow[] = [];
  let required = 0;
  let available = 0;

  for (const key of ordered) {
    const entry = parameters[key];
    if (parameterStatus(entry) === "not_applicable") continue;

    const filled = isParameterAvailable(key, entry, assessment);
    if (isParameterRequired(key, entry, assessment)) {
      required += 1;
      if (filled) available += 1;
    }

    const rawValue =
      entry && typeof entry === "object" && !Array.isArray(entry) && "value" in entry
        ? (entry as ParameterEntry).value
        : entry;

    rows.push({
      key,
      label: formatFieldLabel(key),
      value: parameterValue(entry),
      skills: asSkillList(rawValue) ?? undefined,
    });
  }

  const progress = required === 0 ? 0 : Math.round((available / required) * 100);
  return { rows, progress };
}

function shouldShowLocationPicker(response: RefinementSuccess | null): boolean {
  if (!response) return false;
  if (typeof response.show_location_picker === "boolean") {
    return response.show_location_picker;
  }
  return Boolean(response.ui_actions?.show_location_picker);
}

function browserRuntimeContext(): { timezone: string; current_datetime: string } {
  return {
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    current_datetime: new Date().toISOString(),
  };
}

async function postRequest(
  customerMessage: string,
  previousResponse: RefinementSuccess | null,
  location: ConfirmedLocation | null = null
): Promise<RefinementSuccess> {
  const body: {
    customer_message: string;
    runtime_context: { timezone: string; current_datetime: string };
    previous_response?: RefinementSuccess;
    location?: ConfirmedLocation;
  } = {
    customer_message: customerMessage,
    runtime_context: browserRuntimeContext(),
  };
  if (previousResponse) {
    body.previous_response = previousResponse;
  }
  if (location) {
    body.location = location;
  }

  const res = await fetch(`${API_BASE}/request`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      typeof data.detail === "string"
        ? data.detail
        : "Something went wrong while refining your request.";
    throw new Error(detail);
  }
  if (!data || data.status !== "success") {
    throw new Error("The service returned an incomplete refinement response.");
  }
  return data as RefinementSuccess;
}

export default function CustomerRequestPage() {
  const router = useRouter();
  const [session, setSession] = useState<CustomerSession | null>(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [draftReady, setDraftReady] = useState(false);
  const [view, setView] = useState<"home" | "chat">("home");
  const [requestText, setRequestText] = useState("");
  const [previousResponse, setPreviousResponse] = useState<RefinementSuccess | null>(null);
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [replyText, setReplyText] = useState("");
  const [errorText, setErrorText] = useState<string | null>(null);
  const [confirmedLocation, setConfirmedLocation] =
    useState<ConfirmedLocation | null>(null);
  const [briefHighlighted, setBriefHighlighted] = useState(false);
  const [serviceRequestId, setServiceRequestId] = useState<string | null>(null);
  const [matchingRedirecting, setMatchingRedirecting] = useState(false);

  useEffect(() => {
    const existing = loadCustomerSession();
    if (!existing?.access_token) {
      router.replace("/");
      return;
    }
    setSession(existing);

    const draft = loadStoredDraft(existing.user_id);
    if (draft && (draft.chatHistory.length > 0 || draft.previousResponse)) {
      setView(draft.view === "chat" ? "chat" : "home");
      setRequestText(draft.requestText || "");
      setPreviousResponse(draft.previousResponse);
      setChatHistory(draft.chatHistory);
      setConfirmedLocation(draft.confirmedLocation);
      setBriefHighlighted(Boolean(draft.briefHighlighted));
      setServiceRequestId(draft.serviceRequestId || null);
      // Resume in-progress chats immediately after login / refresh.
      if (draft.chatHistory.length > 0 || draft.previousResponse) {
        setView("chat");
      }
    }
    setDraftReady(true);
    setCheckingAuth(false);
  }, [router]);

  useEffect(() => {
    if (!session?.user_id || !draftReady) return;
    if (view === "home" && !previousResponse && chatHistory.length === 0) {
      clearStoredDraft(session.user_id);
      return;
    }
    storeDraft(session.user_id, {
      view,
      requestText,
      previousResponse,
      chatHistory,
      confirmedLocation,
      briefHighlighted,
      serviceRequestId,
    });
  }, [
    session?.user_id,
    draftReady,
    view,
    requestText,
    previousResponse,
    chatHistory,
    confirmedLocation,
    briefHighlighted,
    serviceRequestId,
  ]);

  const parameters = previousResponse?.updated_request?.parameters || {};
  const isReady = previousResponse?.refinement_status === "ready_for_review";
  const showLocationPicker = shouldShowLocationPicker(previousResponse);
  const hasBrief = Boolean(previousResponse);
  const replyLocked = isLoading;
  const hasSavedDraft =
    Boolean(previousResponse) || chatHistory.length > 0;

  const brief = useMemo(() => buildBrief(previousResponse), [previousResponse]);

  const applyResponse = (
    data: RefinementSuccess,
    history: ChatMessage[],
    options?: { clearLocation?: boolean; serviceRequestId?: string | null }
  ) => {
    setPreviousResponse(data);
    setBriefHighlighted(data.refinement_status === "ready_for_review");
    const nextLocation =
      options?.clearLocation || !shouldShowLocationPicker(data)
        ? null
        : confirmedLocation;
    if (options?.clearLocation || !shouldShowLocationPicker(data)) {
      setConfirmedLocation(null);
    }
    const nextRequestId =
      options && "serviceRequestId" in options
        ? options.serviceRequestId ?? null
        : serviceRequestId;
    if (options && "serviceRequestId" in options) {
      setServiceRequestId(nextRequestId);
    }
    let nextHistory = history;
    const question = data.next_question?.question;
    if (question) {
      nextHistory = [...history, { role: "system", text: question }];
    } else if (data.refinement_status === "ready_for_review") {
      nextHistory = [
        ...history,
        {
          role: "system",
          text: "I have enough information to prepare your brief. Please review it on the right.",
        },
      ];
    }
    setChatHistory(nextHistory);

    if (session?.user_id) {
      storeDraft(session.user_id, {
        view: "chat",
        requestText,
        previousResponse: data,
        chatHistory: nextHistory,
        confirmedLocation: nextLocation,
        briefHighlighted: data.refinement_status === "ready_for_review",
        serviceRequestId: nextRequestId,
      });
    }
  };

  const handleStart = async (text: string) => {
    if (!text.trim() || isLoading || !session) return;

    clearStoredDraft(session.user_id);
    setPreviousResponse(null);
    setBriefHighlighted(false);
    setConfirmedLocation(null);
    setServiceRequestId(null);
    setErrorText(null);
    setRequestText(text);
    const history = [{ role: "user", text }];
    setChatHistory(history);
    setView("chat");
    setIsLoading(true);

    try {
      const data = await postRequest(text, null);
      applyResponse(data, history, {
        clearLocation: true,
        serviceRequestId: null,
      });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to start request";
      setErrorText(message);
      const failedHistory = [
        ...history,
        { role: "system", text: "I couldn't process that request. Please try again." },
      ];
      setChatHistory(failedHistory);
      storeDraft(session.user_id, {
        view: "chat",
        requestText: text,
        previousResponse: null,
        chatHistory: failedHistory,
        confirmedLocation: null,
        briefHighlighted: false,
        serviceRequestId: null,
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleReply = async () => {
    if (!replyText.trim() || isLoading || !session) return;

    const text = replyText;
    setReplyText("");
    setErrorText(null);
    const history = [...chatHistory, { role: "user", text }];
    setChatHistory(history);
    setIsLoading(true);

    const previous =
      previousResponse ||
      loadStoredDraft(session.user_id)?.previousResponse ||
      null;
    const locationToSend = confirmedLocation;

    try {
      const data = await postRequest(text, previous, locationToSend);
      applyResponse(data, history, { clearLocation: true });
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to send reply";
      setErrorText(message);
      const failedHistory = [
        ...history,
        {
          role: "system",
          text: "I couldn't update the request from that reply. Please try again.",
        },
      ];
      setChatHistory(failedHistory);
      storeDraft(session.user_id, {
        view: "chat",
        requestText,
        previousResponse: previous,
        chatHistory: failedHistory,
        confirmedLocation: locationToSend,
        briefHighlighted,
        serviceRequestId,
      });
    } finally {
      setIsLoading(false);
    }
  };

  const handleFindMatching = async () => {
    if (!session || !previousResponse || !isReady || matchingRedirecting) return;

    setMatchingRedirecting(true);
    setErrorText(null);

    try {
      let requestId = serviceRequestId;
      if (!requestId) {
        const res = await fetch(`${API_BASE}/requests/confirm`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...customerAuthHeaders(session),
          },
          body: JSON.stringify({
            raw_description: requestText || chatHistory.find((m) => m.role === "user")?.text || "Service request",
            previous_response: previousResponse,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          const detail =
            typeof data.detail === "string"
              ? data.detail
              : "Failed to confirm the request for matching.";
          throw new Error(detail);
        }
        requestId = String(data.request_id || "");
        if (!requestId) {
          throw new Error("Confirm response did not include a request id.");
        }
        setServiceRequestId(requestId);
        // Keep chatHistory in localStorage — needed later for parameter weightage.
        storeDraft(session.user_id, {
          view: "chat",
          requestText,
          previousResponse,
          chatHistory,
          confirmedLocation,
          briefHighlighted,
          serviceRequestId: requestId,
        });
      }
      router.push(`/matchings?request_id=${encodeURIComponent(requestId)}`);
    } catch (err) {
      const message =
        err instanceof Error ? err.message : "Failed to start matching";
      setErrorText(message);
      setMatchingRedirecting(false);
    }
  };

  const startNewRequest = () => {
    if (session?.user_id) {
      clearStoredDraft(session.user_id);
    }
    setPreviousResponse(null);
    setBriefHighlighted(false);
    setConfirmedLocation(null);
    setServiceRequestId(null);
    setChatHistory([]);
    setRequestText("");
    setReplyText("");
    setErrorText(null);
    setView("home");
  };

  const onSignOut = () => {
    // Keep the user-scoped draft so they can resume after signing back in.
    clearCustomerSession();
    router.replace("/");
  };

  if (checkingAuth || !session || !draftReady) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
        Checking session…
      </div>
    );
  }

  return (
    <div
      className={`bg-[#f3f7fa] font-sans text-slate-900 selection:bg-blue-100 ${
        view === "chat"
          ? "h-screen overflow-hidden flex flex-col"
          : "min-h-screen"
      }`}
    >
      <header className="flex items-center justify-between px-6 py-3 max-w-7xl mx-auto w-full shrink-0">
        {view === "chat" ? (
          <button
            onClick={startNewRequest}
            className="flex items-center gap-2 text-[15px] font-medium text-slate-600 hover:text-slate-900 transition-colors"
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
              <path d="M3 3v5h5" />
            </svg>
            Clear & start fresh
          </button>
        ) : (
          <span className="text-[15px] font-medium text-slate-500">Match System</span>
        )}
        <div className="flex items-center gap-4">
          <span className="hidden text-[14px] text-slate-500 sm:inline">
            {session.email}
          </span>
          <Link
            href="/customer/profile"
            className="text-[14px] font-medium text-slate-500 transition-colors hover:text-[#0064b9]"
          >
            Profile
          </Link>
          <button
            type="button"
            onClick={onSignOut}
            className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
          >
            Sign out
          </button>
        </div>
      </header>

      <main
        className={`max-w-7xl mx-auto w-full px-6 ${
          view === "chat" ? "flex-1 min-h-0 pt-1 pb-4" : "pt-6 pb-24"
        }`}
      >
        {view === "home" ? (
          <div className="max-w-7xl mx-auto">
            <h1 className="font-heading text-[4.1rem] leading-[1.05] font-semibold tracking-tight text-slate-900 mb-4">
              Tell us what you need.<br />
              <span className="text-[#0064b9]">We'll find who fits.</span>
            </h1>

            <p className="text-[18px] text-slate-600 mt-6 mb-8 max-w-[480px] leading-relaxed">
              Describe the job in plain words. We ask the right
              follow-up questions, then matches you with providers who
              fit your budget, timing, and must-haves.
            </p>

            {hasSavedDraft && (
              <div className="mb-8 flex flex-wrap items-center gap-3 rounded-[20px] border border-blue-100 bg-blue-50/70 px-5 py-4">
                <p className="flex-1 text-[15px] text-slate-700">
                  You have a saved request in progress.
                </p>
                <button
                  type="button"
                  onClick={() => setView("chat")}
                  className="rounded-2xl bg-[#0064b9] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700"
                >
                  Continue
                </button>
                <button
                  type="button"
                  onClick={startNewRequest}
                  className="rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-[14px] font-semibold text-slate-700 transition-colors hover:border-slate-300"
                >
                  Clear & start fresh
                </button>
              </div>
            )}

            <div className="max-w-3xl relative bg-white rounded-[24px] shadow-sm border border-slate-200/60 p-1 mb-10 focus-within:ring-2 focus-within:ring-blue-500/20 focus-within:border-blue-500 transition-all">
              <textarea
                className="w-full h-[140px] p-5 text-slate-700 bg-transparent resize-none outline-none placeholder:text-slate-400 text-[16px]"
                placeholder="e.g. I need someone to redo my kitchen before summer..."
                value={requestText}
                onChange={(e) => setRequestText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    handleStart(requestText);
                  }
                }}
              />
              <div className="absolute bottom-5 right-5">
                <button
                  onClick={() => handleStart(requestText)}
                  className={`w-9 h-9 rounded-full flex items-center justify-center transition-colors ${requestText.trim() ? "bg-[#0064b9] hover:bg-blue-700 text-white" : "bg-[#98BCEB] text-white cursor-not-allowed"}`}
                >
                  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M12 19V5M5 12l7-7 7 7" />
                  </svg>
                </button>
              </div>
            </div>

            <div className="mb-20">
              <p className="text-[14px] font-semibold text-slate-400 mb-5">Or start with an example</p>
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
                {[
                  "Our small bathroom in Denver needs a refresh. Nothing fancy, just new tile and a vanity.",
                  "Looking for a photographer for our 120-person wedding in Austin next spring.",
                  "We're a two-person startup and need a website plus a logo. Budget is tight.",
                  "I freelance and my taxes are a mess. Need someone to sort out this year's filing.",
                ].map((example, i) => (
                  <button
                    key={i}
                    onClick={() => handleStart(example)}
                    className="text-left p-6 bg-white border border-slate-200/60 rounded-[16px] text-slate-700 text-[15px] leading-[1.6] hover:border-slate-300 transition-colors hover:shadow-sm"
                  >
                    {example}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-8 pt-10 border-t border-slate-200/60">
              {[
                { step: "Step 1", title: "Say it your way", desc: "No forms or categories to pick. Just describe the job." },
                { step: "Step 2", title: "We fill in the gaps", desc: "A few quick questions turn your words into a clear brief." },
                { step: "Step 3", title: "Meet who fits", desc: "Ranked providers, with the reasons each one matches." },
              ].map((item, i) => (
                <div key={i}>
                  <div className="text-[14px] font-bold text-[#0064b9] mb-2">{item.step}</div>
                  <div className="text-[16px] font-bold text-slate-800 mb-2">{item.title}</div>
                  <div className="text-[15px] text-slate-600 leading-relaxed pr-4">{item.desc}</div>
                </div>
              ))}
            </div>
          </div>
        ) : (
          <div className="relative h-full min-h-0 overflow-visible">
            <motion.div
              className="absolute inset-y-0 flex h-full min-h-0 flex-col overflow-hidden rounded-[32px] bg-[#f3f7fa]"
              style={{ width: `calc(100% - ${BRIEF_SLOT + CHAT_GAP}px)` }}
              initial={false}
              animate={{
                left: hasBrief ? 0 : "50%",
                x: hasBrief ? 0 : "-50%",
              }}
              transition={{ duration: 0.7, ease: easeOut }}
            >
              <div className="chat-scroll flex-1 overflow-y-auto space-y-8 px-2 pt-1 pb-4 min-h-0">
                {chatHistory.map((msg, idx) => {
                  const isLatestSystem =
                    msg.role === "system" &&
                    idx === chatHistory.length - 1 &&
                    !isLoading;
                  return (
                    <div key={idx}>
                      <div className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
                        <div className={`${msg.role === "user" ? "bg-[#0064b9] text-white rounded-tr-sm" : "bg-white text-slate-700 border border-slate-200/60 rounded-tl-sm"} px-6 py-4 rounded-[24px] max-w-[80%] text-[16px] leading-relaxed shadow-sm`}>
                          {msg.text}
                        </div>
                      </div>
                      <AnimatePresence>
                        {isLatestSystem && showLocationPicker && (
                          <motion.div
                            key={`location-${idx}-${chatHistory.length}`}
                            className="mt-2 flex justify-start origin-top-left"
                            initial={{
                              opacity: 0,
                              clipPath: "inset(0 100% 100% 0)",
                              scale: 0.98,
                            }}
                            animate={{
                              opacity: 1,
                              clipPath: "inset(0 0 0 0)",
                              scale: 1,
                            }}
                            exit={{ opacity: 0 }}
                            transition={{
                              delay: 0.35,
                              duration: 0.7,
                              ease: easeOut,
                            }}
                          >
                            <LocationPicker
                              confirmed={confirmedLocation}
                              onConfirm={setConfirmedLocation}
                              onClear={() => setConfirmedLocation(null)}
                            />
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                  );
                })}

                {isLoading && (
                  <div className="flex items-center gap-3 text-slate-600 text-[15px] px-2">
                    <div className="flex gap-1.5">
                      <div className="w-1.5 h-1.5 bg-[#0064b9] rounded-full animate-bounce" style={{ animationDelay: "0ms" }}></div>
                      <div className="w-1.5 h-1.5 bg-[#0064b9] rounded-full animate-bounce" style={{ animationDelay: "150ms" }}></div>
                      <div className="w-1.5 h-1.5 bg-[#0064b9] rounded-full animate-bounce" style={{ animationDelay: "300ms" }}></div>
                    </div>
                    Reading your request
                  </div>
                )}
              </div>

              <div className="px-2 pt-2 pb-2">
                {errorText && (
                  <p className="text-[13px] text-red-600 px-2 pb-3">{errorText}</p>
                )}
                <div className={`relative bg-white rounded-[20px] shadow-sm border border-slate-200/60 p-2 flex-shrink-0 transition-all ${replyLocked ? "opacity-60" : "focus-within:ring-2 focus-within:ring-blue-500/20 focus-within:border-blue-500"}`}>
                  <input
                    type="text"
                    className="w-full py-3 pl-12 pr-14 text-slate-700 bg-transparent outline-none placeholder:text-slate-400 text-[16px] disabled:cursor-not-allowed"
                    placeholder="Reply in your own words..."
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    onFocus={() => setBriefHighlighted(false)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") handleReply();
                    }}
                    disabled={replyLocked}
                  />
                  <button
                    type="button"
                    onClick={handleReply}
                    disabled={replyLocked || !replyText.trim()}
                    aria-label="Send reply"
                    className={`absolute right-2.5 top-1/2 -translate-y-1/2 w-9 h-9 rounded-full flex items-center justify-center transition-colors disabled:cursor-not-allowed ${
                      replyText.trim() && !replyLocked
                        ? "bg-[#0064b9] hover:bg-blue-700 text-white"
                        : "bg-slate-100 text-slate-400"
                    }`}
                  >
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="m22 2-7 20-4-9-9-4Z" />
                      <path d="M22 2 11 13" />
                    </svg>
                  </button>
                </div>
              </div>
            </motion.div>

            <AnimatePresence>
              {hasBrief && (
                <motion.aside
                  key="brief-panel"
                  className="absolute inset-y-0 right-0 z-10 min-h-0 overflow-visible"
                  style={{ width: BRIEF_SLOT, padding: BRIEF_PAD }}
                  initial={{ x: "110%", opacity: 0 }}
                  animate={{ x: 0, opacity: 1 }}
                  exit={{ x: "110%", opacity: 0 }}
                  transition={{ duration: 0.7, ease: easeOut }}
                >
                  <motion.div
                    className="flex h-full origin-center flex-col overflow-hidden rounded-[24px] border border-slate-200/60 bg-white"
                    animate={{
                      scale: briefHighlighted ? 1.02 : 1,
                      boxShadow: briefHighlighted
                        ? "0 0 36px rgba(0, 100, 185, 0.32), 0 12px 28px rgba(0, 100, 185, 0.18)"
                        : "0 1px 2px rgba(15, 23, 42, 0.06)",
                    }}
                    transition={{ duration: 0.45, ease: easeOut }}
                  >
                    <div className="chat-scroll min-h-0 flex-1 overflow-y-auto px-8 py-10">
                      <div className="mb-5 flex items-center justify-between">
                        <div className="text-[11px] font-bold tracking-widest text-slate-400">YOUR BRIEF</div>
                        <div className="rounded-full bg-slate-100 px-3 py-1.5 text-[13px] font-semibold text-slate-600">
                          {isReady ? "Ready for review" : "Structuring your request..."}
                        </div>
                      </div>

                      <h2 className="font-heading mb-6 text-[23px] font-bold tracking-tight text-slate-900">
                        {parameterValue(parameters.service_type) || "Untitled request"}
                      </h2>

                      <div className="mb-[10px] h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                        <div className="h-full rounded-full bg-[#0064b9] transition-all duration-700 ease-in-out" style={{ width: `${brief.progress}%` }}></div>
                      </div>

                      <div className="mb-8 text-[13px] font-medium text-slate-600">
                        {brief.progress}% complete
                      </div>

                      <div className="space-y-6">
                        {brief.rows.map((field) => (
                          <div key={field.key} className={`border-b pb-3 ${field.value ? "border-solid border-slate-100" : "border-dashed border-slate-200"}`}>
                            <div className="mb-1.5 text-[12px] font-bold tracking-widest text-slate-700">{field.label}</div>
                            {field.skills?.length ? (
                              <ul className="space-y-3">
                                {field.skills.map((skill, index) => (
                                  <li key={`${skill.name}-${index}`}>
                                    <div className="flex items-baseline justify-between gap-3">
                                      <span className="text-[15px] text-slate-800">{skill.name}</span>
                                      {skill.score != null && (
                                        <span className="shrink-0 text-[12px] font-semibold tabular-nums text-slate-500">
                                          {skill.score}
                                        </span>
                                      )}
                                    </div>
                                    {skill.reason && (
                                      <p className="mt-0.5 text-[13px] leading-snug text-slate-500">
                                        {skill.reason}
                                      </p>
                                    )}
                                  </li>
                                ))}
                              </ul>
                            ) : (
                              <div className={`text-[15px] ${field.value ? "text-slate-800" : "text-slate-400"}`}>
                                {field.value || "Waiting to hear..."}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>

                      {isReady && (
                        <div className="mt-8 border-t border-slate-100 pt-6">
                          <p className="mb-4 text-[13px] leading-relaxed text-slate-500">
                            Review looks complete. Find matching providers for this request.
                          </p>
                          <button
                            type="button"
                            onClick={handleFindMatching}
                            disabled={matchingRedirecting}
                            className="w-full rounded-2xl bg-[#0064b9] px-5 py-3.5 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB]"
                          >
                            {matchingRedirecting ? "Opening matchings…" : "Find matching"}
                          </button>
                        </div>
                      )}
                    </div>
                  </motion.div>
                </motion.aside>
              )}
            </AnimatePresence>
          </div>
        )}
      </main>
    </div>
  );
}
