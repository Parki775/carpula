import { MinusIcon, PlusIcon, SealCheckIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { api, useApi, type Trip } from "@/lib/api";
import { day, mad, plural, routeLabel, span } from "@/lib/format";
import { Avatar, BackLink, ErrorNote, Facts, Field, PriceCompare, SkeletonCards, type Nav, type Route } from "./ui";

export function BookingScreen({ tripId, seg, nav }: { tripId: number; seg: Route | null; nav: Nav }) {
  const q = seg ? `?from=${encodeURIComponent(seg.from)}&to=${encodeURIComponent(seg.to)}` : "";
  const { data: t, error: loadError } = useApi<Trip>(`/trips/${tripId}${q}`);
  const [seats, setSeats] = useState(1);
  const [pickup, setPickup] = useState("");
  const [phone, setPhone] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (loadError && !t) return <ErrorNote>{loadError}</ErrorNote>;
  if (!t) return <SkeletonCards count={2} height={220} />;
  const s = t.segment;
  if (!s) return <ErrorNote>This trip doesn&apos;t stop at both of your places.</ErrorNote>;

  const maxSeats = Math.max(1, s.free_seats);
  const shown = Math.min(seats, maxSeats);
  const perSeat = s.price_per_seat ? Number(s.price_per_seat) : 0;
  const total = (perSeat + s.fee_per_seat) * shown;
  const open = t.booking_open && s.free_seats > 0;

  const send = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api(`/trips/${t.id}/bookings`, {
        body: { board: s.board, alight: s.alight, seats: shown, phone: phone.trim(), pickup: pickup.trim(), note: note.trim() },
      });
      nav.done(`Request sent to ${t.driver.name}. You'll get a notification when they answer.`);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="stack g24" onSubmit={send}>
      <BackLink onClick={() => nav.go("trip")}>Ride details</BackLink>
      <div className="stack g12">
        <h1>Request a seat</h1>
        <div className="card row g12 wrap">
          <Avatar name={t.driver.name} size={44} />
          <div className="stack g4 grow">
            <span className="strong">{routeLabel(s.board, s.alight)}</span>
            <span className="muted small"><span className="badge badge-gold" style={{ marginRight: 8 }}>{day(s.departs_at)}</span><span className="mono">{span(s.departs_at, s.arrives_at)}</span></span>
          </div>
          <span className="row g4 small good-text"><SealCheckIcon size={16} aria-hidden="true" /> {t.driver.name}</span>
        </div>
      </div>

      <div className="split">
        <div className="card stack g24">
          <div className="row between g16">
            <div className="stack g4">
              <span className="label">Seats</span>
              <span className="help">{plural(s.free_seats, "seat")} free on your part of the route</span>
            </div>
            <div className="stepper">
              <button type="button" className="btn btn-icon" disabled={shown <= 1} onClick={() => setSeats(shown - 1)} aria-label="One seat fewer">
                <MinusIcon size={18} aria-hidden="true" />
              </button>
              <span className="price" style={{ fontSize: 22 }} aria-live="polite">{shown}</span>
              <button type="button" className="btn btn-icon" disabled={shown >= maxSeats} onClick={() => setSeats(shown + 1)} aria-label="One seat more">
                <PlusIcon size={18} aria-hidden="true" />
              </button>
            </div>
          </div>
          <hr className="divider" />
          <Field label="Phone number" htmlFor="phone" help={`Only ${t.driver.name} sees it, to find you at pick-up.`}>
            <input id="phone" className="input num" type="tel" required minLength={6} value={phone} placeholder="06 12 34 56 78" onChange={(e) => setPhone(e.target.value)} autoComplete="tel" />
          </Field>
          <Field label="Pick-up spot (optional)" htmlFor="pickup">
            <input id="pickup" className="input" value={pickup} placeholder="Place Florence" onChange={(e) => setPickup(e.target.value)} />
          </Field>
          <Field label="Note for the driver (optional)" htmlFor="note">
            <input id="note" className="input" value={note} placeholder="One cabin bag" onChange={(e) => setNote(e.target.value)} />
          </Field>
        </div>

        <aside className="card stack g16 sticky">
          <h3>If {t.driver.name.split(" ")[0]} accepts</h3>
          <PriceCompare fair={s.fair_price_per_seat} price={s.price_per_seat} diff={s.diff_per_seat}
            pct={t.price_gap?.diff_pct} verdict={t.verdict} />
          <hr className="divider" />
          <Facts
            rows={[
              { label: plural(shown, "seat") + " at the driver's " + mad(s.price_per_seat), value: mad(perSeat * shown) },
              { label: "Carpula fee, " + mad(s.fee_per_seat) + " a seat", value: mad(s.fee_per_seat * shown) },
            ]}
          />
          <hr className="divider" />
          <div className="row between card-flat" style={{ padding: "14px 16px" }}>
            <span className="strong">You pay</span>
            <span><span className="price price-lg">{Number(total).toFixed(2)}</span><span className="unit">MAD</span></span>
          </div>
          <p className="muted tiny">Your request holds no seat until the driver accepts it. Nothing is charged in the app; you settle with the driver.</p>
          <ErrorNote>{error}</ErrorNote>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy || !open}>
            {busy ? "Sending…" : open ? "Send request" : "Booking closed"}
          </button>
        </aside>
      </div>
    </form>
  );
}
