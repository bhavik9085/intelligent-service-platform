"use client";

import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import {
  clearCustomerSession,
  loadCustomerSession,
  storeCustomerSession,
  type CustomerSession,
} from "@/lib/customerSession";
import {
  clearProviderSession,
  loadProviderSession,
  storeProviderSession,
  type ProviderSession,
} from "@/lib/providerSession";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Role = "customer" | "provider";
type Mode = "login" | "signup";

type AuthSession = CustomerSession | ProviderSession;

async function postAuth(
  role: Role,
  mode: Mode,
  email: string,
  password: string
): Promise<AuthSession> {
  const path = `/auth/${role}/${mode === "signup" ? "signup" : "login"}`;
  const res = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : Array.isArray(data?.detail)
          ? data.detail
              .map((item: { msg?: string }) => item.msg)
              .filter(Boolean)
              .join(" ")
          : null;
    throw new Error(
      detail || (mode === "signup" ? "Signup failed" : "Sign in failed")
    );
  }
  return data as AuthSession;
}

async function customerNeedsProfile(session: CustomerSession): Promise<boolean> {
  const res = await fetch(`${API_BASE}/customers/me/profile`, {
    headers: { Authorization: `Bearer ${session.access_token}` },
  });
  if (res.status === 404) return true;
  if (!res.ok) return false;
  const data = await res.json().catch(() => ({}));
  return !data?.name;
}

