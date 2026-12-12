import { CheckIcon, PhoneIcon, SealCheckIcon, TrayIcon, XIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { api, useApi, type Booking, type Trip } from "@/lib/api";
import { day, fmtMin, mad, plural, routeLabel, span } from "@/lib/format";
import { Avatar, BackLink, BookingBadge, ConfirmAction, ErrorNote, Facts, Field, Flash, PriceCompare, RouteTimeline, SkeletonCards, TripBadge, type Nav } from "./ui";

// What a "no price" field means, in words a driver understands.
function missingText(field: string | null | undefined) {
  if (!field) return "Something needed for the price is missing.";
  if (field.startsWith("gas_price")) return `Today's ${field.split(":")[1] ?? "fuel"} price isn't set yet.`;
  if (field === "car_lookup") return "We're looking up your car's fuel consumption and an admin is confirming it. Your price appears here as soon as that's done.";
  if (field === "car_model") return "The trip has no car, so we can't work out the fuel cost.";
  if (field === "l_per_100km") return "Your car's consumption (L/100 km) is missing or not realistic.";
  if (field === "fuel_type") return "Your car's fuel (diesel or petrol) is missing.";
  if (field.startsWith("toll:")) return `The toll for the ${field.slice(5).replace("-", " to ")} highway isn't in the toll table yet.`;
  if (field.startsWith("toll_table:")) return `We don't know yet whether ${field.slice(11).replace("-", " to ")} is a toll road.`;
  return `The ${field} of this trip isn't valid.`;
}

export function DriveScreen({ tripId, flash, nav }: { tripId: number; flash: string; nav: Nav }) {
  const trip = useApi<Trip>(`/trips/${tripId}`, 3000);
  const requests = useApi<Booking[]>(`/trips/${tripId}/bookings`, 5000);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [own, setOwn] = useState("");

  const t = trip.data;
  if (trip.error && !t) return <div className="stack g16"><BackLink onClick={() => nav.go("rides")}>My rides</BackLink><ErrorNote>{trip.error}</ErrorNote></div>;
  if (!t) return <SkeletonCards count={2} height={200} />;

  const act = async (label: string, path: string, body?: unknown) => {
    setBusy(label);
    setError("");
    try {
      await api(path, { method: "POST", body });
      trip.reload();
      requests.reload();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  const b = t.breakdown;
  const price = t.status === "priced" ? t.fair_price : t.price;
  const ownNum = Number(own);
  const ownOk = own !== "" && ownNum > 0 && ownNum <= 2000 && /^\d+([.,]\d{1,2})?$/.test(own.trim());
  const ownDiff = ownOk && t.fair_price ? ownNum - Number(t.fair_price) : null;
  const list = requests.data ?? [];
  const waiting = list.filter((r) => r.status === "requested" && !r.expired);

  const priceCard = (where: string) => (
    <div className="card stack g16">
      {t.status === "pricing" && (
        <div className="stack g12" aria-busy="true">
          <span className="muted small">Working out your seat price</span>
          <div className="skel" style={{ height: 44, width: "60%" }} />
          <div className="skel" style={{ height: 14 }} />
          <div className="skel" style={{ height: 14, width: "80%" }} />
        </div>
      )}

      {t.status === "no_price" && (
        <div className="stack g12">
          <span className="badge badge-danger" style={{ alignSelf: "flex-start" }}>No price yet</span>
          <p className="ink-2">{missingText(t.no_price_field)} Carpula never guesses a fuel price or a toll, so your trip waits until the team adds it.</p>
          <button type="button" className="btn btn-secondary btn-block" disabled={!!busy} onClick={() => act("reprice", `/trips/${t.id}/reprice`)}>
            {busy === "reprice" ? "Trying…" : "Try again"}
          </button>
        </div>
      )}

      {price && (
        <>
          {(t.status === "priced" || !t.fair_price) && (
            <div className="stack g4">
              <span className="muted small">{t.status === "priced" ? "Carpula fair price, per seat" : "Your seat price, full route"}</span>
              <span><span className="price price-xl">{Number(price).toFixed(2)}</span><span className="unit">MAD</span></span>
            </div>
          )}
          {t.status === "open" && t.fair_price && <span className="muted small">Your seat price, full route</span>}
          {t.status !== "priced" && (
            <PriceCompare fair={t.fair_price} price={t.price} diff={t.price_gap?.diff_mad} pct={t.price_gap?.diff_pct}
              verdict={t.verdict} unit="what riders see" />
          )}
          {b && (
            <Facts
              rows={[
                ...(t.car ? [{ label: "Car", value: (t.car.label ?? "Own car") + ", " + t.car.l_per_100km + " L/100 km " + t.car.fuel_type }] : []),
                { label: "Fuel, " + t.km + " km", value: mad(b.fuel_mad) },
                { label: "Highway tolls", value: mad(b.tolls_mad) },
                { label: "Driving time, " + t.minutes + " min", value: mad(b.time_mad) },
                { label: "Whole trip ÷ " + plural(t.seats_total, "seat"), value: mad(b.trip_mad) + " ÷ " + t.seats_total },
              ]}
            />
          )}
          {t.explanation && (
            <ol className="ink-2 small stack g4" style={{ margin: 0, paddingLeft: 18 }}>
              {t.explanation.map((line) => <li key={line}>{line}</li>)}
            </ol>
          )}
          <p className="muted tiny">Riders on part of the route pay this price times their share of the distance.</p>
        </>
      )}

      {t.status === "priced" && (
        <div className="stack g12">
          <button type="button" className="btn btn-primary btn-lg btn-block" disabled={!!busy} onClick={() => act("save", `/trips/${t.id}/save-price`)}>
            {busy === "save" ? "Saving…" : "Keep the fair price and open"}
          </button>
          <hr className="divider" />
          <Field label="Or set your own price per seat" htmlFor={`own-price-${where}`}
            help={own !== "" && !ownOk ? undefined : "Higher or lower. Riders see it next to the fair price, with the difference."}>
            <div className="input-unit">
              <input id={`own-price-${where}`} className="input mono" type="text" inputMode="decimal" placeholder={t.fair_price ?? ""}
                aria-invalid={own !== "" && !ownOk} aria-describedby={own !== "" && !ownOk ? `own-err-${where}` : undefined}
                value={own} onChange={(e) => setOwn(e.target.value.replace(",", "."))} />
              <span aria-hidden="true">MAD</span>
            </div>
          </Field>
          {own !== "" && !ownOk && (
            <p id={`own-err-${where}`} className="small danger-text">Enter a price between 0.01 and 2000 MAD, with at most 2 decimals.</p>
          )}
          {ownDiff !== null && t.fair_price && (
            <div className="stack g8" aria-live="polite">
              <span className="pc-label">What riders will see</span>
              <PriceCompare fair={t.fair_price} price={ownNum.toFixed(2)} diff={ownDiff.toFixed(2)}
                pct={((ownDiff / Number(t.fair_price)) * 100).toFixed(1)} />
            </div>
          )}
          <button type="button" className="btn btn-secondary btn-block" disabled={!!busy || !ownOk}
            onClick={() => act("own", `/trips/${t.id}/save-price`, { price: ownNum })}>
            {busy === "own" ? "Saving…" : ownOk ? "Save " + mad(ownNum) + " and open" : "Save my price and open"}
          </button>
          <p className="muted tiny" style={{ textAlign: "center" }}>Once saved, the price can&apos;t change.</p>
        </div>
      )}

      {t.status === "open" && (
        <p className="alert alert-info small">
          {t.booking_open ? "Open for requests until 1 hour before you leave." : "Booking has closed for this trip."}
        </p>
      )}

      {t.status !== "cancelled" && (
        <div className="cancel-trip">
          <ConfirmAction
            label="Cancel this trip"
            question="Cancel this trip? Every rider on it is told, and it can't be undone."
            yes="Yes, cancel trip"
            no="Keep trip"
            working={busy === "cancel"}
            workingLabel="Cancelling…"
            disabled={!!busy}
            onConfirm={() => act("cancel", `/trips/${t.id}/cancel`)}
          />
        </div>
      )}
    </div>
  );

  return (
    <div className="stack g24">
      <BackLink onClick={() => nav.go("rides")}>My rides</BackLink>
      <div className="stack g8">
        <div className="row g8 wrap">
          <span className="badge badge-gold">{day(t.departs_at)}</span>
          <TripBadge trip={t} />
        </div>
        <h1>{routeLabel(t.origin, t.destination)}</h1>
        <p className="muted">{span(t.departs_at, t.arrives_at)}, {t.km} km, {fmtMin(t.minutes)}, {plural(t.seats_total, "seat")}</p>
      </div>

      <Flash>{flash}</Flash>
      <ErrorNote>{error}</ErrorNote>

      <div className="split">
        <div className="stack g24">
          {t.status !== "open" && <div className="mobile-only">{priceCard("m")}</div>}

          <section className="stack g12">
            <div className="row between">
              <h2>Seat requests</h2>
              {waiting.length > 0 && <span className="badge badge-warn">{waiting.length} waiting</span>}
            </div>
            {list.length === 0 ? (
              <div className="card-flat row g12">
                <TrayIcon size={22} className="muted" aria-hidden="true" />
                <p className="muted small">
                  {t.status === "open" ? "No requests yet. Riders searching any part of your route can find this trip." : "Riders can request seats once you save the price."}
                </p>
              </div>
            ) : (
              <div className="stack g12">
                {list.map((r) => (
                  <div key={r.id} className="card stack g12">
                    <div className="row g12">
                      <Avatar name={r.rider.name} size={40} />
                      <div className="stack grow">
                        <span className="strong row g4">{r.rider.name} <SealCheckIcon size={15} className="good-text" aria-label="Verified @aui.ma" /></span>
                        <span className="muted small">{routeLabel(r.board, r.alight)}, {plural(r.seats, "seat")}, pick-up {span(r.departs_at, r.arrives_at).split(" - ")[0]}</span>
                      </div>
                      <BookingBadge status={r.status} expired={r.expired} driverView />
                    </div>
                    {(r.phone || r.pickup || r.note) && (
                      <div className="card-flat small ink-2 stack g4" style={{ padding: 12 }}>
                        {r.phone && <span className="row g8"><PhoneIcon size={16} aria-hidden="true" /><a href={"tel:" + r.phone.replace(/\s/g, "")}>{r.phone}</a></span>}
                        {r.pickup && <span>Pick-up: {r.pickup}</span>}
                        {r.note && <span>Note: {r.note}</span>}
                      </div>
                    )}
                    <div className="row between g12 wrap">
                      <span className="small muted">Pays <span className="price" style={{ fontSize: 16, color: "var(--ink)" }}>{Number(r.price_per_seat).toFixed(2)}</span><span className="unit">MAD</span> a seat</span>
                      {r.status === "requested" && !r.expired && (
                        <div className="row g8 answer">
                          <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={() => act("r" + r.id, `/bookings/${r.id}/reject`)}>
                            <XIcon size={16} aria-hidden="true" /> {busy === "r" + r.id ? "Declining…" : "Decline"}
                          </button>
                          <button type="button" className="btn btn-primary" disabled={!!busy} onClick={() => act("a" + r.id, `/bookings/${r.id}/accept`)}>
                            <CheckIcon size={16} aria-hidden="true" /> {busy === "a" + r.id ? "Accepting…" : "Accept"}
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          {t.status === "open" && <div className="mobile-only">{priceCard("m")}</div>}

          <section className="card stack g16">
            <h3>Route and seats</h3>
            <RouteTimeline trip={t} />
          </section>
        </div>

        <aside className="sticky desktop-only">{priceCard("d")}</aside>
      </div>
    </div>
  );
}
