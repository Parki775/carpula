import { ArrowRightIcon, ArrowsDownUpIcon, CurrencyCircleDollarIcon, MagnifyingGlassIcon, ScalesIcon, SealCheckIcon, SteeringWheelIcon, UserPlusIcon, UsersIcon } from "@phosphor-icons/react";
import { useApi, type Booking } from "@/lib/api";
import { dayParts, routeLabel, span } from "@/lib/format";
import { HERO_ALT, HERO_DARK_ALT, HERO_DARK_IMAGE, HERO_IMAGE } from "@/lib/images";
import { BookingBadge, PlaceSelect, type Nav, type Route } from "./ui";

const STEPS = [
  { icon: <SteeringWheelIcon size={20} />, title: "A driver posts the trip", body: "Route, stops, time and seats. Never a fare." },
  { icon: <CurrencyCircleDollarIcon size={20} />, title: "Carpula prices it", body: "Fuel, tolls and time, split by seats." },
  { icon: <UserPlusIcon size={20} />, title: "You request a seat", body: "Pay only for the part of the road you ride." },
];

export function SearchScreen({ route, setRoute, nav }: { route: Route; setRoute: (r: Route) => void; nav: Nav }) {
  const places = useApi<string[]>("/trips/places").data ?? [];
  const bookings = useApi<Booking[]>("/bookings/mine").data ?? [];

  const now = Date.now();
  const next = bookings
    .filter((b) => (b.status === "accepted" || (b.status === "requested" && !b.expired)) && Date.parse(b.departs_at) > now)
    .sort((a, b) => Date.parse(a.departs_at) - Date.parse(b.departs_at))[0];

  return (
    <div className="stack g32">
      <section className="hero">
        <div className="photo hero-photo">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {/* Sunset in light mode, the snowy road in dark mode. Both lazy, so only the one on screen downloads. */}
          <img className="light-only" src={HERO_IMAGE} alt={HERO_ALT} loading="lazy" />
          <img className="dark-only" src={HERO_DARK_IMAGE} alt={HERO_DARK_ALT} loading="lazy" />
          <div className="photo-text">
            <h1 className="hero-title">Rides to and from Ifrane, shared.</h1>
            <p className="hero-sub">Grab a seat with another AUI student, or offer yours. The road itself sets a fair price.</p>
          </div>
        </div>

        <form
          className="card stack g16 search-card"
          aria-label="Find a ride"
          onSubmit={(e) => {
            e.preventDefault();
            nav.go("results");
          }}
        >
          <div className="row g12" style={{ alignItems: "flex-end" }}>
            <div className="stack g12 grow">
              <PlaceSelect id="from" label="From" value={route.from} places={places} onChange={(from) => setRoute({ ...route, from })} />
              <PlaceSelect id="to" label="To" value={route.to} places={places} onChange={(to) => setRoute({ ...route, to })} />
            </div>
            <button
              type="button" className="btn btn-secondary btn-icon" aria-label="Swap from and to"
              style={{ marginBottom: 34 }} onClick={() => setRoute({ from: route.to, to: route.from })}
            >
              <ArrowsDownUpIcon size={20} aria-hidden="true" />
            </button>
          </div>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={route.from === route.to}>
            <MagnifyingGlassIcon size={20} aria-hidden="true" />
            Find rides
          </button>
          <div className="trust" aria-label="Why it's safe">
            <span><SealCheckIcon size={16} aria-hidden="true" /> @aui.ma accounts only</span>
            <span><UsersIcon size={16} aria-hidden="true" /> Seats confirmed by the driver</span>
            <span><ScalesIcon size={16} aria-hidden="true" /> Fair price shown</span>
          </div>
        </form>
      </section>

      {next && (
        <section className="stack g12">
          <h2>Your next ride</h2>
          <button
            type="button"
            className="card clickable row g16"
            style={{ border: 0, textAlign: "left", width: "100%" }}
            onClick={() => nav.openTrip(next.trip_id, { from: next.board, to: next.alight })}
          >
            <div className="stack" style={{ alignItems: "center", minWidth: 52 }}>
              <span className="display strong" style={{ fontSize: 28, lineHeight: 1 }}>{dayParts(next.departs_at).day}</span>
              <span className="muted small">{dayParts(next.departs_at).month}</span>
            </div>
            <div className="stack g4 grow">
              <span className="strong">{routeLabel(next.board, next.alight)}</span>
              <span className="muted small num">{span(next.departs_at, next.arrives_at)} with {next.driver.name}</span>
            </div>
            <div className="stack g4" style={{ alignItems: "flex-end" }}>
              <span className="price price-md">{Number(next.price_per_seat).toFixed(2)}<span className="unit">MAD</span></span>
              <BookingBadge status={next.status} expired={next.expired} />
            </div>
          </button>
        </section>
      )}

      <section className="card-flat" style={{ padding: 24 }} aria-label="How Carpula works">
        <ol className="row g24 wrap" style={{ listStyle: "none", margin: 0, padding: 0, alignItems: "flex-start" }}>
          {STEPS.map((s, i) => (
            <li key={s.title} className="row g12 grow" style={{ minWidth: 220, alignItems: "flex-start" }}>
              <span className="avatar" style={{ width: 40, height: 40 }} aria-hidden="true">{s.icon}</span>
              <div className="stack g4 grow">
                <span className="strong">{s.title}</span>
                <span className="muted small">{s.body}</span>
              </div>
              {i < STEPS.length - 1 && <ArrowRightIcon className="desktop-only" size={18} style={{ color: "var(--muted)", marginTop: 10 }} aria-hidden="true" />}
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