export default function HomeLoginPage() {
  const router = useRouter();
  const [role, setRole] = useState<Role>("customer");
  const [mode, setMode] = useState<Mode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);

  useEffect(() => {
    const customer = loadCustomerSession();
    if (customer?.access_token) {
      void (async () => {
        const needsProfile = await customerNeedsProfile(customer);
        router.replace(needsProfile ? "/customer/profile" : "/request");
      })();
      return;
    }
    const provider = loadProviderSession();
    if (provider?.access_token) {
      router.replace("/provider/profile");
      return;
    }
    setCheckingSession(false);
  }, [router]);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    setInfo(null);
    setLoading(true);
    try {
      const result = await postAuth(role, mode, email.trim(), password);
      if (!result.access_token) {
        if (role === "customer") clearCustomerSession();
        else clearProviderSession();
        setInfo(
          result.message ||
            "Account created. Check your email to confirm before signing in."
        );
        setPassword("");
        return;
      }

      if (role === "customer") {
        storeCustomerSession(result as CustomerSession);
        const needsProfile = await customerNeedsProfile(result as CustomerSession);
        router.replace(needsProfile ? "/customer/profile" : "/request");
        return;
      }

      storeProviderSession(result as ProviderSession);
      router.replace("/provider/profile");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong");
    } finally {
      setLoading(false);
    }
  };

  if (checkingSession) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#f3f7fa] font-sans text-slate-600">
        Checking session…
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#f3f7fa] font-sans text-slate-900 selection:bg-blue-100">
      <main className="mx-auto grid min-h-screen w-full max-w-6xl items-center gap-12 px-6 py-16 lg:grid-cols-2 lg:gap-16">
        <section className="max-w-xl">
          <p className="text-[14px] font-semibold tracking-wide text-[#0064b9]">
            Match System
          </p>
          <h1 className="mt-4 font-heading text-[3.4rem] font-semibold leading-[1.05] tracking-tight text-slate-900 sm:text-[4rem]">
            Tell us what you need.
            <br />
            <span className="text-[#0064b9]">We&apos;ll find who fits.</span>
          </h1>
          <p className="mt-6 max-w-[480px] text-[18px] leading-relaxed text-slate-600">
            Describe the job in plain words. We ask the right follow-up
            questions, then match you with providers who fit your budget,
            timing, and must-haves.
          </p>

          <div className="mt-12 grid gap-8 border-t border-slate-200/60 pt-10 sm:grid-cols-3">
            {[
              {
                step: "Step 1",
                title: "Say it your way",
                desc: "No forms or categories. Just describe the job.",
              },
              {
                step: "Step 2",
                title: "We fill in the gaps",
                desc: "A few quick questions turn words into a clear brief.",
              },
              {
                step: "Step 3",
                title: "Meet who fits",
                desc: "Ranked providers, with reasons each one matches.",
              },
            ].map((item) => (
              <div key={item.step}>
                <div className="mb-2 text-[14px] font-bold text-[#0064b9]">
                  {item.step}
                </div>
                <div className="mb-2 text-[16px] font-bold text-slate-800">
                  {item.title}
                </div>
                <div className="pr-2 text-[15px] leading-relaxed text-slate-600">
                  {item.desc}
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="w-full max-w-md justify-self-center lg:justify-self-end">
          <form
            onSubmit={onSubmit}
            className="rounded-[24px] border border-slate-200/60 bg-white p-8 shadow-sm"
          >
            <div className="mb-6 flex rounded-2xl bg-slate-100 p-1">
              {(["customer", "provider"] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => {
                    setRole(option);
                    setError(null);
                    setInfo(null);
                  }}
                  className={`flex-1 rounded-xl px-3 py-2.5 text-[14px] font-semibold capitalize transition-colors ${
                    role === option
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-700"
                  }`}
                >
                  {option}
                </button>
              ))}
            </div>

            <h2 className="font-heading text-[1.75rem] font-semibold tracking-tight text-slate-900">
              {role === "customer" ? "Customer" : "Provider"}{" "}
              <span className="text-[#0064b9]">
                {mode === "login" ? "sign in" : "sign up"}
              </span>
            </h2>
            <p className="mt-2 text-[15px] leading-relaxed text-slate-600">
              {role === "customer"
                ? "Sign in to describe what you need and get matched."
                : "Sign in to manage your provider profile and availability."}
            </p>

            <div className="mt-6 flex rounded-2xl bg-slate-100 p-1">
              {(["login", "signup"] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  onClick={() => {
                    setMode(option);
                    setError(null);
                    setInfo(null);
                  }}
                  className={`flex-1 rounded-xl px-3 py-2.5 text-[14px] font-semibold transition-colors ${
                    mode === option
                      ? "bg-white text-slate-900 shadow-sm"
                      : "text-slate-500 hover:text-slate-700"
                  }`}
                >
                  {option === "login" ? "Sign in" : "Create account"}
                </button>
              ))}
            </div>

            <label className="mt-6 block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
              Email
              <input
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                placeholder={
                  role === "provider" ? "you@business.com" : "you@email.com"
                }
              />
            </label>

            <label className="mt-5 block text-[13px] font-semibold uppercase tracking-wide text-slate-500">
              Password
              <input
                type="password"
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-2 w-full rounded-2xl border border-slate-200 px-4 py-3 text-[15px] text-slate-800 outline-none transition focus:border-[#0064b9] focus:ring-2 focus:ring-[#0064b9]/20"
                placeholder="At least 6 characters"
              />
            </label>

            {error && (
              <p className="mt-5 rounded-2xl bg-red-50 px-4 py-3 text-[14px] text-red-700">
                {error}
              </p>
            )}
            {info && (
              <p className="mt-5 rounded-2xl bg-blue-50 px-4 py-3 text-[14px] text-[#0064b9]">
                {info}
              </p>
            )}

            <button
              type="submit"
              disabled={loading}
              className="mt-8 w-full rounded-2xl bg-[#0064b9] px-4 py-3.5 text-[15px] font-semibold text-white transition-colors hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-[#98BCEB]"
            >
              {loading
                ? mode === "login"
                  ? "Signing in…"
                  : "Creating account…"
                : mode === "login"
                  ? "Sign in"
                  : "Create account"}
            </button>
          </form>
        </section>
      </main>
    </div>
  );
}
