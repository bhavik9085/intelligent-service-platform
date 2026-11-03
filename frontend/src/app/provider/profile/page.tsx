"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import type { ConfirmedLocation } from "@/components/LocationPicker";
import { reverseGeocodeAddress } from "@/lib/geoapify";
import {
  clearProviderSession,
  loadProviderSession,
  providerAuthHeaders,
  type ProviderSession,
} from "@/lib/providerSession";

const LocationPicker = dynamic(() => import("@/components/LocationPicker"), {
  ssr: false,
});

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const EXPERIENCE_STORAGE_KEY = "tandem.provider.capabilitiesResponse";

type DeliveryPreference = "in_person" | "remote" | "hybrid";

// Same values as parameter_keys.budget.allowed_values
type BudgetLevel = "low" | "medium" | "high";
const BUDGET_LEVELS: BudgetLevel[] = ["low", "medium", "high"];

type ExperienceSkill = {
  skill_name: string;
  years_experience?: number | null;
};

type ExperienceEntry = {
  category?: string | null;
  subcategory?: string | null;
  service_type: string;
  overall_years_experience?: number | null;
  experience_description?: string | null;
  skills?: ExperienceSkill[];
};

type CapabilitiesResponse = {
  status: "collecting" | "ready_for_review";
  experience: ExperienceEntry[];
  proposed_skills?: unknown[];
  next_question?: string | null;
  ready_for_provider_review?: boolean;
};

type AvailabilitySlot = {
  day_of_week: number;
  start_time: string;
  end_time: string;
  is_available: boolean;
  timezone?: string;
};

type DaySchedule = {
  day_of_week: number;
  label: string;
  enabled: boolean;
  start_time: string;
  end_time: string;
};

type UnavailabilityPeriod = {
  id: string;
  provider_id: string;
  start_datetime: string;
  end_datetime: string;
  timezone: string;
  reason?: string | null;
  created_at?: string | null;
};

type PresenceStatus = "available" | "busy" | "unavailable";

type PresenceStatusResponse = {
  status: PresenceStatus;
  reason?: string | null;
  unavailability_id?: string | null;
  booking_id?: string | null;
};

type BookingStatus =
  | "pending"
  | "confirmed"
  | "in_progress"
  | "awaiting_customer_confirmation"
  | "completed"
  | "cancelled"
  | "rejected";

type Booking = {
  id: string;
  provider_id: string;
  provider_name?: string | null;
  customer_id: string;
  customer_name?: string | null;
  request_id: string;
  request_description?: string | null;
  start_datetime?: string | null;
  end_datetime?: string | null;
  status: BookingStatus;
  created_at?: string | null;
  can_provider_complete: boolean;
  can_customer_complete: boolean;
  can_review: boolean;
  has_review: boolean;
};

function bookingStatusLabel(status: BookingStatus): string {
  switch (status) {
    case "in_progress":
      return "In progress";
    case "awaiting_customer_confirmation":
      return "Waiting for customer confirmation";
    case "completed":
      return "Completed";
    case "confirmed":
      return "Confirmed";
    default:
      return status.replaceAll("_", " ");
  }
}

type ProviderProfile = {
  id: string;
  user_id: string;
  full_name: string;
  bio?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  service_radius_km?: number | null;
  service_delivery_preference?: DeliveryPreference | null;
  preferred_budget_levels?: BudgetLevel[] | null;
  experience_data?: ExperienceEntry[] | null;
  availability?: AvailabilitySlot[] | null;
  is_active: boolean;
};

type ChatMessage = {
  role: "provider" | "system";
  text: string;
};

type SetupStep = "basics" | "experience" | "availability" | "done";

const WEEK_DAYS: { day_of_week: number; label: string }[] = [
  { day_of_week: 0, label: "Monday" },
  { day_of_week: 1, label: "Tuesday" },
  { day_of_week: 2, label: "Wednesday" },
  { day_of_week: 3, label: "Thursday" },
  { day_of_week: 4, label: "Friday" },
  { day_of_week: 5, label: "Saturday" },
  { day_of_week: 6, label: "Sunday" },
];

function browserTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

function toInputTime(value: string | undefined, fallback: string): string {
  if (!value) return fallback;
  const parts = value.split(":");
  if (parts.length < 2) return fallback;
  return `${parts[0].padStart(2, "0")}:${parts[1].padStart(2, "0")}`;
}

function defaultWeekSchedule(
  existing?: AvailabilitySlot[] | null
): DaySchedule[] {
  const byDay = new Map(
    (existing || []).map((slot) => [slot.day_of_week, slot])
  );
  return WEEK_DAYS.map(({ day_of_week, label }) => {
    const slot = byDay.get(day_of_week);
    return {
      day_of_week,
      label,
      enabled: slot ? slot.is_available : true,
      start_time: toInputTime(slot?.start_time, "10:00"),
      end_time: toInputTime(slot?.end_time, "17:00"),
    };
  });
}

function formatAvailabilityTime(value: string): string {
  const [h, m] = value.split(":");
  const hour = Number(h);
  if (Number.isNaN(hour)) return value;
  const suffix = hour >= 12 ? "PM" : "AM";
  const twelve = hour % 12 || 12;
  return `${twelve}:${(m || "00").slice(0, 2)} ${suffix}`;
}

function toDatetimeLocalValue(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function fromDatetimeLocalValue(local: string): string {
  const date = new Date(local);
  if (Number.isNaN(date.getTime())) {
    throw new Error("Invalid date or time");
  }
  return date.toISOString();
}

function formatUnavailabilityRange(startIso: string, endIso: string): string {
  const start = new Date(startIso);
  const end = new Date(endIso);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) {
    return `${startIso} – ${endIso}`;
  }
  const opts: Intl.DateTimeFormatOptions = {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  };
  return `${start.toLocaleString(undefined, opts)} – ${end.toLocaleString(undefined, opts)}`;
}

function presenceLabel(status: PresenceStatus): string {
  if (status === "unavailable") return "Unavailable";
  if (status === "busy") return "Busy";
  return "Available";
}

function presenceStyles(status: PresenceStatus): string {
  if (status === "unavailable") {
    return "bg-slate-200 text-slate-700";
  }
  if (status === "busy") {
    return "bg-amber-100 text-amber-800";
  }
  return "bg-emerald-100 text-emerald-800";
}

