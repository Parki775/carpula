import { ArrowsDownUpIcon, CarIcon, SealCheckIcon, SteeringWheelIcon, UsersIcon } from "@phosphor-icons/react";
import { useApi, type Booking, type Trip } from "@/lib/api";
import { clock, day, mad, placeLabel, plural, routeLabel } from "@/lib/format";
import { Avatar, BackLink, Empty, ErrorNote, SkeletonCards, VERDICT, type Nav, type Route } from "./ui";

export function ResultsScreen({ route, setRoute, nav }: { route: Route; setRoute: (r: Route) => void; nav: Nav }) {
  const q = `/trips?from=${encodeURIComponent(route.from)}&to=${encodeURIComponent(route.to)}`;
  const { data: matches, error, loading } = useApi<Trip[]>(q, 10000);
  const mine = useApi<Booking[]>("/bookings/mine").data ?? [];
  const requested = new Set(mine.filter((b) => b.status === "requested" || b.status === "accepted").map((b) => b.trip_id));

  return (
    <div className="stack g24">
      <div className="stack g12">
        <BackLink onClick={() => nav.go("search")}>Search</BackLink>
        <div className="row between g16 wrap">
          <div className="stack g4">
            <h1 style={{ fontSize: 32 }}>{routeLabel(route.from, route.to)}</h1>
            <p className="muted">
              {matches ? (matches.length === 1 ? "1 ride" : matches.length + " rides") + " open for requests, soonest first" : "Looking for rides…"}
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => setRoute({ from: route.to, to: route.from })}>
            <ArrowsDownUpIcon size={16} aria-hidden="true" /> Return trip
          </button>
        </div>
      </div>

      <ErrorNote>{error}</ErrorNote>
      {loading && !matches && <SkeletonCards count={3} height={150} />}

      {matches && matches.length === 0 && (
        <Empty
          icon={<CarIcon size={22} />}
          title="No rides on this route yet"
          body="Rides show up here once their driver saves the price, including longer trips that pass through both places. Driving this way yourself? Offer the seats."
          action={
            <button type="button" className="btn btn-primary" onClick={() => nav.go("post")}>
              <SteeringWheelIcon size={18} aria-hidden="true" /> Offer a ride
            </button>
          }
        />
      )}

      <div className="stack g12">
        {matches?.map((t) => {
          const s = t.segment!;
          const longer = t.origin !== route.from || t.destination !== route.to;
          const diff = Number(s.diff_per_seat ?? 0);
          return (
            <button key={t.id} type="button" className="card clickable ride-card" onClick={() => nav.openTrip(t.id, route)}>
              <div className="ride-top">
                <span className="badge badge-gold">{day(s.departs_at)}</span>
                {requested.has(t.id) && <span className="badge badge-accent">You requested this</span>}
                {longer && <span className="badge badge-neutral">Part of {routeLabel(t.origin, t.destination)}</span>}
              </div>
              <div className="ride-mid">
                <ol className="ride-route" aria-label={`${clock(s.departs_at)} ${placeLabel(route.from)} to ${clock(s.arrives_at)} ${placeLabel(route.to)}`}>
                  <li><span className="mono">{clock(s.departs_at)}</span><span className="ride-dot" aria-hidden="true" /><span className="strong">{placeLabel(route.from)}</span></li>
                  <li><span className="mono">{clock(s.arrives_at)}</span><span className="ride-dot end" aria-hidden="true" /><span className="strong">{placeLabel(route.to)}</span></li>
                </ol>
                <div className="ride-price">
                  <span><span className="price price-md">{Number(s.price_per_seat).toFixed(2)}</span><span className="unit">MAD</span></span>
                  {s.fair_price_per_seat ? (
                    Math.abs(diff) < 0.005
                      ? <span className="ride-gap good-text">Fair price</span>
                      : <span className="ride-gap"><span className="muted">fair </span><span className="mono good-text">{Number(s.fair_price_per_seat).toFixed(2)}</span> <span className={diff > 0 ? "warn-text mono" : "good-text mono"}>{diff > 0 ? "+" : "−"}{Math.abs(diff).toFixed(2)}</span></span>
                  ) : <span className="ride-gap muted">no fair price</span>}
                  <span className="muted tiny">+ {mad(s.fee_per_seat)} fee</span>
                </div>
              </div>
              <div className="ride-bottom">
                <span className="row g8"><Avatar name={t.driver.name} size={28} /> <span className="strong ink-2">{t.driver.name}</span> <SealCheckIcon size={15} className="good-text" aria-label="Verified @aui.ma" /></span>
                <span className="row g4"><UsersIcon size={15} aria-hidden="true" /> {plural(s.free_seats, "seat")} free</span>
                <span className="num">{s.km} km</span>
                {t.verdict && <span className={"badge badge-" + VERDICT[t.verdict.label].tone}>{VERDICT[t.verdict.label].text}</span>}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
