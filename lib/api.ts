"use client";

import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

// Client for the FastAPI backend (backend/). Set NEXT_PUBLIC_API_URL to point elsewhere.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Types returned by the API ────────────────────────────────────────────

export type User = { id: number; email: string; name: string; role: "student" | "admin" };

export type TripStatus = "pricing" | "priced" | "no_price" | "open" | "cancelled";

export type Segment = {
  board: string;
  alight: string;
  km: number;
  minutes: number;
  departs_at: string;
  arrives_at: string;
  free_seats: number;
  price_per_seat: string | null; // the driver's price for this part of the route
  fair_price_per_seat: string | null; // Carpula's fair price for the same part
  diff_per_seat: string | null;
  fee_per_seat: number; // the Carpula fee, on top
};

export type FuelType = "diesel" | "petrol";

export type CarModel = { id: number; make: string; model: string; label: string; fuel_type: FuelType; l_per_100km: string; active: boolean };

export type VerdictLabel = "below_cost" | "fair" | "above_cost" | "well_above_cost";

export type Breakdown = { fuel_mad: string; tolls_mad: string; time_mad: string; trip_mad: string; per_seat_mad: string };

export type Trip = {
  id: number;
  driver: { id: number; name: string };
  origin: string;
  destination: string;
  departs_at: string;
  arrives_at: string;
  seats_total: number;
  detour_km: number;
  km: number;
  minutes: number;
  status: TripStatus;
  booking_open: boolean;
  full: boolean;
  car: { label: string | null; fuel_type: FuelType | null; l_per_100km: string | null } | null;
  fair_price: string | null; // Carpula's price for the full route, per seat
  price: string | null; // the driver's saved price (the fair one or their own)
  price_gap: { diff_mad: string; diff_pct: string } | null;
  verdict: { label: VerdictLabel; note: string } | null; // the agent's view, when it passed every check
  explanation: string[] | null;
  breakdown: Breakdown | null;
  stops: { place: string; km_from_start: number; time: string; seats_taken_to_next: number | null }[];
  segment: Segment | null;
  // Driver only:
  suggested_price?: string | null;
  no_price_field?: string | null;
};

export type BookingStatus = "requested" | "accepted" | "rejected" | "cancelled";

export type Booking = {
  id: number;
  trip_id: number;
  status: BookingStatus;
  expired: boolean;
  board: string;
  alight: string;
  seats: number;
  departs_at: string;
  arrives_at: string;
  km: number;
  price_per_seat: string | null;
  fair_price_per_seat: string | null;
  fee_per_seat: number;
  to_pay: string | null;
  driver: { id: number; name: string };
  rider: { id: number; name: string };
  created_at: string;
  pickup?: string;
  phone?: string;
  note?: string;
};

export type Notification = {
  id: number;
  kind: string;
  title: string;
  body: string;
  trip_id: number | null;
  booking_id: number | null;
  read: boolean;
  created_at: string;
};

export type RoutePreview = {
  stops: { place: string; km_from_start: number; min_from_start: number }[];
  km: number;
  minutes: number;
};

// ── Session (one per browser tab) ────────────────────────────────────────
// Kept in sessionStorage so two tabs can be signed in as two different students.

type Session = { token: string; user: User };

const SESSION_KEY = "carpula.session";
const SESSION_EVENT = "carpula-session";

let cachedRaw: string | null | undefined;
let cachedSession: Session | null = null;

function readSession(): Session | null {
  let raw: string | null = null;
  try {
    raw = sessionStorage.getItem(SESSION_KEY);
  } catch {
    raw = null;
  }
  if (raw !== cachedRaw) {
    cachedRaw = raw;
    try {
      cachedSession = raw ? (JSON.parse(raw) as Session) : null;
    } catch {
      cachedSession = null;
    }
  }
  return cachedSession;
}

function writeSession(session: Session | null) {
  try {
    if (session) sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
    else sessionStorage.removeItem(SESSION_KEY);
  } catch {
    // Storage blocked: the session lasts until the page reloads.
    cachedRaw = undefined;
    cachedSession = session;
  }
  window.dispatchEvent(new Event(SESSION_EVENT));
}

function subscribeSession(onChange: () => void) {
  window.addEventListener(SESSION_EVENT, onChange);
  return () => window.removeEventListener(SESSION_EVENT, onChange);
}

// `undefined` while the page hydrates, then the session or null.
export function useSession(): Session | null | undefined {
  return useSyncExternalStore(subscribeSession, readSession, () => undefined);
}

export function signOut() {
  writeSession(null);
}

// ── Requests ─────────────────────────────────────────────────────────────

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

function errorMessage(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    const field = Array.isArray(detail[0].loc) ? detail[0].loc[detail[0].loc.length - 1] : "";
    return (field ? field + ": " : "") + String(detail[0].msg);
  }
  return status >= 500 ? "The server had a problem. Try again." : "Request failed (" + status + ").";
}

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const session = readSession();
  let res: Response;
  try {
    res = await fetch(API_URL + path, {
      method: options.method ?? (options.body === undefined ? "GET" : "POST"),
      headers: {
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...(session ? { Authorization: "Bearer " + session.token } : {}),
      },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError("Can't reach the Carpula server at " + API_URL + ". Is the backend running?", 0);
  }
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (res.status === 401 && session) writeSession(null);
  if (!res.ok) throw new ApiError(errorMessage(body, res.status), res.status);
  return body as T;
}

export async function signIn(email: string, password: string) {
  const r = await api<{ access_token: string; user: User }>("/auth/login", { body: { email, password } });
  writeSession({ token: r.access_token, user: r.user });
  return r.user;
}

export async function signUp(name: string, email: string, password: string) {
  const r = await api<{ access_token: string; user: User }>("/auth/register", { body: { name, email, password } });
  writeSession({ token: r.access_token, user: r.user });
  return r.user;
}

// Loads `path` (null skips) and reloads every `pollMs` so changes from other users show up.
export function useApi<T>(path: string | null, pollMs?: number) {
  const [state, setState] = useState<{ path: string | null; data?: T; error?: string }>({ path });
  const [tick, setTick] = useState(0);
  const reload = useCallback(() => setTick((t) => t + 1), []);

  useEffect(() => {
    if (!path) return;
    let live = true;
    const load = () =>
      api<T>(path).then(
        (data) => live && setState({ path, data }),
        (e: Error) => live && setState((s) => ({ path, data: s.path === path ? s.data : undefined, error: e.message })),
      );
    load();
    const timer = pollMs ? setInterval(load, pollMs) : undefined;
    return () => {
      live = false;
      if (timer) clearInterval(timer);
    };
  }, [path, pollMs, tick]);

  const current = state.path === path;
  return {
    data: current ? state.data : undefined,
    error: current ? state.error : undefined,
    loading: !!path && current && state.data === undefined && state.error === undefined,
    reload,
  };
}