const DELIVERY_OPTIONS: {
  value: DeliveryPreference;
  label: string;
  desc: string;
}[] = [
  {
    value: "in_person",
    label: "In person",
    desc: "You travel to the customer or they come to you.",
  },
  {
    value: "hybrid",
    label: "Hybrid",
    desc: "You offer both on-site and remote work.",
  },
  {
    value: "remote",
    label: "Remote",
    desc: "You work fully online — no service area needed.",
  },
];

const BUDGET_OPTIONS: {
  value: BudgetLevel;
  label: string;
  desc: string;
}[] = [
  {
    value: "low",
    label: "Low",
    desc: "Cost-sensitive or entry-level jobs.",
  },
  {
    value: "medium",
    label: "Medium",
    desc: "Standard-scope jobs with typical budgets.",
  },
  {
    value: "high",
    label: "High",
    desc: "Premium or complex higher-budget jobs.",
  },
];

const INTRO_QUESTION =
  "Describe your professional experience, the services you provide, the technologies or skills you use, and how long you have worked with them.";

function needsLocation(preference: DeliveryPreference | "") {
  return preference === "in_person" || preference === "hybrid";
}

function formatDelivery(value: string | null | undefined) {
  if (!value) return "—";
  return value.replace(/_/g, " ");
}

function normalizeBudgetLevels(
  values: string[] | null | undefined
): BudgetLevel[] {
  const allowed = new Set<string>(BUDGET_LEVELS);
  const seen = new Set(
    (values || [])
      .map((value) => String(value || "").trim().toLowerCase())
      .filter((value) => allowed.has(value))
  );
  return BUDGET_LEVELS.filter((level) => seen.has(level));
}

function formatBudgetLevels(values: string[] | null | undefined) {
  const levels = normalizeBudgetLevels(values);
  if (levels.length === 0) return "—";
  if (levels.length === BUDGET_LEVELS.length) return "All";
  return levels.map((level) => level[0].toUpperCase() + level.slice(1)).join(", ");
}

function errorMessage(data: unknown, fallback: string) {
  if (!data || typeof data !== "object") return fallback;
  const detail = (data as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((item) =>
        item && typeof item === "object" && "msg" in item
          ? String((item as { msg?: string }).msg)
          : ""
      )
      .filter(Boolean)
      .join(" ");
  }
  return fallback;
}

function loadStoredCapabilities(): CapabilitiesResponse | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(EXPERIENCE_STORAGE_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as CapabilitiesResponse;
    if (
      parsed &&
      (parsed.status === "collecting" || parsed.status === "ready_for_review")
    ) {
      return parsed;
    }
  } catch {
    window.localStorage.removeItem(EXPERIENCE_STORAGE_KEY);
  }
  return null;
}

function storeCapabilities(response: CapabilitiesResponse) {
  window.localStorage.setItem(EXPERIENCE_STORAGE_KEY, JSON.stringify(response));
}

function clearStoredCapabilities() {
  window.localStorage.removeItem(EXPERIENCE_STORAGE_KEY);
}

