import { ArrowsDownUpIcon, CheckIcon, MinusIcon, PlusIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { api, useApi, type CarModel, type RoutePreview, type Trip } from "@/lib/api";
import { day, fmtMin, IFRANE, placeLabel, plural } from "@/lib/format";
import { ErrorNote, Facts, Field, PlaceSelect, type Nav } from "./ui";

const pad = (n: number) => String(n).padStart(2, "0");
const isoDay = (d: Date) => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());

function tomorrow() {
  const d = new Date();
  d.setDate(d.getDate() + 1);
  return isoDay(d);
}

function addMinutes(hhmm: string, m: number) {
  const [h, mm] = hhmm.split(":").map(Number);
  if (Number.isNaN(h) || Number.isNaN(mm)) return "-";
  const t = (h * 60 + mm + m) % 1440;
  return pad(Math.floor(t / 60)) + ":" + pad(t % 60);
}

export function PostScreen({ nav }: { nav: Nav }) {
  const places = useApi<string[]>("/trips/places").data ?? [];
  const [from, setFrom] = useState("Casablanca");
  const [to, setTo] = useState(IFRANE);
  const [date, setDate] = useState(tomorrow);
  const [dep, setDep] = useState("14:30");
  const [seats, setSeats] = useState(3);
  const [detour, setDetour] = useState(5);
  const [skipped, setSkipped] = useState<string[]>([]);
  const cars = useApi<CarModel[]>("/cars").data ?? [];
  const [carChoice, setCarChoice] = useState(""); // a car id, "own", or "" for the first car
  const [ownMake, setOwnMake] = useState("");
  const [ownModel, setOwnModel] = useState("");
  const car = carChoice === "own" ? null : cars.find((c) => String(c.id) === carChoice) ?? cars[0] ?? null;
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const routeOk = from !== to;
  const previewReq = useApi<RoutePreview>(routeOk ? `/trips/route?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}` : null);
  const preview = previewReq.data;
  const middle = preview ? preview.stops.slice(1, -1).map((s) => s.place) : [];
  const keptStops = middle.filter((p) => !skipped.includes(p));
  const toggleStop = (c: string) => setSkipped((s) => (s.includes(c) ? s.filter((x) => x !== c) : [...s, c]));
  const routeError = from === to ? "Pick two different places." : previewReq.error && !preview ? previewReq.error : "";
  const carSummary = car
    ? `${car.label}, ${car.fuel_type}, ${car.l_per_100km} L/100 km`
    : ownMake.trim() && ownModel.trim() ? `${ownMake.trim()} ${ownModel.trim()}, consumption looked up for you` : "Your car: make and model missing";

  const publish = async (e: React.FormEvent) => {
    e.preventDefault();
    if (routeError) return setError(routeError);
    setBusy(true);
    setError("");
    try {
      const trip = await api<Trip>("/trips", {
        body: {
          origin: from, destination: to, departure_at: `${date}T${dep}`, seats, detour_km: detour,
          skip_stops: skipped.filter((p) => middle.includes(p)),
          ...(car ? { car_model_id: car.id } : { car_make: ownMake.trim(), car_model: ownModel.trim() }),
        },
      });
      nav.openDrive(trip.id);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  };

  return (
    <form className="stack g24" onSubmit={publish}>
      <div className="stack g8">
        <h1>Offer a ride</h1>
        <p className="muted" style={{ maxWidth: "56ch" }}>Tell us where and when you&apos;re driving. Carpula works out the seat price, and you save it with one tap.</p>
      </div>

      <div className="split">
        <div className="card stack g24">
          <section className="stack g12">
            <h3 className="step-h"><span className="step-n">1</span>Route</h3>
            <div className="row g12" style={{ alignItems: "flex-end" }}>
              <div className="stack g12 grow">
                <PlaceSelect id="post-from" label="From" value={from} places={places} onChange={(v) => { setFrom(v); setError(""); }} />
                <PlaceSelect id="post-to" label="To" value={to} places={places} onChange={(v) => { setTo(v); setError(""); }} />
              </div>
              <button type="button" className="btn btn-secondary btn-icon" aria-label="Swap from and to" style={{ marginBottom: 32 }} onClick={() => { setFrom(to); setTo(from); }}>
                <ArrowsDownUpIcon size={20} aria-hidden="true" />
              </button>
            </div>
            {routeError && <p className="small danger-text">{routeError}</p>}
          </section>

          {middle.length > 0 && (
            <section className="stack g12">
              <div className="stack g4">
                <h3 className="step-h"><span className="step-n">2</span>Stops on the way</h3>
                <p className="muted small">Riders can get on or off at any stop you keep. Each seat is only taken for the stretch its rider travels.</p>
              </div>
              <div className="row g8 wrap">
                {middle.map((c) => {
                  const on = !skipped.includes(c);
                  return (
                    <button key={c} type="button" className="chip" aria-pressed={on} onClick={() => toggleStop(c)}>
                      {on && <CheckIcon size={14} aria-hidden="true" />}
                      {c}
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          <section className="stack g12">
            <div className="stack g4">
              <h3 className="step-h"><span className="step-n">{middle.length > 0 ? 3 : 2}</span>Your car</h3>
              <p className="muted small">Its fuel and consumption set the fuel cost in the price.</p>
            </div>
            <Field label="Car model" htmlFor="post-car">
              <select id="post-car" className="select" value={car ? String(car.id) : "own"} onChange={(e) => setCarChoice(e.target.value)}>
                {cars.map((c) => (
                  <option key={c.id} value={c.id}>{c.label} ({c.fuel_type}, {c.l_per_100km} L/100 km)</option>
                ))}
                <option value="own">My car isn&apos;t listed</option>
              </select>
            </Field>
            {!car && (
              <div className="stack g8">
                <div className="row g12 wrap">
                  <div className="grow" style={{ minWidth: 160 }}>
                    <Field label="Make" htmlFor="post-make">
                      <input id="post-make" className="input" required minLength={2} maxLength={60} autoComplete="off"
                        placeholder="Kia" value={ownMake} onChange={(e) => setOwnMake(e.target.value)} />
                    </Field>
                  </div>
                  <div className="grow" style={{ minWidth: 160 }}>
                    <Field label="Model and engine" htmlFor="post-model" help="As on the car's papers, e.g. Picanto 1.0 MPI.">
                      <input id="post-model" className="input" required maxLength={80} autoComplete="off"
                        placeholder="Picanto 1.0" value={ownModel} onChange={(e) => setOwnModel(e.target.value)} />
                    </Field>
                  </div>
                </div>
                <p className="muted small">Our car agent looks up its fuel consumption and an admin confirms it. Your ride is posted now and gets its price as soon as that&apos;s done.</p>
              </div>
            )}
          </section>

          <section className="stack g12">
            <h3 className="step-h"><span className="step-n">{middle.length > 0 ? 4 : 3}</span>When</h3>
            <div className="row g12 wrap">
              <div className="grow" style={{ minWidth: 160 }}>
                <Field label="Day" htmlFor="post-day">
                  <input id="post-day" className="input" type="date" required value={date} min={isoDay(new Date())} onChange={(e) => setDate(e.target.value)} />
                </Field>
              </div>
              <div className="grow" style={{ minWidth: 140 }}>
                <Field label="Departure" htmlFor="post-dep">
                  <input id="post-dep" className="input num" type="time" required value={dep} onChange={(e) => setDep(e.target.value)} />
                </Field>
              </div>
            </div>
          </section>

          <section className="row between g16 wrap">
            <div className="stack g4">
              <h3 className="step-h"><span className="step-n">{middle.length > 0 ? 5 : 4}</span>Seats to offer</h3>
              <p className="muted small">The trip&apos;s cost is split across them.</p>
            </div>
            <div className="stepper">
              <button type="button" className="btn btn-icon" disabled={seats <= 1} onClick={() => setSeats(seats - 1)} aria-label="One seat fewer"><MinusIcon size={18} aria-hidden="true" /></button>
              <span className="price" style={{ fontSize: 22 }} aria-live="polite">{seats}</span>
              <button type="button" className="btn btn-icon" disabled={seats >= 4} onClick={() => setSeats(seats + 1)} aria-label="One seat more"><PlusIcon size={18} aria-hidden="true" /></button>
            </div>
          </section>

          <section className="stack g8">
            <div className="row between">
              <label className="label" htmlFor="post-detour" style={{ fontSize: 15, color: "var(--ink)" }}>Detour to collect riders</label>
              <span><span className="price" style={{ fontSize: 18 }}>{detour}</span><span className="unit">km</span></span>
            </div>
            <input id="post-detour" type="range" min={0} max={30} step={1} value={detour} onChange={(e) => setDetour(+e.target.value)} />
          </section>
        </div>

        <aside className="card stack g16 sticky">
          <h3>Your trip</h3>
          <Facts
            rows={[
              { label: "Route", value: placeLabel(from) + " to " + placeLabel(to) },
              { label: "Leaves", value: (date ? day(date) : "-") + ", " + dep },
              { label: "Arrives about", value: preview ? addMinutes(dep, preview.minutes) : "-" },
              { label: "Distance", value: preview ? preview.km + " km, " + fmtMin(preview.minutes) : "-" },
              { label: "Stops", value: keptStops.length ? keptStops.join(", ") : "Direct" },
              { label: "Seats", value: plural(seats, "seat") },
              { label: "Car", value: carSummary },
            ]}
          />
          <div className="formula">
            <span className="pc-label">How Carpula prices a seat</span>
            <p className="mono small">(km × L/100 km ÷ 100 × fuel + tolls + min × 0.5) ÷ seats</p>
            <p className="muted small">You see the fair price a few seconds after posting, then keep it or set your own. Riders always see both.</p>
          </div>
          <ErrorNote>{error}</ErrorNote>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy}>
            {busy ? "Posting…" : "Post trip"}
          </button>
        </aside>
      </div>
    </form>
  );
}
