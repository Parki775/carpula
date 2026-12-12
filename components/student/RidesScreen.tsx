import { CaretRightIcon, MagnifyingGlassIcon, SteeringWheelIcon, TicketIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { api, useApi, type Booking, type Trip } from "@/lib/api";
import { dayParts, plural, routeLabel, span } from "@/lib/format";
import { BookingBadge, ConfirmAction, Empty, ErrorNote, Flash, SkeletonCards, TripBadge, type Nav } from "./ui";

function DateBlock({ iso }: { iso: string }) {
  const d = dayParts(iso);
  return (
    <div className="date-block">
      <span className="display strong" style={{ fontSize: 22, lineHeight: 1 }}>{d.day}</span>
      <span className="tiny strong">{d.month}</span>
    </div>
  );
}

export function RidesScreen({ flash, nav }: { flash: string; nav: Nav }) {
  const trips = useApi<Trip[]>("/trips/mine", 8000);
  const bookings = useApi<Booking[]>("/bookings/mine", 8000);
  const [tab, setTab] = useState<"riding" | "driving">("riding");
  const [error, setError] = useState("");
  const [cancelling, setCancelling] = useState<number | null>(null);

  const cancel = async (b: Booking) => {
    setError("");
    setCancelling(b.id);
    try {
      await api(`/bookings/${b.id}/cancel`, { method: "POST" });
      bookings.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setCancelling(null);
    }
  };

  const driving = (trips.data ?? []).filter((t) => t.status !== "cancelled");
  const riding = (bookings.data ?? []).filter((b) => b.status !== "cancelled");
  const waitingOnMe = driving.filter((t) => t.status === "priced").length;

  return (
    <div className="stack g24">
      <div className="row between g16 wrap">
        <h1>My rides</h1>
        <div className="seg" role="group" aria-label="Show">
          <button type="button" aria-pressed={tab === "riding"} onClick={() => setTab("riding")}>
            <TicketIcon size={16} aria-hidden="true" /> Riding
          </button>
          <button type="button" aria-pressed={tab === "driving"} onClick={() => setTab("driving")}>
            <SteeringWheelIcon size={16} aria-hidden="true" /> Driving
            {waitingOnMe > 0 && <span className="badge badge-warn" style={{ padding: "0 7px" }}>{waitingOnMe}</span>}
          </button>
        </div>
      </div>

      <Flash>{flash}</Flash>
      <ErrorNote>{error || trips.error || bookings.error}</ErrorNote>

      {tab === "riding" && (
        bookings.loading ? <SkeletonCards /> : riding.length === 0 ? (
          <Empty
            icon={<TicketIcon size={22} />}
            title="No seat requests yet"
            body="Find a ride on your route and request a seat. It shows up here with the driver's answer."
            action={<button type="button" className="btn btn-primary" onClick={() => nav.go("search")}><MagnifyingGlassIcon size={18} aria-hidden="true" /> Find a ride</button>}
          />
        ) : (
          <div className="stack g12">
            {riding.map((b) => (
              <div key={b.id} className="card clickable row g16" role="button" tabIndex={0} aria-label={`Open ${routeLabel(b.board, b.alight)}`} onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); nav.openTrip(b.trip_id, { from: b.board, to: b.alight }); } }} onClick={() => nav.openTrip(b.trip_id, { from: b.board, to: b.alight })}>
                <DateBlock iso={b.departs_at} />
                <div className="stack g4 grow">
                  <span className="strong">{routeLabel(b.board, b.alight)}</span>
                  <span className="muted small">{span(b.departs_at, b.arrives_at)} with {b.driver.name}, {plural(b.seats, "seat")}</span>
                  <div className="row g8 wrap ride-actions" style={{ marginTop: 4 }}>
                    <BookingBadge status={b.status} expired={b.expired} />
                    {(b.status === "requested" || b.status === "accepted") && !b.expired && (
                      <ConfirmAction
                        look="link"
                        label="Cancel"
                        question={`Cancel your seat request with ${b.driver.name}? They're told, and it can't be undone.`}
                        yes="Yes, cancel request"
                        no="Keep it"
                        working={cancelling === b.id}
                        workingLabel="Cancelling…"
                        onConfirm={() => cancel(b)}
                      />
                    )}
                    <span className="ride-pay" title="Including the Carpula fee"><span className="price" style={{ fontSize: 18 }}>{Number(b.to_pay).toFixed(2)}</span><span className="unit">MAD</span></span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )
      )}

      {tab === "driving" && (
        trips.loading ? <SkeletonCards /> : driving.length === 0 ? (
          <Empty
            icon={<SteeringWheelIcon size={22} />}
            title="You're not driving anywhere yet"
            body="Going home or back to campus anyway? Offer your empty seats and split the cost of the drive."
            action={<button type="button" className="btn btn-primary" onClick={() => nav.go("post")}><SteeringWheelIcon size={18} aria-hidden="true" /> Offer a ride</button>}
          />
        ) : (
          <div className="stack g12">
            {driving.map((t) => (
              <div key={t.id} className="card clickable row g16" role="button" tabIndex={0} aria-label={`Manage ${routeLabel(t.origin, t.destination)}`} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); nav.openDrive(t.id); } }} onClick={() => nav.openDrive(t.id)}>
                <DateBlock iso={t.departs_at} />
                <div className="stack g4 grow">
                  <span className="strong">{routeLabel(t.origin, t.destination)}</span>
                  <span className="muted small">{span(t.departs_at, t.arrives_at)}, {plural(t.seats_total, "seat")}</span>
                  <div className="row between g8 wrap" style={{ marginTop: 4 }}>
                    <TripBadge trip={t} />
                    <span>{(t.price ?? t.suggested_price) ? <><span className="price" style={{ fontSize: 18 }}>{Number(t.price ?? t.suggested_price).toFixed(2)}</span><span className="unit">MAD a seat</span></> : <span className="muted small">No price yet</span>}</span>
                  </div>
                </div>
                <CaretRightIcon size={18} className="muted" aria-hidden="true" style={{ flex: "none" }} />
              </div>
            ))}
          </div>
        )
      )}
    </div>
  );
}
