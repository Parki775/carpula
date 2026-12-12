import { CarProfileIcon, SealCheckIcon } from "@phosphor-icons/react";
import { useApi, type Booking, type Trip } from "@/lib/api";
import { day, fmtMin, mad, plural, routeLabel, span } from "@/lib/format";
import { Avatar, BackLink, BookingBadge, ErrorNote, Facts, PriceCompare, RouteTimeline, SkeletonCards, type Nav, type Route } from "./ui";

export function TripScreen({ tripId, seg, nav }: { tripId: number; seg: Route | null; nav: Nav }) {
  const q = seg ? `?from=${encodeURIComponent(seg.from)}&to=${encodeURIComponent(seg.to)}` : "";
  const { data: t, error } = useApi<Trip>(`/trips/${tripId}${q}`, 10000);
  const myBookings = useApi<Booking[]>("/bookings/mine", 10000).data ?? [];
  const existing = myBookings.find((b) => b.trip_id === tripId && (b.status === "requested" || b.status === "accepted"));

  if (error && !t) return <div className="stack g16"><BackLink onClick={() => nav.go("results")}>Results</BackLink><ErrorNote>{error}</ErrorNote></div>;
  if (!t) return <SkeletonCards count={2} height={200} />;

  const s = t.segment;
  const mine = t.driver.id === nav.me.id;
  const partial = !!s && (s.board !== t.origin || s.alight !== t.destination);
  const canRequest = !mine && !existing && t.booking_open && !!s && s.free_seats > 0;

  let cta = "Request a seat";
  if (mine) cta = "This is your trip";
  else if (existing) cta = existing.status === "accepted" ? "You're on this ride" : "Request sent";
  else if (!t.booking_open) cta = "Booking closed";
  else if (!s || s.free_seats < 1) cta = "No free seat";

  return (
    <div className="stack g16">
      <BackLink onClick={() => nav.go("results")}>Results</BackLink>
      <div className="trip-layout">
        <header className="trip-head stack g8">
          <span className="row g8 wrap muted small">
            <span className="badge badge-gold">{day(t.departs_at)}</span>
            <span className="num">{s ? span(s.departs_at, s.arrives_at) : span(t.departs_at, t.arrives_at)}</span>
            <span aria-hidden="true">·</span>
            <span className="num">{s ? s.km : t.km} km</span>
          </span>
          <h1>{s ? routeLabel(s.board, s.alight) : routeLabel(t.origin, t.destination)}</h1>
          {partial && <p className="muted">Part of {t.driver.name}&apos;s {routeLabel(t.origin, t.destination)} trip</p>}
        </header>

        <section className="trip-price card stack g16" aria-label="Price">
          {s && (
            <PriceCompare fair={s.fair_price_per_seat} price={s.price_per_seat} diff={s.diff_per_seat}
              pct={t.price_gap?.diff_pct} verdict={t.verdict} unit={partial ? "per seat, your part" : "per seat"} />
          )}
          <div className="row between g8 card-flat" style={{ padding: "12px 14px" }}>
            <span className="small ink-2">You pay per seat</span>
            <span className="small">
              <span className="price" style={{ fontSize: 18 }}>{(Number(s?.price_per_seat ?? 0) + Number(s?.fee_per_seat ?? 4)).toFixed(2)}</span><span className="unit">MAD</span>
              <span className="muted tiny" style={{ display: "block", textAlign: "right" }}>incl. {mad(s?.fee_per_seat ?? 4)} Carpula fee</span>
            </span>
          </div>
          {s && (
            <Facts
              rows={[
                { label: "Free seats on your part", value: s.free_seats + " of " + t.seats_total },
                ...(partial ? [{ label: "Full-route seat price", value: mad(t.price) }] : []),
                ...(t.car ? [{ label: "Car", value: t.car.label ?? "Own car" }] : []),
              ]}
            />
          )}
          {existing && (
            <div className="row between g8 card-flat" style={{ padding: 12 }}>
              <span className="small">Your request, {plural(existing.seats, "seat")}</span>
              <BookingBadge status={existing.status} expired={existing.expired} />
            </div>
          )}
          <button type="button" className="btn btn-primary btn-lg btn-block desktop-only" disabled={!canRequest} onClick={() => nav.go("booking")}>
            {cta}
          </button>
          {mine && (
            <button type="button" className="btn btn-secondary btn-block" onClick={() => nav.openDrive(t.id)}>Manage this trip</button>
          )}
          <p className="muted tiny">
            {t.booking_open ? "Requests close 1 hour before departure. " : ""}The driver accepts or declines each request, and nothing is charged in the app.
          </p>
        </section>

        <div className="trip-main stack g16">
          <div className="card row g12">
            <Avatar name={t.driver.name} size={48} />
            <div className="stack g4 grow">
              <span className="strong">{t.driver.name}</span>
              <span className="row g4 small good-text"><SealCheckIcon size={16} aria-hidden="true" /> Verified @aui.ma student</span>
              {t.car && <span className="row g4 muted small"><CarProfileIcon size={16} aria-hidden="true" /> {t.car.label ?? "Own car"}</span>}
            </div>
          </div>

          <div className="card stack g16">
            <div className="row between g12 wrap">
              <h3>Route</h3>
              <span className="muted small"><span className="num">{t.km}</span> km, about {fmtMin(t.minutes)}, detour up to <span className="num">{t.detour_km}</span> km</span>
            </div>
            <RouteTimeline trip={t} from={s?.board} to={s?.alight} />
          </div>

          {(t.breakdown || t.explanation) && (
            <div className="card-flat stack g12">
              <h3>How we got the fair price</h3>
              {t.explanation ? (
                <ol className="ink-2 small stack g4" style={{ margin: 0, paddingLeft: 18 }}>
                  {t.explanation.map((line) => <li key={line}>{line}</li>)}
                </ol>
              ) : t.breakdown && (
                <Facts
                  rows={[
                    { label: "Fuel, " + t.km + " km at " + (t.car?.l_per_100km ?? "?") + " L/100 km", value: mad(t.breakdown.fuel_mad) },
                    { label: "Highway tolls", value: mad(t.breakdown.tolls_mad) },
                    { label: "Driving time, " + t.minutes + " min at 0.5 MAD", value: mad(t.breakdown.time_mad) },
                    { label: "Whole trip, split across " + plural(t.seats_total, "seat"), value: mad(t.breakdown.per_seat_mad) },
                  ]}
                />
              )}
              <p className="muted tiny">
                This is what the trip costs to drive, split by the seats. The driver may ask more or less; you see both before you request.
                {partial ? " On part of the road, both prices are scaled by your share of the distance." : ""}
              </p>
            </div>
          )}
        </div>
      </div>

      <div className="action-bar mobile-only">
        <div className="stack grow">
          <span><span className="price" style={{ fontSize: 22 }}>{(Number(s?.price_per_seat ?? 0) + Number(s?.fee_per_seat ?? 4)).toFixed(2)}</span><span className="unit">MAD</span></span>
          <span className="muted tiny">{mad(s?.price_per_seat)} + {mad(s?.fee_per_seat ?? 4)} fee</span>
        </div>
        <button type="button" className="btn btn-primary" disabled={!canRequest} onClick={() => nav.go("booking")}>{cta}</button>
      </div>
    </div>
  );
}
