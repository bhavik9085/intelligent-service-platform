export const CUSTOMER_SESSION_KEY = "matchsys.customer.session";

export type CustomerSession = {
  user_id: string;
  email: string;
  role: string;
  access_token?: string | null;
  refresh_token?: string | null;
  expires_at?: number | null;
  message?: string | null;
};

export function loadCustomerSession(): CustomerSession | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(CUSTOMER_SESSION_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as CustomerSession;
    if (!parsed?.access_token || !parsed?.user_id) {
      window.localStorage.removeItem(CUSTOMER_SESSION_KEY);
      return null;
    }
    return parsed;
  } catch {
    window.localStorage.removeItem(CUSTOMER_SESSION_KEY);
    return null;
  }
}

export function storeCustomerSession(session: CustomerSession) {
  window.localStorage.setItem(CUSTOMER_SESSION_KEY, JSON.stringify(session));
}

export function clearCustomerSession() {
  window.localStorage.removeItem(CUSTOMER_SESSION_KEY);
}

export function customerAuthHeaders(session: CustomerSession): HeadersInit {
  return {
    Authorization: `Bearer ${session.access_token}`,
  };
}
