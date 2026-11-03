export const PROVIDER_SESSION_KEY = "matchsys.provider.session";

export type ProviderSession = {
  user_id: string;
  email: string;
  role: string;
  access_token?: string | null;
  refresh_token?: string | null;
  expires_at?: number | null;
  message?: string | null;
};

export function loadProviderSession(): ProviderSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(PROVIDER_SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as ProviderSession;
    if (!parsed?.access_token || !parsed?.user_id) {
      window.localStorage.removeItem(PROVIDER_SESSION_KEY);
      return null;
    }
    return parsed;
  } catch {
    window.localStorage.removeItem(PROVIDER_SESSION_KEY);
    return null;
  }
}

export function storeProviderSession(session: ProviderSession) {
  window.localStorage.setItem(PROVIDER_SESSION_KEY, JSON.stringify(session));
}

export function clearProviderSession() {
  window.localStorage.removeItem(PROVIDER_SESSION_KEY);
}

export function providerAuthHeaders(session: ProviderSession): HeadersInit {
  return {
    Authorization: `Bearer ${session.access_token}`,
  };
}
