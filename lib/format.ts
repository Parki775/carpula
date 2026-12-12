// Display helpers. Times from the API are ISO strings in Morocco local time,
// e.g. "2026-11-07T09:00+01:00"; we read the date and time straight from the string
// so the browser's own time zone never shifts them.

export const IFRANE = "Ifrane";

export const placeLabel = (p: string) => (p === IFRANE ? "Ifrane (AUI)" : p);
export const routeLabel = (a: string, b: string) => placeLabel(a) + " → " + placeLabel(b);

export const mad = (v: string | number | null | undefined) =>
  v == null ? "-" : (Number.isInteger(Number(v)) ? String(Number(v)) : Number(v).toFixed(2)) + " MAD";

export const fmtMin = (m: number) => (m >= 60 ? Math.floor(m / 60) + " h " + String(m % 60).padStart(2, "0") : m + " min");

const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function dayParts(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, d));
  return { weekday: WEEKDAYS[date.getUTCDay()], day: d, month: MONTHS[m - 1] };
}

export const clock = (iso: string) => iso.slice(11, 16);

export function day(iso: string) {
  const { weekday, day, month } = dayParts(iso);
  return weekday + " " + day + " " + month;
}

export const when = (iso: string) => day(iso) + " · " + clock(iso);

export const initials = (name: string) =>
  name.split(/\s+/).map((w) => w[0] ?? "").join("").slice(0, 2).toUpperCase();

// "14:30" and "19:30" -> "14:30 - 19:30"
export const span = (a: string, b: string) => clock(a) + " - " + clock(b);

export const plural = (n: number, word: string) => n + " " + word + (n === 1 ? "" : "s");