function ExperienceSummary({ experience }: { experience: ExperienceEntry[] }) {
  if (!experience.length) {
    return <p className="text-[15px] text-slate-500">No experience saved yet.</p>;
  }
  return (
    <div className="space-y-4">
      {experience.map((entry) => (
        <div
          key={entry.service_type}
          className="rounded-2xl border border-slate-200/70 bg-slate-50/80 px-5 py-4"
        >
          <p className="text-[15px] font-semibold text-slate-900">
            {entry.service_type}
            {entry.overall_years_experience != null
              ? ` · ${entry.overall_years_experience} yrs`
              : ""}
          </p>
          {(entry.category || entry.subcategory) && (
            <p className="mt-1 text-[13px] text-slate-500">
              {[entry.category, entry.subcategory].filter(Boolean).join(" / ")}
            </p>
          )}
          {entry.experience_description && (
            <p className="mt-2 text-[14px] leading-relaxed text-slate-600">
              {entry.experience_description}
            </p>
          )}
          {(entry.skills || []).length > 0 && (
            <ul className="mt-3 space-y-1">
              {(entry.skills || []).map((skill) => (
                <li
                  key={`${entry.service_type}-${skill.skill_name}`}
                  className="text-[14px] text-slate-700"
                >
                  {skill.skill_name}
                  {skill.years_experience != null
                    ? ` · ${skill.years_experience} yrs`
                    : ""}
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </div>
  );
}

export default function ProviderProfilePage() {
  const router = useRouter();
  const [session, setSession] = useState<ProviderSession | null>(null);
  const [profile, setProfile] = useState<ProviderProfile | null>(null);
  const [setupStep, setSetupStep] = useState<SetupStep>("basics");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [fullName, setFullName] = useState("");
  const [bio, setBio] = useState("");
  const [delivery, setDelivery] = useState<DeliveryPreference | "">("");
  const [budgetLevels, setBudgetLevels] = useState<BudgetLevel[]>([]);
  const [location, setLocation] = useState<ConfirmedLocation | null>(null);
  const [radiusKm, setRadiusKm] = useState("");

  const [capabilities, setCapabilities] = useState<CapabilitiesResponse | null>(
    null
  );
  const [chatHistory, setChatHistory] = useState<ChatMessage[]>([
    { role: "system", text: INTRO_QUESTION },
  ]);
  const [message, setMessage] = useState("");
  const [sending, setSending] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const [timezone, setTimezone] = useState(browserTimezone);
  const [weekSchedule, setWeekSchedule] = useState<DaySchedule[]>(() =>
    defaultWeekSchedule()
  );
  const [savingAvailability, setSavingAvailability] = useState(false);
  const [resolvedAddress, setResolvedAddress] = useState<string | null>(null);
  const [resolvingAddress, setResolvingAddress] = useState(false);

  const [presence, setPresence] = useState<PresenceStatusResponse | null>(null);
  const [unavailabilities, setUnavailabilities] = useState<
    UnavailabilityPeriod[]
  >([]);
  const [unavailStart, setUnavailStart] = useState("");
  const [unavailEnd, setUnavailEnd] = useState("");
  const [unavailReason, setUnavailReason] = useState("");
  const [editingUnavailId, setEditingUnavailId] = useState<string | null>(null);
  const [savingUnavail, setSavingUnavail] = useState(false);
  const [deletingUnavailId, setDeletingUnavailId] = useState<string | null>(
    null
  );
  const [unavailError, setUnavailError] = useState<string | null>(null);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [bookingsError, setBookingsError] = useState<string | null>(null);
  const [completingBookingId, setCompletingBookingId] = useState<string | null>(
    null
  );

  const resolveSetupStep = (loaded: ProviderProfile): SetupStep => {
    if (!loaded.experience_data?.length) return "experience";
    if (!loaded.availability?.length) return "availability";
    return "done";
  };

  const resetUnavailabilityForm = () => {
    setEditingUnavailId(null);
    setUnavailStart("");
    setUnavailEnd("");
    setUnavailReason("");
    setUnavailError(null);
  };

  const loadBookings = async (auth: ProviderSession) => {
    setBookingsError(null);
    const res = await fetch(`${API_BASE}/providers/me/bookings`, {
      headers: providerAuthHeaders(auth),
    });
    if (res.status === 401 || res.status === 403) {
      clearProviderSession();
      router.replace("/");
      return;
    }
    const data = await res.json().catch(() => ([]));
    if (!res.ok) {
      setBookingsError(
        typeof data?.detail === "string"
          ? data.detail
          : "Failed to load services"
      );
      return;
    }
    setBookings(Array.isArray(data) ? (data as Booking[]) : []);
  };

  const loadUnavailabilityAndStatus = async (auth: ProviderSession) => {
    const [statusRes, listRes] = await Promise.all([
      fetch(`${API_BASE}/providers/me/status`, {
        headers: providerAuthHeaders(auth),
      }),
      fetch(`${API_BASE}/providers/me/unavailability`, {
        headers: providerAuthHeaders(auth),
      }),
    ]);

    if (statusRes.status === 401 || listRes.status === 401) {
      clearProviderSession();
      router.replace("/");
      return;
    }

    if (statusRes.ok) {
      const statusData = (await statusRes.json()) as PresenceStatusResponse;
      setPresence(statusData);
    }

    if (listRes.ok) {
      const listData = (await listRes.json()) as UnavailabilityPeriod[];
      setUnavailabilities(Array.isArray(listData) ? listData : []);
    }

    await loadBookings(auth);
  };

  const onProviderCompleteBooking = async (bookingId: string) => {
    if (!session) return;
    setCompletingBookingId(bookingId);
    setBookingsError(null);
    try {
      const res = await fetch(
        `${API_BASE}/providers/me/bookings/${bookingId}/complete`,
        {
          method: "POST",
          headers: providerAuthHeaders(session),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to mark service complete"
        );
      }
      await loadUnavailabilityAndStatus(session);
    } catch (err) {
      setBookingsError(
        err instanceof Error ? err.message : "Failed to mark service complete"
      );
    } finally {
      setCompletingBookingId(null);
    }
  };

  const resolveProfileAddress = async (loaded: ProviderProfile) => {
    if (
      loaded.latitude == null ||
      loaded.longitude == null ||
      loaded.service_delivery_preference === "remote"
    ) {
      setResolvedAddress(null);
      setResolvingAddress(false);
      return null;
    }

    setResolvingAddress(true);
    try {
      const address = await reverseGeocodeAddress(
        loaded.latitude,
        loaded.longitude
      );
      setResolvedAddress(address);
      return address;
    } catch {
      const fallback = `${loaded.latitude.toFixed(5)}, ${loaded.longitude.toFixed(5)}`;
      setResolvedAddress(fallback);
      return fallback;
    } finally {
      setResolvingAddress(false);
    }
  };

  const prefillBasicsFromProfile = (
    loaded: ProviderProfile,
    address?: string | null
  ) => {
    setFullName(loaded.full_name || "");
    setBio(loaded.bio || "");
    setDelivery(loaded.service_delivery_preference || "");
    setBudgetLevels(normalizeBudgetLevels(loaded.preferred_budget_levels));
    setRadiusKm(
      loaded.service_radius_km != null ? String(loaded.service_radius_km) : ""
    );
    if (
      loaded.latitude != null &&
      loaded.longitude != null &&
      loaded.service_delivery_preference !== "remote"
    ) {
      setLocation({
        latitude: loaded.latitude,
        longitude: loaded.longitude,
        address:
          address ||
          `${loaded.latitude.toFixed(5)}, ${loaded.longitude.toFixed(5)}`,
        location_confirmed: true,
      });
    } else {
      setLocation(null);
    }
  };

  const resetExperienceDraft = () => {
    clearStoredCapabilities();
    setCapabilities(null);
    setChatHistory([{ role: "system", text: INTRO_QUESTION }]);
    setMessage("");
    setError(null);
  };

  useEffect(() => {
    const existing = loadProviderSession();
    if (!existing) {
      router.replace("/");
      return;
    }
    setSession(existing);

    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_BASE}/providers/me/profile`, {
          headers: providerAuthHeaders(existing),
        });
        if (cancelled) return;
        if (res.status === 404) {
          setProfile(null);
          setSetupStep("basics");
          return;
        }
        if (res.status === 401) {
          clearProviderSession();
          router.replace("/");
          return;
        }
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(errorMessage(data, "Could not load profile"));
        }
        const loaded = data as ProviderProfile;
        setProfile(loaded);
        const address = await resolveProfileAddress(loaded);
        if (cancelled) return;
        prefillBasicsFromProfile(loaded, address);
        setTimezone(loaded.availability?.[0]?.timezone || browserTimezone());
        setWeekSchedule(defaultWeekSchedule(loaded.availability));
        const nextStep = resolveSetupStep(loaded);
        setSetupStep(nextStep);
        if (nextStep === "done") {
          await loadUnavailabilityAndStatus(existing);
          if (cancelled) return;
        }
        if (nextStep === "experience") {
          const stored = loadStoredCapabilities();
          if (stored) {
            setCapabilities(stored);
            if (stored.status === "ready_for_review") {
              setChatHistory([
                { role: "system", text: INTRO_QUESTION },
                {
                  role: "system",
                  text: "Please review the extracted experience below and confirm it.",
                },
              ]);
            } else if (stored.next_question) {
              setChatHistory([
                { role: "system", text: INTRO_QUESTION },
                { role: "system", text: stored.next_question },
              ]);
            }
          }
        } else {
          clearStoredCapabilities();
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Could not load profile");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [router]);

  const allBudgetsSelected =
    budgetLevels.length === BUDGET_LEVELS.length &&
    BUDGET_LEVELS.every((level) => budgetLevels.includes(level));

  const toggleBudgetLevel = (level: BudgetLevel) => {
    setBudgetLevels((current) =>
      current.includes(level)
        ? current.filter((item) => item !== level)
        : normalizeBudgetLevels([...current, level])
    );
  };

  const toggleAllBudgets = () => {
    setBudgetLevels(allBudgetsSelected ? [] : [...BUDGET_LEVELS]);
  };

  const canContinue =
    fullName.trim().length > 0 &&
    delivery !== "" &&
    budgetLevels.length > 0 &&
    (!needsLocation(delivery) ||
      (location != null && Number(radiusKm) > 0));

  const onSaveBasics = async (event: FormEvent) => {
    event.preventDefault();
    if (!session || !canContinue || delivery === "") return;

    setSaving(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        full_name: fullName.trim(),
        bio: bio.trim() || null,
        service_delivery_preference: delivery,
        preferred_budget_levels: budgetLevels,
      };
      if (needsLocation(delivery) && location) {
        body.latitude = location.latitude;
        body.longitude = location.longitude;
        body.service_radius_km = Number(radiusKm);
      }

      const res = await fetch(`${API_BASE}/providers/me/profile/basics`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...providerAuthHeaders(session),
        },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(errorMessage(data, "Could not save profile"));
      }
      const saved = data as ProviderProfile;
      setProfile(saved);
      const address =
        location?.address || (await resolveProfileAddress(saved));
      prefillBasicsFromProfile(saved, address);
      if (location?.address) {
        setResolvedAddress(location.address);
      }
      setWeekSchedule(defaultWeekSchedule(saved.availability));
      const nextStep = resolveSetupStep(saved);
      setSetupStep(nextStep);
      if (nextStep === "experience" && !capabilities) {
        resetExperienceDraft();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile");
    } finally {
      setSaving(false);
    }
  };

  const onBackToBasics = () => {
    if (profile) {
      prefillBasicsFromProfile(profile, resolvedAddress);
    }
    setError(null);
    setSetupStep("basics");
  };

  const onStartExperienceOver = () => {
    resetExperienceDraft();
  };

  const onSendExperience = async (event: FormEvent) => {
    event.preventDefault();
    if (!session || !message.trim() || sending) return;

    const text = message.trim();
    setMessage("");
    setError(null);
    setSending(true);
    setChatHistory((prev) => [...prev, { role: "provider", text }]);

    try {
      const res = await fetch(`${API_BASE}/providers/me/capabilities`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...providerAuthHeaders(session),
        },
        body: JSON.stringify({
          provider_message: text,
          previous_response: capabilities,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(errorMessage(data, "Could not process experience"));
      }

      const next = data as CapabilitiesResponse;
      setCapabilities(next);
      storeCapabilities(next);

      if (next.status === "ready_for_review") {
        setChatHistory((prev) => [
          ...prev,
          {
            role: "system",
            text: "Please review the extracted experience below and confirm it.",
          },
        ]);
      } else if (next.next_question) {
        setChatHistory((prev) => [
          ...prev,
          { role: "system", text: next.next_question as string },
        ]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not process experience"
      );
    } finally {
      setSending(false);
    }
  };

  const onConfirmExperience = async () => {
    if (!session || !capabilities?.experience?.length) return;
    setConfirming(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/providers/me/experience/confirm`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...providerAuthHeaders(session),
        },
        body: JSON.stringify({ experience: capabilities.experience }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(errorMessage(data, "Could not save experience"));
      }
      const saved = data as ProviderProfile;
      setProfile(saved);
      clearStoredCapabilities();
      setCapabilities(null);
      setWeekSchedule(defaultWeekSchedule(saved.availability));
      setSetupStep(resolveSetupStep(saved) === "done" ? "done" : "availability");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save experience");
    } finally {
      setConfirming(false);
    }
  };

  const onSaveAvailability = async (event: FormEvent) => {
    event.preventDefault();
    if (!session) return;

    const enabled = weekSchedule.filter((day) => day.enabled);
    if (!enabled.length) {
      setError("Select at least one available day.");
      return;
    }
    for (const day of enabled) {
      if (day.start_time >= day.end_time) {
        setError(`${day.label}: start time must be before end time.`);
        return;
      }
    }

    setSavingAvailability(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/providers/me/availability`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...providerAuthHeaders(session),
        },
        body: JSON.stringify({
          timezone,
          slots: weekSchedule.map((day) => ({
            day_of_week: day.day_of_week,
            start_time: day.start_time,
            end_time: day.end_time,
            is_available: day.enabled,
          })),
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(errorMessage(data, "Could not save availability"));
      }
      const saved = data as ProviderProfile;
      setProfile(saved);
      setWeekSchedule(defaultWeekSchedule(saved.availability));
      setTimezone(saved.availability?.[0]?.timezone || timezone);
      setSetupStep("done");
      await loadUnavailabilityAndStatus(session);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not save availability"
      );
    } finally {
      setSavingAvailability(false);
    }
  };

  const onEditUnavailability = (period: UnavailabilityPeriod) => {
    setEditingUnavailId(period.id);
    setUnavailStart(toDatetimeLocalValue(period.start_datetime));
    setUnavailEnd(toDatetimeLocalValue(period.end_datetime));
    setUnavailReason(period.reason || "");
    setUnavailError(null);
  };

  const onSaveUnavailability = async (event: FormEvent) => {
    event.preventDefault();
    if (!session || savingUnavail) return;

    if (!unavailStart || !unavailEnd) {
      setUnavailError("Choose both a start and end date & time.");
      return;
    }

    let startIso: string;
    let endIso: string;
    try {
      startIso = fromDatetimeLocalValue(unavailStart);
      endIso = fromDatetimeLocalValue(unavailEnd);
    } catch {
      setUnavailError("Invalid date or time.");
      return;
    }

    if (new Date(endIso) <= new Date(startIso)) {
      setUnavailError("End must be after start.");
      return;
    }

    setSavingUnavail(true);
    setUnavailError(null);
    try {
      const url = editingUnavailId
        ? `${API_BASE}/providers/me/unavailability/${editingUnavailId}`
        : `${API_BASE}/providers/me/unavailability`;
      const res = await fetch(url, {
        method: editingUnavailId ? "PUT" : "POST",
        headers: {
          "Content-Type": "application/json",
          ...providerAuthHeaders(session),
        },
        body: JSON.stringify({
          start_datetime: startIso,
          end_datetime: endIso,
          timezone: browserTimezone(),
          reason: unavailReason.trim() || null,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          errorMessage(data, "Could not save unavailability period")
        );
      }
      resetUnavailabilityForm();
      await loadUnavailabilityAndStatus(session);
    } catch (err) {
      setUnavailError(
        err instanceof Error
          ? err.message
          : "Could not save unavailability period"
      );
    } finally {
      setSavingUnavail(false);
    }
  };

  const onDeleteUnavailability = async (id: string) => {
    if (!session || deletingUnavailId) return;
    setDeletingUnavailId(id);
    setUnavailError(null);
    try {
      const res = await fetch(
        `${API_BASE}/providers/me/unavailability/${id}`,
        {
          method: "DELETE",
          headers: providerAuthHeaders(session),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401) {
        clearProviderSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          errorMessage(data, "Could not delete unavailability period")
        );
      }
      if (editingUnavailId === id) {
        resetUnavailabilityForm();
      }
      await loadUnavailabilityAndStatus(session);
    } catch (err) {
      setUnavailError(
        err instanceof Error
          ? err.message
          : "Could not delete unavailability period"
      );
    } finally {
      setDeletingUnavailId(null);
    }
  };

  const onSignOut = () => {
    clearProviderSession();
    router.replace("/");
  };

  if (!session || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
        Loading profile…
      </div>
    );
  }

  const readyForReview =
    capabilities?.status === "ready_for_review" ||
    capabilities?.ready_for_provider_review === true;
  const hasExtraction =
    Boolean(capabilities?.experience?.length) || chatHistory.length > 1;

  return (
    <div className="min-h-screen bg-[#f3f7fa] font-sans text-slate-900 selection:bg-blue-100">
      <header className="mx-auto flex w-full max-w-3xl items-center justify-between px-6 py-5">
        <Link
          href="/"
          className="text-[15px] font-medium text-slate-500 transition-colors hover:text-slate-800"
        >
          Tandem
        </Link>
        <div className="flex items-center gap-4">
          <span className="hidden text-[14px] text-slate-500 sm:inline">
            {session.email}
          </span>
          <button
            type="button"
            onClick={onSignOut}
            className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
          >
            Sign out
          </button>
        </div>
      </header>

      <main className="mx-auto w-full max-w-3xl px-6 pb-20 pt-4">
        {setupStep === "basics" ? (
          <div>
            {profile && (
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setSetupStep(resolveSetupStep(profile));
                }}
                className="mb-6 text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                ← Back
              </button>
            )}
            <p className="text-[14px] font-semibold text-[#0064b9]">
              Step 1 of profile setup
            </p>
            <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
              Create your{" "}
              <span className="text-[#0064b9]">provider profile</span>
            </h1>
            <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-slate-600">
              Tell customers who you are, how you work, and — if you serve people
              on site — where you cover.
            </p>

            <form
              onSubmit={onSaveBasics}
              className="mt-10 space-y-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm"
            >
              <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Full name
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                  placeholder="Your name or business name"
                />
              </label>

              <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Bio
                <textarea
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  rows={4}
                  className="mt-2 w-full resize-none rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                  placeholder="A short description of what you do and who you help."
                />
              </label>

              <fieldset>
                <legend className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Service delivery
                </legend>
                <div className="mt-3 grid gap-3 sm:grid-cols-3">
                  {DELIVERY_OPTIONS.map((option) => {
                    const selected = delivery === option.value;
                    return (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => {
                          setDelivery(option.value);
                          if (option.value === "remote") {
                            setLocation(null);
                            setRadiusKm("");
                          }
                        }}
                        className={`rounded-2xl border px-4 py-4 text-left transition-colors ${
                          selected
                            ? "border-[#0064b9] bg-blue-50/70 ring-2 ring-[#0064b9]/15"
                            : "border-slate-200 hover:border-slate-300"
                        }`}
                      >
                        <div className="text-[15px] font-semibold text-slate-900">
                          {option.label}
                        </div>
                        <div className="mt-1 text-[13px] leading-snug text-slate-500">
                          {option.desc}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </fieldset>

              <fieldset>
                <legend className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Preferred job budget levels
                </legend>
                <p className="mt-1 text-[14px] text-slate-500">
                  Choose the budget levels you prefer to take, using the same
                  low / medium / high scale as customer requests. Select All if
                  you are open to every level.
                </p>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <button
                    type="button"
                    onClick={toggleAllBudgets}
                    className={`rounded-2xl border px-4 py-4 text-left transition-colors sm:col-span-2 ${
                      allBudgetsSelected
                        ? "border-[#0064b9] bg-blue-50/70 ring-2 ring-[#0064b9]/15"
                        : "border-slate-200 hover:border-slate-300"
                    }`}
                  >
                    <div className="text-[15px] font-semibold text-slate-900">
                      All
                    </div>
                    <div className="mt-1 text-[13px] leading-snug text-slate-500">
                      Open to low, medium, and high budget jobs.
                    </div>
                  </button>
                  {BUDGET_OPTIONS.map((option) => {
                    const selected = budgetLevels.includes(option.value);
                    return (
                      <button
                        key={option.value}
                        type="button"
                        onClick={() => toggleBudgetLevel(option.value)}
                        className={`rounded-2xl border px-4 py-4 text-left transition-colors ${
                          selected
                            ? "border-[#0064b9] bg-blue-50/70 ring-2 ring-[#0064b9]/15"
                            : "border-slate-200 hover:border-slate-300"
                        }`}
                      >
                        <div className="text-[15px] font-semibold text-slate-900">
                          {option.label}
                        </div>
                        <div className="mt-1 text-[13px] leading-snug text-slate-500">
                          {option.desc}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </fieldset>

              {needsLocation(delivery) && (
                <div className="space-y-4 border-t border-slate-100 pt-8">
                  <div>
                    <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                      Base location
                    </p>
                    <p className="mt-1 text-[14px] text-slate-500">
                      Confirm where you operate from. Required for in-person and hybrid.
                    </p>
                    <LocationPicker
                      confirmed={location}
                      onConfirm={setLocation}
                      onClear={() => setLocation(null)}
                      helperText="Search or tap the map to set your base location, then confirm it."
                      lockedHelperText="Location confirmed. You can change it if needed."
                    />
                  </div>

                  <label className="block max-w-xs text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                    Coverage radius (km)
                    <input
                      type="number"
                      min={0.1}
                      step={0.1}
                      required
                      value={radiusKm}
                      onChange={(e) => setRadiusKm(e.target.value)}
                      className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                      placeholder="e.g. 25"
                    />
                  </label>
                </div>
              )}

              {error && (
                <p className="rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={!canContinue || saving}
                className="w-full rounded-2xl bg-[#0064b9] px-4 py-3.5 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB] sm:w-auto sm:min-w-[200px]"
              >
                {saving ? "Saving…" : "Continue"}
              </button>
            </form>
          </div>
        ) : setupStep === "experience" ? (
          <div>
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={onBackToBasics}
                className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                ← Back to profile details
              </button>
              {hasExtraction && (
                <button
                  type="button"
                  onClick={onStartExperienceOver}
                  disabled={sending || confirming}
                  className="text-[14px] font-medium text-slate-500 transition-colors hover:text-red-600 disabled:opacity-50"
                >
                  Clear & start over
                </button>
              )}
            </div>
            <p className="text-[14px] font-semibold text-[#0064b9]">
              Step 2 of profile setup
            </p>
            <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
              Your{" "}
              <span className="text-[#0064b9]">experience & skills</span>
            </h1>
            <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-slate-600">
              Write freely — we extract the services and skills, ask only for
              what is missing, and save once you confirm.
            </p>

            <div className="mt-10 space-y-4 rounded-[24px] border border-slate-200/60 bg-white p-6 shadow-sm sm:p-8">
              <div className="space-y-4">
                {chatHistory.map((msg, index) => (
                  <div
                    key={`${msg.role}-${index}`}
                    className={`flex ${msg.role === "provider" ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[90%] rounded-2xl px-4 py-3 text-[15px] leading-relaxed ${
                        msg.role === "provider"
                          ? "bg-[#0064b9] text-white"
                          : "bg-slate-100 text-slate-800"
                      }`}
                    >
                      {msg.text}
                    </div>
                  </div>
                ))}
                {sending && (
                  <p className="text-[14px] text-slate-500">Analyzing…</p>
                )}
              </div>

              {capabilities && capabilities.experience.length > 0 && (
                <div className="border-t border-slate-100 pt-6">
                  <p className="mb-3 text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                    Extracted so far
                  </p>
                  <ExperienceSummary experience={capabilities.experience} />
                </div>
              )}

              {readyForReview ? (
                <div className="flex flex-wrap gap-3 border-t border-slate-100 pt-6">
                  <button
                    type="button"
                    onClick={onConfirmExperience}
                    disabled={confirming}
                    className="rounded-2xl bg-[#0064b9] px-5 py-3 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB]"
                  >
                    {confirming ? "Saving…" : "Confirm & save"}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setCapabilities((prev) =>
                        prev
                          ? {
                              ...prev,
                              status: "collecting",
                              ready_for_provider_review: false,
                              next_question:
                                "What would you like to correct or add?",
                            }
                          : prev
                      );
                      setChatHistory((prev) => [
                        ...prev,
                        {
                          role: "system",
                          text: "What would you like to correct or add?",
                        },
                      ]);
                    }}
                    className="rounded-2xl border border-slate-200 px-5 py-3 text-[15px] font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Edit answers
                  </button>
                  <button
                    type="button"
                    onClick={onStartExperienceOver}
                    disabled={confirming}
                    className="rounded-2xl border border-slate-200 px-5 py-3 text-[15px] font-medium text-slate-700 hover:bg-slate-50"
                  >
                    Clear & start over
                  </button>
                </div>
              ) : (
                <form onSubmit={onSendExperience} className="border-t border-slate-100 pt-6">
                  <textarea
                    value={message}
                    onChange={(e) => setMessage(e.target.value)}
                    rows={4}
                    className="w-full resize-none rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                    placeholder="e.g. I have been developing websites for four years using React, TypeScript and Next.js…"
                  />
                  <button
                    type="submit"
                    disabled={!message.trim() || sending}
                    className="mt-4 rounded-2xl bg-[#0064b9] px-5 py-3 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB]"
                  >
                    {sending ? "Sending…" : "Send"}
                  </button>
                </form>
              )}

              {error && (
                <p className="rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {error}
                </p>
              )}
            </div>
          </div>
        ) : setupStep === "availability" ? (
          <div>
            <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setSetupStep("experience");
                }}
                className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                ← Back to experience
              </button>
              {profile?.availability?.length ? (
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setSetupStep("done");
                    if (session) {
                      void loadUnavailabilityAndStatus(session);
                    }
                  }}
                  className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
                >
                  Cancel
                </button>
              ) : null}
            </div>
            <p className="text-[14px] font-semibold text-[#0064b9]">
              Step 3 of profile setup
            </p>
            <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
              Weekly{" "}
              <span className="text-[#0064b9]">availability</span>
            </h1>
            <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-slate-600">
              Choose the days and hours you are available. Defaults are 10:00–17:00.
            </p>

            <form
              onSubmit={onSaveAvailability}
              className="mt-10 space-y-6 rounded-[24px] border border-slate-200/60 bg-white p-6 shadow-sm sm:p-8"
            >
              <div className="rounded-2xl bg-slate-50 px-4 py-3 text-[14px] text-slate-600">
                Timezone:{" "}
                <span className="font-semibold text-slate-900">{timezone}</span>
                <span className="text-slate-400"> (from your device)</span>
              </div>

              <div className="space-y-3">
                {weekSchedule.map((day) => (
                  <div
                    key={day.day_of_week}
                    className={`grid items-center gap-3 rounded-2xl border px-4 py-3 sm:grid-cols-[140px_1fr] ${
                      day.enabled
                        ? "border-slate-200 bg-white"
                        : "border-slate-100 bg-slate-50/80"
                    }`}
                  >
                    <label className="flex items-center gap-3 text-[15px] font-medium text-slate-800">
                      <input
                        type="checkbox"
                        checked={day.enabled}
                        onChange={(e) => {
                          const enabled = e.target.checked;
                          setWeekSchedule((prev) =>
                            prev.map((item) =>
                              item.day_of_week === day.day_of_week
                                ? { ...item, enabled }
                                : item
                            )
                          );
                        }}
                        className="h-4 w-4 accent-[#0064b9]"
                      />
                      {day.label}
                    </label>
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        type="time"
                        value={day.start_time}
                        disabled={!day.enabled}
                        onChange={(e) => {
                          const start_time = e.target.value;
                          setWeekSchedule((prev) =>
                            prev.map((item) =>
                              item.day_of_week === day.day_of_week
                                ? { ...item, start_time }
                                : item
                            )
                          );
                        }}
                        className="rounded-xl border border-slate-200 px-3 py-2 text-[14px] outline-none focus:border-[#0064b9] disabled:cursor-not-allowed disabled:opacity-50"
                      />
                      <span className="text-[13px] text-slate-400">to</span>
                      <input
                        type="time"
                        value={day.end_time}
                        disabled={!day.enabled}
                        onChange={(e) => {
                          const end_time = e.target.value;
                          setWeekSchedule((prev) =>
                            prev.map((item) =>
                              item.day_of_week === day.day_of_week
                                ? { ...item, end_time }
                                : item
                            )
                          );
                        }}
                        className="rounded-xl border border-slate-200 px-3 py-2 text-[14px] outline-none focus:border-[#0064b9] disabled:cursor-not-allowed disabled:opacity-50"
                      />
                    </div>
                  </div>
                ))}
              </div>

              {error && (
                <p className="rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={savingAvailability}
                className="w-full rounded-2xl bg-[#0064b9] px-4 py-3.5 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB] sm:w-auto sm:min-w-[200px]"
              >
                {savingAvailability ? "Saving…" : "Save & finish"}
              </button>
            </form>
          </div>
        ) : (
          <div>
            <div className="mb-6 flex flex-wrap gap-4">
              <button
                type="button"
                onClick={onBackToBasics}
                className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                Edit profile details
              </button>
              <button
                type="button"
                onClick={() => {
                  resetExperienceDraft();
                  setSetupStep("experience");
                }}
                className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                Edit experience
              </button>
              <button
                type="button"
                onClick={() => {
                  setError(null);
                  setWeekSchedule(defaultWeekSchedule(profile?.availability));
                  setTimezone(
                    profile?.availability?.[0]?.timezone || browserTimezone()
                  );
                  setSetupStep("availability");
                }}
                className="text-[14px] font-medium text-slate-500 transition-colors hover:text-slate-800"
              >
                Edit availability
              </button>
            </div>
            <p className="text-[14px] font-semibold text-[#0064b9]">Your profile</p>
            <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
              {profile!.full_name}
            </h1>
            <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-slate-600">
              {profile!.bio || "No bio added yet."}
            </p>

            <div className="mt-10 grid gap-4 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm sm:grid-cols-2">
              <div>
                <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                  Delivery
                </p>
                <p className="mt-1 text-[16px] font-medium capitalize text-slate-800">
                  {formatDelivery(profile!.service_delivery_preference)}
                </p>
              </div>
              <div>
                <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                  Preferred budgets
                </p>
                <p className="mt-1 text-[16px] font-medium text-slate-800">
                  {formatBudgetLevels(profile!.preferred_budget_levels)}
                </p>
              </div>
              <div>
                <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                  Profile
                </p>
                <p className="mt-1 text-[16px] font-medium text-slate-800">
                  {profile!.is_active ? "Active" : "Setup in progress"}
                </p>
              </div>
              <div className="sm:col-span-2">
                <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                  Current status
                </p>
                <div className="mt-2 flex flex-wrap items-center gap-3">
                  <span
                    className={`inline-flex rounded-full px-3 py-1 text-[14px] font-semibold ${presenceStyles(
                      presence?.status || "available"
                    )}`}
                  >
                    {presenceLabel(presence?.status || "available")}
                  </span>
                  {presence?.status === "unavailable" && presence.reason ? (
                    <span className="text-[14px] text-slate-600">
                      {presence.reason}
                    </span>
                  ) : null}
                </div>
              </div>
              {profile!.service_delivery_preference !== "remote" && (
                <>
                  <div className="sm:col-span-2">
                    <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                      Base location
                    </p>
                    <p className="mt-1 text-[16px] font-medium text-slate-800">
                      {resolvingAddress
                        ? "Looking up address…"
                        : resolvedAddress ||
                          (profile!.latitude != null &&
                          profile!.longitude != null
                            ? `${profile!.latitude.toFixed(4)}, ${profile!.longitude.toFixed(4)}`
                            : "—")}
                    </p>
                  </div>
                  <div>
                    <p className="text-[12px] font-semibold uppercase tracking-wide text-slate-400">
                      Coverage radius
                    </p>
                    <p className="mt-1 text-[16px] font-medium text-slate-800">
                      {profile!.service_radius_km != null
                        ? `${profile!.service_radius_km} km`
                        : "—"}
                    </p>
                  </div>
                </>
              )}
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Ongoing services
                </p>
                <p className="text-[13px] text-slate-500">
                  Mark complete when you finish — the customer confirms next
                </p>
              </div>
              {bookingsError ? (
                <p className="mb-4 rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {bookingsError}
                </p>
              ) : null}
              {bookings.length === 0 ? (
                <p className="text-[15px] text-slate-500">
                  No active or recent services.
                </p>
              ) : (
                <ul className="space-y-4">
                  {bookings.map((booking) => (
                    <li
                      key={booking.id}
                      className="rounded-2xl border border-slate-100 bg-slate-50 px-4 py-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="min-w-0 flex-1">
                          <p className="text-[15px] font-semibold text-slate-800">
                            {booking.customer_name || "Customer"}
                          </p>
                          <p className="mt-1 text-[14px] leading-relaxed text-slate-600">
                            {booking.request_description ||
                              "Service booking"}
                          </p>
                          <p className="mt-2 text-[13px] font-medium text-slate-500">
                            {bookingStatusLabel(booking.status)}
                          </p>
                        </div>
                        {booking.can_provider_complete ? (
                          <button
                            type="button"
                            disabled={completingBookingId === booking.id}
                            onClick={() =>
                              void onProviderCompleteBooking(booking.id)
                            }
                            className="rounded-xl bg-[#0064b9] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB]"
                          >
                            {completingBookingId === booking.id
                              ? "Updating…"
                              : "Mark complete"}
                          </button>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <p className="mb-4 text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Experience & skills
              </p>
              <ExperienceSummary experience={profile!.experience_data || []} />
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Weekly availability
                </p>
                <p className="text-[13px] text-slate-500">
                  {profile!.availability?.[0]?.timezone || timezone}
                </p>
              </div>
              {(profile!.availability || []).filter((slot) => slot.is_available)
                .length === 0 ? (
                <p className="text-[15px] text-slate-500">No availability set.</p>
              ) : (
                <ul className="space-y-2">
                  {(profile!.availability || [])
                    .filter((slot) => slot.is_available)
                    .sort((a, b) => a.day_of_week - b.day_of_week)
                    .map((slot) => {
                      const label =
                        WEEK_DAYS.find((d) => d.day_of_week === slot.day_of_week)
                          ?.label || `Day ${slot.day_of_week}`;
                      return (
                        <li
                          key={`${slot.day_of_week}-${slot.start_time}`}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-slate-50 px-4 py-3 text-[15px] text-slate-800"
                        >
                          <span className="font-medium">{label}</span>
                          <span className="text-slate-600">
                            {formatAvailabilityTime(slot.start_time)} –{" "}
                            {formatAvailabilityTime(slot.end_time)}
                          </span>
                        </li>
                      );
                    })}
                </ul>
              )}
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Unavailability
              </p>
              <p className="mt-2 max-w-xl text-[15px] leading-relaxed text-slate-600">
                Block off dates and times when you cannot take jobs. Your current
                status uses these periods first.
              </p>

              <form
                onSubmit={onSaveUnavailability}
                className="mt-6 space-y-4 rounded-2xl border border-slate-200 bg-slate-50/80 p-5"
              >
                <p className="text-[14px] font-semibold text-slate-800">
                  {editingUnavailId
                    ? "Edit unavailability period"
                    : "Add unavailability period"}
                </p>
                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="block text-[13px] font-medium text-slate-600">
                    Start
                    <input
                      type="datetime-local"
                      value={unavailStart}
                      onChange={(e) => setUnavailStart(e.target.value)}
                      className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-[14px] text-slate-800 outline-none focus:border-[#0064b9]"
                      required
                    />
                  </label>
                  <label className="block text-[13px] font-medium text-slate-600">
                    End
                    <input
                      type="datetime-local"
                      value={unavailEnd}
                      onChange={(e) => setUnavailEnd(e.target.value)}
                      className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-[14px] text-slate-800 outline-none focus:border-[#0064b9]"
                      required
                    />
                  </label>
                </div>
                <label className="block text-[13px] font-medium text-slate-600">
                  Reason (optional)
                  <input
                    type="text"
                    value={unavailReason}
                    onChange={(e) => setUnavailReason(e.target.value)}
                    placeholder="e.g. Vacation, appointment…"
                    className="mt-1.5 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-[14px] text-slate-800 outline-none focus:border-[#0064b9]"
                  />
                </label>
                <p className="text-[12px] text-slate-500">
                  Times use your device timezone ({browserTimezone()}).
                </p>
                {unavailError && (
                  <p className="rounded-xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                    {unavailError}
                  </p>
                )}
                <div className="flex flex-wrap gap-3">
                  <button
                    type="submit"
                    disabled={savingUnavail}
                    className="rounded-2xl bg-[#0064b9] px-5 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB]"
                  >
                    {savingUnavail
                      ? "Saving…"
                      : editingUnavailId
                        ? "Update period"
                        : "Add period"}
                  </button>
                  {editingUnavailId ? (
                    <button
                      type="button"
                      onClick={resetUnavailabilityForm}
                      className="rounded-2xl border border-slate-200 bg-white px-5 py-2.5 text-[14px] font-medium text-slate-700 transition-colors hover:bg-slate-50"
                    >
                      Cancel edit
                    </button>
                  ) : null}
                </div>
              </form>

              <div className="mt-6">
                {unavailabilities.length === 0 ? (
                  <p className="text-[15px] text-slate-500">
                    No unavailability periods scheduled.
                  </p>
                ) : (
                  <ul className="space-y-2">
                    {unavailabilities.map((period) => (
                      <li
                        key={period.id}
                        className="flex flex-wrap items-start justify-between gap-3 rounded-xl bg-slate-50 px-4 py-3"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="text-[15px] font-medium text-slate-800">
                            {formatUnavailabilityRange(
                              period.start_datetime,
                              period.end_datetime
                            )}
                          </p>
                          {period.reason ? (
                            <p className="mt-1 text-[13px] text-slate-500">
                              {period.reason}
                            </p>
                          ) : null}
                        </div>
                        <div className="flex shrink-0 gap-2">
                          <button
                            type="button"
                            onClick={() => onEditUnavailability(period)}
                            className="rounded-xl px-3 py-1.5 text-[13px] font-medium text-[#0064b9] transition-colors hover:bg-blue-50"
                          >
                            Edit
                          </button>
                          <button
                            type="button"
                            disabled={deletingUnavailId === period.id}
                            onClick={() => onDeleteUnavailability(period.id)}
                            className="rounded-xl px-3 py-1.5 text-[13px] font-medium text-red-600 transition-colors hover:bg-red-50 disabled:opacity-50"
                          >
                            {deletingUnavailId === period.id
                              ? "Deleting…"
                              : "Delete"}
                          </button>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
