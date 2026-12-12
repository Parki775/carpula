import { ArrowLeftIcon, CheckCircleIcon, InfoIcon, ScalesIcon, WarningCircleIcon } from "@phosphor-icons/react";
import { useEffect, useId, useRef, useState } from "react";
import type { BookingStatus, Trip, TripStatus, User, VerdictLabel } from "@/lib/api";
import { clock, initials, mad, placeLabel } from "@/lib/format";

export type Screen = "search" | "results" | "trip" | "booking" | "post" | "rides" | "drive";

export type Route = { from: string; to: string };

export type Nav = {
  me: User;
  go: (screen: Screen) => void;
  // Opens a trip as a rider. `seg` is the part they travel; the full route when left out.
  openTrip: (id: number, seg?: Route) => void;
  // Opens a trip the signed-in student is driving.
  openDrive: (id: number) => void;
  done: (flash: string, screen?: Screen) => void;
};

export function Avatar({ name, size = 40 }: { name: string; size?: number }) {
  return (
    <span className="avatar" style={{ width: size, height: size, fontSize: Math.round(size * 0.38) }} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

export function BackLink({ onClick, children }: { onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" className="btn btn-ghost btn-sm" style={{ marginLeft: -12, alignSelf: "flex-start" }} onClick={onClick}>
      <ArrowLeftIcon size={18} aria-hidden="true" />
      {children}
    </button>
  );
}

export function ErrorNote({ children }: { children: React.ReactNode }) {
  if (!children) return null;
  return (
    <div role="alert" className="alert alert-danger">
      <WarningCircleIcon size={18} aria-hidden="true" style={{ flex: "none", marginTop: 1 }} />
      <span>{children}</span>
    </div>
  );
}

// Confirmation toast: floats above the tab bar and fades out after a few seconds.
export function Flash({ children }: { children: React.ReactNode }) {
  const [hidden, setHidden] = useState(false);
  useEffect(() => {
    setHidden(false);
    if (!children) return;
    const t = setTimeout(() => setHidden(true), 6000);
    return () => clearTimeout(t);
  }, [children]);
  if (!children || hidden) return null;
  return (
    <div role="status" className="toast">
      <CheckCircleIcon size={20} aria-hidden="true" />
      <span>{children}</span>
    </div>
  );
}

// "Are you sure?" inside the page, before something that can't be undone. Used instead of the
// browser's confirm() pop-up, which some browsers (in-app ones, this preview) block without asking.
export function ConfirmAction({ label, question, yes, no, onConfirm, working = false, workingLabel, disabled = false, look = "button" }: {
  label: string;
  question: string;
  yes: string;
  no: string;
  onConfirm: () => void;
  working?: boolean;
  workingLabel?: string;
  disabled?: boolean;
  look?: "button" | "link";
}) {
  const [asking, setAsking] = useState(false);
  const qId = useId();
  const keep = useRef<HTMLButtonElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const backToTrigger = useRef(false);

  // Focus "keep" when the question opens (the safe choice), and the first button again when it closes.
  useEffect(() => {
    if (asking) keep.current?.focus();
    else if (backToTrigger.current) {
      backToTrigger.current = false;
      trigger.current?.focus();
    }
  }, [asking]);

  const close = () => {
    backToTrigger.current = true;
    setAsking(false);
  };

  if (!asking) {
    return (
      <button ref={trigger} type="button" className={look === "link" ? "link small" : "btn btn-danger btn-sm"}
        disabled={disabled || working} onClick={(e) => { e.stopPropagation(); setAsking(true); }}>
        {label}
      </button>
    );
  }
  return (
    <div className="confirm" role="group" aria-labelledby={qId}
      onClick={(e) => e.stopPropagation()}
      onKeyDown={(e) => { e.stopPropagation(); if (e.key === "Escape") close(); }}>
      <p id={qId} className="small strong">{question}</p>
      <div className="row g8 wrap">
        <button ref={keep} type="button" className="btn btn-secondary btn-sm" disabled={working} onClick={close}>{no}</button>
        <button type="button" className="btn btn-danger-solid btn-sm" disabled={working} onClick={onConfirm}>
          {working ? workingLabel ?? yes : yes}
        </button>
      </div>
    </div>
  );
}

export function Field({ label, htmlFor, help, children }: { label: string; htmlFor?: string; help?: string; children: React.ReactNode }) {
  return (
    <div className="field">
      <label className="label" htmlFor={htmlFor}>{label}</label>
      {children}
      {help && <span className="help">{help}</span>}
    </div>
  );
}

export function PlaceSelect({ id, label, value, places, onChange }: { id: string; label: string; value: string; places: string[]; onChange: (v: string) => void }) {
  return (
    <Field label={label} htmlFor={id}>
      <select id={id} className="select" value={value} onChange={(e) => onChange(e.target.value)}>
        {(places.includes(value) ? places : [value, ...places]).map((c) => (
          <option key={c} value={c}>{placeLabel(c)}</option>
        ))}
      </select>
    </Field>
  );
}

export function Facts({ rows }: { rows: { label: string; value: string }[] }) {
  return (
    <dl className="stack g8" style={{ margin: 0 }}>
      {rows.map((f) => (
        <div key={f.label} className="row between g12 small">
          <dt className="muted">{f.label}</dt>
          <dd className={/^[\d+−-]/.test(f.value) ? "num" : undefined} style={{ margin: 0, textAlign: "right" }}>{f.value}</dd>
        </div>
      ))}
    </dl>
  );
}

// Loading placeholders shaped like the content they stand in for.
export function SkeletonCards({ count = 3, height = 112 }: { count?: number; height?: number }) {
  return (
    <div className="stack g12" aria-busy="true" aria-label="Loading">
      {Array.from({ length: count }, (_, i) => <div key={i} className="skel" style={{ height, borderRadius: 16 }} />)}
    </div>
  );
}

export function Empty({ icon, title, body, action }: { icon: React.ReactNode; title: string; body: string; action?: React.ReactNode }) {
  return (
    <div className="card stack g12" style={{ alignItems: "flex-start", padding: 28 }}>
      <span className="avatar" style={{ width: 52, height: 52 }} aria-hidden="true">{icon}</span>
      <h3 style={{ fontSize: 20 }}>{title}</h3>
      <p className="muted" style={{ maxWidth: "52ch" }}>{body}</p>
      {action && <div style={{ marginTop: 4 }}>{action}</div>}
    </div>
  );
}

// Route as a vertical timeline. Stops between `from` and `to` (inclusive) are the rider's part.
export function RouteTimeline({ trip, from, to }: { trip: Trip; from?: string; to?: string }) {
  const a = from ? trip.stops.findIndex((s) => s.place === from) : 0;
  const b = to ? trip.stops.findIndex((s) => s.place === to) : trip.stops.length - 1;
  const partial = a > 0 || b < trip.stops.length - 1;
  return (
    <ol className="timeline" style={{ listStyle: "none", margin: 0, padding: 0 }}>
      {trip.stops.map((stop, i) => {
        const next = trip.stops[i + 1];
        const on = i >= a && i <= b;
        const edge = partial ? i === a || i === b : i === 0 || i === trip.stops.length - 1;
        return (
          <li key={stop.place} className={"stop" + (on ? " on" : "") + (edge ? " edge" : "") + (i >= a && i < b ? " ride" : "")}>
            <span className="stop-time">{clock(stop.time)}</span>
            <span className="stop-rail" aria-hidden="true">
              <span className="stop-dot" />
              {next && <span className="stop-line" />}
            </span>
            <div style={{ minWidth: 0 }}>
              <div className="row g8 wrap">
                <span className="stop-name" style={{ color: on ? "var(--ink)" : "var(--muted)" }}>{placeLabel(stop.place)}</span>
                {partial && i === a && <span className="badge badge-accent">You get on</span>}
                {partial && i === b && <span className="badge badge-accent">You get off</span>}
              </div>
              {next && (
                <div className="stop-leg num">
                  {next.km_from_start - stop.km_from_start} km, {stop.seats_taken_to_next} of {trip.seats_total} seats taken
                </div>
              )}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

const TRIP_BADGE: Record<TripStatus, { text: string; tone: string }> = {
  pricing: { text: "Pricing", tone: "neutral" },
  priced: { text: "Price ready", tone: "warn" },
  no_price: { text: "No price yet", tone: "danger" },
  open: { text: "Open", tone: "accent" },
  cancelled: { text: "Cancelled", tone: "neutral" },
};

export function TripBadge({ trip }: { trip: Pick<Trip, "status" | "booking_open" | "full"> }) {
  let { text, tone } = TRIP_BADGE[trip.status];
  if (trip.status === "open" && trip.full) [text, tone] = ["Full", "neutral"];
  else if (trip.status === "open" && !trip.booking_open) [text, tone] = ["Booking closed", "neutral"];
  return <span className={"badge badge-" + tone}>{text}</span>;
}

const BOOKING_BADGE: Record<BookingStatus, { text: string; tone: string }> = {
  requested: { text: "Waiting for driver", tone: "warn" },
  accepted: { text: "Accepted", tone: "accent" },
  rejected: { text: "Declined", tone: "danger" },
  cancelled: { text: "Cancelled", tone: "neutral" },
};

export function BookingBadge({ status, expired, driverView = false }: { status: BookingStatus; expired: boolean; driverView?: boolean }) {
  if (expired) return <span className="badge badge-neutral">Expired</span>;
  const b = BOOKING_BADGE[status];
  const text = driverView && status === "requested" ? "Needs your answer" : driverView && status === "cancelled" ? "Cancelled by rider" : b.text;
  return <span className={"badge badge-" + b.tone}>{text}</span>;
}

export const VERDICT: Record<VerdictLabel, { text: string; tone: string }> = {
  below_cost: { text: "Below the trip's cost", tone: "accent" },
  fair: { text: "Fair price", tone: "accent" },
  above_cost: { text: "Above the trip's cost", tone: "warn" },
  well_above_cost: { text: "Well above the trip's cost", tone: "danger" },
};

// "+9.57 MAD above the trip's cost", "10.43 MAD below…", or "The fair price"
export function gapText(diff: string | number | null | undefined) {
  const d = Number(diff ?? 0);
  if (!diff || Math.abs(d) < 0.005) return "Same as the fair price";
  return (d > 0 ? "+" : "") + mad(d) + (d > 0 ? " above" : " below") + " the trip's cost";
}

// Carpula's fair price next to the driver's price: two big numbers, a bar showing the gap,
// the difference in words, and the agent's verdict when there is one.
// Fallback: with only the driver's price (no fair price yet), shows that price alone and says why.
export function PriceCompare({ fair, price, diff, pct, verdict, unit = "per seat" }: {
  fair: string | null | undefined;
  price: string | null | undefined;
  diff: string | null | undefined;
  pct?: string | null;
  verdict?: Trip["verdict"];
  unit?: string;
}) {
  if (!price) return null;
  if (!fair) {
    return (
      <div className="pc">
        <div>
          <div className="pc-label">Driver&apos;s price, {unit}</div>
          <span className="price price-lg">{Number(price).toFixed(2)}</span><span className="unit">MAD</span>
        </div>
        <p className="pc-note"><span className="row g8"><InfoIcon size={16} aria-hidden="true" /> No Carpula fair price for this trip, so there&apos;s nothing to compare it with.</span></p>
      </div>
    );
  }
  const f = Number(fair);
  const p = Number(price);
  const d = Number(diff ?? p - f);
  const up = d > 0.005;
  const down = d < -0.005;
  const fairW = up ? (f / p) * 100 : 100;
  const pctText = pct && Math.abs(Number(pct)) >= 0.05 ? ` · ${Number(pct) > 0 ? "+" : "−"}${pct.replace(/^[-+]/, "")}%` : "";
  return (
    <div className="pc">
      <div className="pc-cols">
        <div className="pc-fair">
          <div className="pc-label">Carpula fair price</div>
          <span className="price price-lg">{f.toFixed(2)}</span><span className="unit">MAD</span>
        </div>
        <div>
          <div className="pc-label">Driver&apos;s price</div>
          <span className="price price-lg">{p.toFixed(2)}</span><span className="unit">MAD</span>
        </div>
      </div>
      <div className="pc-scale" role="img" aria-label={up ? `Driver's price is ${mad(d)} above the fair price` : down ? `Driver's price is ${mad(-d)} below the fair price` : "Driver's price equals the fair price"}>
        {down ? (
          <>
            <span className="fair" style={{ width: `${(p / f) * 100}%` }} />
            <span className="under" style={{ width: `${100 - (p / f) * 100}%` }} />
          </>
        ) : (
          <>
            <span className="fair" style={{ width: `${fairW}%` }} />
            {up && <span className="over" style={{ width: `${100 - fairW}%` }} />}
          </>
        )}
      </div>
      <div className="pc-gap">
        {up || down ? (
          <><strong className={up ? "up" : "down"}>{up ? "+" : "−"}{mad(Math.abs(d))}</strong><span>{up ? "above" : "below"} the trip&apos;s cost{pctText}</span></>
        ) : (
          <span className="strong good-text">Same as the fair price</span>
        )}
        <span className="muted tiny" style={{ marginLeft: "auto" }}>{unit}</span>
      </div>
      {verdict && (
        <div className="pc-note">
          <span className="row g8 wrap">
            <ScalesIcon size={16} aria-hidden="true" />
            <span className={"badge badge-" + VERDICT[verdict.label].tone}>{VERDICT[verdict.label].text}</span>
          </span>
          <p>{verdict.note}</p>
          <span className="muted tiny">From Carpula&apos;s pricing agent. Every number comes from the trip&apos;s costs.</span>
        </div>
      )}
    </div>
  );
}
