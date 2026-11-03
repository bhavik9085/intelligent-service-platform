"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import type { ConfirmedLocation } from "@/components/LocationPicker";
import { reverseGeocodeAddress } from "@/lib/geoapify";
import {
  clearCustomerSession,
  customerAuthHeaders,
  loadCustomerSession,
  type CustomerSession,
} from "@/lib/customerSession";

const LocationPicker = dynamic(() => import("@/components/LocationPicker"), {
  ssr: false,
});

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type CustomerProfile = {
  user_id: string;
  name?: string | null;
  bio?: string | null;
  lat?: number | null;
  lon?: number | null;
  created_at?: string | null;
  updated_at?: string | null;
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
  review_id?: string | null;
  review_aspect_count?: number;
  can_retry_structuring?: boolean;
};

function bookingStatusLabel(status: BookingStatus): string {
  switch (status) {
    case "in_progress":
      return "In progress — waiting for provider to finish";
    case "awaiting_customer_confirmation":
      return "Provider marked complete — confirm when done";
    case "completed":
      return "Completed";
    case "confirmed":
      return "Confirmed";
    default:
      return status.replaceAll("_", " ");
  }
}

export default function CustomerProfilePage() {
  const router = useRouter();
  const [session, setSession] = useState<CustomerSession | null>(null);
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);

  const [name, setName] = useState("");
  const [bio, setBio] = useState("");
  const [location, setLocation] = useState<ConfirmedLocation | null>(null);
  const [locationLabel, setLocationLabel] = useState<string | null>(null);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [bookingsError, setBookingsError] = useState<string | null>(null);
  const [completingBookingId, setCompletingBookingId] = useState<string | null>(
    null
  );
  const [reviewBookingId, setReviewBookingId] = useState<string | null>(null);
  const [reviewRating, setReviewRating] = useState(5);
  const [reviewText, setReviewText] = useState("");
  const [submittingReview, setSubmittingReview] = useState(false);
  const [retryingStructureId, setRetryingStructureId] = useState<string | null>(
    null
  );
  const [reviewMessage, setReviewMessage] = useState<string | null>(null);

  const loadBookings = async (auth: CustomerSession) => {
    setBookingsError(null);
    const res = await fetch(`${API_BASE}/customers/me/bookings`, {
      headers: customerAuthHeaders(auth),
    });
    if (res.status === 401 || res.status === 403) {
      clearCustomerSession();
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

  useEffect(() => {
    const existing = loadCustomerSession();
    if (!existing?.access_token) {
      router.replace("/");
      return;
    }
    setSession(existing);

    const load = async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_BASE}/customers/me/profile`, {
          headers: customerAuthHeaders(existing),
        });
        if (res.status === 404) {
          setProfile(null);
          setEditing(true);
          return;
        }
        if (res.status === 401 || res.status === 403) {
          clearCustomerSession();
          router.replace("/");
          return;
        }
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          throw new Error(
            typeof data?.detail === "string"
              ? data.detail
              : "Failed to load profile"
          );
        }
        const loaded = data as CustomerProfile;
        setProfile(loaded);
        setName(loaded.name || "");
        setBio(loaded.bio || "");
        setEditing(!loaded.name);

        if (loaded.lat != null && loaded.lon != null) {
          const confirmed: ConfirmedLocation = {
            latitude: loaded.lat,
            longitude: loaded.lon,
            address: `${loaded.lat.toFixed(5)}, ${loaded.lon.toFixed(5)}`,
            location_confirmed: true,
          };
          setLocation(confirmed);
          try {
            const address = await reverseGeocodeAddress(
              loaded.lat,
              loaded.lon
            );
            setLocationLabel(address);
            setLocation({ ...confirmed, address });
          } catch {
            setLocationLabel(confirmed.address);
          }
        }

        if (loaded.name) {
          await loadBookings(existing);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load profile");
      } finally {
        setLoading(false);
      }
    };

    void load();
  }, [router]);

  const onCustomerCompleteBooking = async (bookingId: string) => {
    if (!session) return;
    setCompletingBookingId(bookingId);
    setBookingsError(null);
    try {
      const res = await fetch(
        `${API_BASE}/customers/me/bookings/${bookingId}/complete`,
        {
          method: "POST",
          headers: customerAuthHeaders(session),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        clearCustomerSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to confirm completion"
        );
      }
      await loadBookings(session);
    } catch (err) {
      setBookingsError(
        err instanceof Error ? err.message : "Failed to confirm completion"
      );
    } finally {
      setCompletingBookingId(null);
    }
  };

  const onSubmitReview = async (event: FormEvent) => {
    event.preventDefault();
    if (!session || !reviewBookingId) return;
    setSubmittingReview(true);
    setBookingsError(null);
    setReviewMessage(null);
    try {
      const res = await fetch(
        `${API_BASE}/customers/me/bookings/${reviewBookingId}/review`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...customerAuthHeaders(session),
          },
                          body: JSON.stringify({
                            rating: reviewRating,
                            review_text: reviewText.trim(),
                          }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        clearCustomerSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to submit review"
        );
      }
      const structuringStatus =
        typeof data?.structuring_status === "string"
          ? data.structuring_status
          : null;
      if (structuringStatus === "success") {
        setReviewMessage("Review submitted and structured successfully.");
      } else if (
        structuringStatus &&
        structuringStatus !== "skipped_no_text"
      ) {
        const detail =
          typeof data?.structuring_detail?.detail === "string"
            ? data.structuring_detail.detail
            : "Structuring did not finish. Use Retry structuring.";
        setReviewMessage(
          `Review saved, but structuring status was '${structuringStatus}'. ${detail}`
        );
      } else {
        setReviewMessage("Review submitted. Thanks for the feedback.");
      }
      setReviewBookingId(null);
      setReviewText("");
      setReviewRating(5);
      await loadBookings(session);
    } catch (err) {
      setBookingsError(
        err instanceof Error ? err.message : "Failed to submit review"
      );
    } finally {
      setSubmittingReview(false);
    }
  };

  const onRetryStructuring = async (bookingId: string) => {
    if (!session) return;
    setRetryingStructureId(bookingId);
    setBookingsError(null);
    setReviewMessage(null);
    try {
      const res = await fetch(
        `${API_BASE}/customers/me/bookings/${bookingId}/review/structure`,
        {
          method: "POST",
          headers: customerAuthHeaders(session),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        clearCustomerSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to retry structuring"
        );
      }
      const structuringStatus =
        typeof data?.structuring_status === "string"
          ? data.structuring_status
          : null;
      if (structuringStatus === "success") {
        setReviewMessage("Review structuring completed successfully.");
      } else {
        const detail =
          typeof data?.structuring_detail?.detail === "string"
            ? data.structuring_detail.detail
            : "Structuring still did not finish.";
        setReviewMessage(
          `Retry finished with status '${structuringStatus || "unknown"}'. ${detail}`
        );
      }
      await loadBookings(session);
    } catch (err) {
      setBookingsError(
        err instanceof Error ? err.message : "Failed to retry structuring"
      );
    } finally {
      setRetryingStructureId(null);
    }
  };

  const onSignOut = () => {
    clearCustomerSession();
    router.replace("/");
  };

  const onSave = async (event: FormEvent) => {
    event.preventDefault();
    if (!session) return;
    setSaving(true);
    setError(null);

    const body: {
      name: string;
      bio?: string | null;
      lat?: number | null;
      lon?: number | null;
    } = {
      name: name.trim(),
      bio: bio.trim() || null,
    };
    if (location) {
      body.lat = location.latitude;
      body.lon = location.longitude;
    } else {
      body.lat = null;
      body.lon = null;
    }

    try {
      const res = await fetch(`${API_BASE}/customers/me/profile`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...customerAuthHeaders(session),
        },
        body: JSON.stringify(body),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 401 || res.status === 403) {
        clearCustomerSession();
        router.replace("/");
        return;
      }
      if (!res.ok) {
        throw new Error(
          typeof data?.detail === "string"
            ? data.detail
            : "Failed to save profile"
        );
      }
      const saved = data as CustomerProfile;
      setProfile(saved);
      setEditing(false);
      if (location) {
        setLocationLabel(location.address);
      } else {
        setLocationLabel(null);
      }
      if (!profile?.name) {
        router.replace("/request");
        return;
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save profile");
    } finally {
      setSaving(false);
    }
  };

  if (!session || loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
        Loading profile…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f3f7fa] font-sans text-slate-900 selection:bg-blue-100">
      <header className="mx-auto flex w-full max-w-3xl items-center justify-between px-6 py-5">
        <Link
          href="/request"
          className="text-[15px] font-medium text-slate-500 transition-colors hover:text-slate-800"
        >
          Match System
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
        {editing || !profile?.name ? (
          <div>
            <p className="text-[14px] font-semibold text-[#0064b9]">
              Profile setup
            </p>
            <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
              Tell us a bit{" "}
              <span className="text-[#0064b9]">about you</span>
            </h1>
            <p className="mt-3 max-w-xl text-[16px] leading-relaxed text-slate-600">
              Just your name, a short bio, and where you are. You can change
              these later.
            </p>

            <form
              onSubmit={onSave}
              className="mt-10 space-y-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm"
            >
              <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Name
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                  placeholder="Your name"
                />
              </label>

              <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                Bio
                <textarea
                  value={bio}
                  onChange={(e) => setBio(e.target.value)}
                  rows={4}
                  className="mt-2 w-full resize-none rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                  placeholder="A short note about yourself (optional)."
                />
              </label>

              <div>
                <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Location
                </p>
                <p className="mt-1 text-[14px] text-slate-500">
                  Optional. Confirm a general location for your profile — this
                  is not used as the location for every service request.
                </p>
                <LocationPicker
                  confirmed={location}
                  onConfirm={setLocation}
                  onClear={() => setLocation(null)}
                  helperText="Search or tap the map to set your location, then confirm it."
                  lockedHelperText="Location confirmed. You can change it if needed."
                />
              </div>

              {error && (
                <p className="rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={!name.trim() || saving}
                className="w-full rounded-2xl bg-[#0064b9] px-4 py-3.5 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB] sm:w-auto sm:min-w-[200px]"
              >
                {saving ? "Saving…" : "Save profile"}
              </button>
            </form>
          </div>
        ) : (
          <div>
            <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
              <div>
                <p className="text-[14px] font-semibold text-[#0064b9]">
                  Your profile
                </p>
                <h1 className="mt-2 font-heading text-[2.6rem] font-semibold leading-[1.1] tracking-tight">
                  {profile.name}
                </h1>
              </div>
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setEditing(true);
                  }}
                  className="rounded-2xl border border-slate-200 bg-white px-4 py-2.5 text-[14px] font-semibold text-slate-700 transition-colors hover:border-slate-300"
                >
                  Edit profile
                </button>
                <Link
                  href="/request"
                  className="rounded-2xl bg-[#0064b9] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700"
                >
                  Start a request
                </Link>
              </div>
            </div>

            <div className="space-y-6 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <div>
                <div className="text-[12px] font-bold tracking-widest text-slate-400">
                  BIO
                </div>
                <p className="mt-2 text-[16px] leading-relaxed text-slate-700">
                  {profile.bio || "No bio yet."}
                </p>
              </div>
              <div className="border-t border-slate-100 pt-6">
                <div className="text-[12px] font-bold tracking-widest text-slate-400">
                  LOCATION
                </div>
                <p className="mt-2 text-[16px] leading-relaxed text-slate-700">
                  {locationLabel ||
                    (profile.lat != null && profile.lon != null
                      ? `${profile.lat.toFixed(4)}, ${profile.lon.toFixed(4)}`
                      : "Not set")}
                </p>
              </div>
            </div>

            <div className="mt-8 rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                <p className="text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                  Your services
                </p>
                <p className="text-[13px] text-slate-500">
                  Confirm completion after the provider, then leave one review
                </p>
              </div>

              {bookingsError ? (
                <p className="mb-4 rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                  {bookingsError}
                </p>
              ) : null}
              {reviewMessage ? (
                <p className="mb-4 rounded-2xl bg-emerald-50 px-4 py-3 text-[14px] text-emerald-800">
                  {reviewMessage}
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
                            {booking.provider_name || "Provider"}
                          </p>
                          <p className="mt-1 text-[14px] leading-relaxed text-slate-600">
                            {booking.request_description ||
                              "Service booking"}
                          </p>
                          <p className="mt-2 text-[13px] font-medium text-slate-500">
                            {bookingStatusLabel(booking.status)}
                            {booking.has_review
                              ? booking.review_aspect_count
                                ? ` · Review structured (${booking.review_aspect_count} aspects)`
                                : " · Review saved, structuring pending"
                              : ""}
                          </p>
                        </div>
                        <div className="flex flex-wrap gap-2">
                          {booking.can_customer_complete ? (
                            <button
                              type="button"
                              disabled={completingBookingId === booking.id}
                              onClick={() =>
                                void onCustomerCompleteBooking(booking.id)
                              }
                              className="rounded-xl bg-[#0064b9] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB]"
                            >
                              {completingBookingId === booking.id
                                ? "Confirming…"
                                : "Confirm complete"}
                            </button>
                          ) : null}
                          {booking.can_review ? (
                            <button
                              type="button"
                              onClick={() => {
                                setReviewBookingId(booking.id);
                                setReviewRating(5);
                                setReviewText("");
                                setReviewMessage(null);
                              }}
                              className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-[14px] font-semibold text-slate-700 transition-colors hover:border-slate-300"
                            >
                              Leave review
                            </button>
                          ) : null}
                          {booking.can_retry_structuring ? (
                            <button
                              type="button"
                              disabled={retryingStructureId === booking.id}
                              onClick={() =>
                                void onRetryStructuring(booking.id)
                              }
                              className="rounded-xl border border-amber-300 bg-amber-50 px-4 py-2.5 text-[14px] font-semibold text-amber-900 transition-colors hover:bg-amber-100 disabled:opacity-60"
                            >
                              {retryingStructureId === booking.id
                                ? "Retrying…"
                                : "Retry structuring"}
                            </button>
                          ) : null}
                        </div>
                      </div>

                      {reviewBookingId === booking.id ? (
                        <form
                          onSubmit={onSubmitReview}
                          className="mt-4 space-y-4 border-t border-slate-200 pt-4"
                        >
                          <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                            Rating
                            <select
                              value={reviewRating}
                              onChange={(e) =>
                                setReviewRating(Number(e.target.value))
                              }
                              className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-[15px] outline-none focus:border-[#0064b9]"
                            >
                              {[5, 4, 3, 2, 1].map((value) => (
                                <option key={value} value={value}>
                                  {value} / 5
                                </option>
                              ))}
                            </select>
                          </label>
                          <label className="block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
                            Review
                            <textarea
                              value={reviewText}
                              onChange={(e) => setReviewText(e.target.value)}
                              rows={4}
                              className="mt-2 w-full resize-none rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-[15px] outline-none focus:border-[#0064b9]"
                              placeholder="What went well? What could improve?"
                            />
                          </label>
                          <div className="flex flex-wrap gap-2">
                            <button
                              type="submit"
                              disabled={
                                submittingReview || !reviewText.trim()
                              }
                              className="rounded-xl bg-[#0064b9] px-4 py-2.5 text-[14px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:bg-[#98BCEB]"
                            >
                              {submittingReview
                                ? "Submitting…"
                                : "Submit review"}
                            </button>
                            <button
                              type="button"
                              disabled={submittingReview}
                              onClick={() => setReviewBookingId(null)}
                              className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-[14px] font-semibold text-slate-700"
                            >
                              Cancel
                            </button>
                          </div>
                        </form>
                      ) : null}
                    </li>
                  ))}
                </ul>
              )}
            </div>

            {error && (
              <p className="mt-6 rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                {error}
              </p>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
