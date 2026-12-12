"use client";

// Step 4 of the redesign: two layouts each for Search (home) and Trip detail, shown at phone
// width (390px) in the chosen look: Atlas sunset in light mode, Ifrane snow colours in dark mode,
// Sora + Inter + JetBrains Mono in both. Static mock-ups with demo data; nothing here calls the API.

import { useState } from "react";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  ArrowsDownUpIcon,
  BellIcon,
  CalendarBlankIcon,
  CarProfileIcon,
  CompassIcon,
  GasPumpIcon,
  MagnifyingGlassIcon,
  RoadHorizonIcon,
  SealCheckIcon,
  ShareNetworkIcon,
  SteeringWheelIcon,
  TicketIcon,
  TimerIcon,
  UsersIcon,
} from "@phosphor-icons/react";
import { AUTH_ALT, AUTH_IMAGE, HERO_ALT, HERO_IMAGE } from "@/lib/images";
import { Logo } from "./Logo";
import s from "./ScreenOptions.module.css";

type Mode = "light" | "dark";
const W = "bold" as const; // one icon weight everywhere

function TabBar({ active }: { active: "find" | "offer" | "rides" }) {
  const tabs = [
    { k: "find", label: "Find a ride", icon: <MagnifyingGlassIcon size={22} weight={W} aria-hidden="true" /> },
    { k: "offer", label: "Offer a ride", icon: <SteeringWheelIcon size={22} weight={W} aria-hidden="true" /> },
    { k: "rides", label: "My rides", icon: <TicketIcon size={22} weight={W} aria-hidden="true" /> },
  ] as const;
  return (
    <nav className={s.tabbar} aria-label="Main (mock-up)">
      {tabs.map((t) => (
        <span key={t.k} className={s.tab} aria-current={t.k === active ? "page" : undefined}>
          {t.icon}
          {t.label}
        </span>
      ))}
    </nav>
  );
}

function TopBar() {
  return (
    <div className={s.topbar}>
      <Logo size={26} />
      <span className={s.iconBtn} aria-label="2 new notifications"><BellIcon size={20} weight={W} aria-hidden="true" /><span className={s.dot} /></span>
    </div>
  );
}

function TripRow({ time, to, fair, price, seats }: { time: string; to: string; fair: string; price: string; seats: number }) {
  const diff = (Number(price) - Number(fair)).toFixed(2);
  return (
    <div className={s.row}>
      <div className={s.rowTime}><span className={s.mono}>{time}</span><span className={s.small}>Tue</span></div>
      <div className={s.grow}>
        <div className={s.strong}>Ifrane <ArrowRightIcon size={12} weight={W} aria-hidden="true" /> {to}</div>
        <div className={s.small}>{seats} seats left · <SealCheckIcon size={12} weight={W} className={s.good} aria-hidden="true" /> verified driver</div>
      </div>
      <div className={s.rowPrice}>
        <div className={s.monoBig}>{price}</div>
        <div className={Number(diff) > 0 ? s.gapUp : s.gapOk}>{Number(diff) > 0 ? `+${diff}` : "fair price"}</div>
      </div>
    </div>
  );
}

/* ---------- Search, option 1: photo hero with the search card overlapping it ---------- */
function SearchHero() {
  return (
    <div className={s.screen}>
      <div className={s.heroWrap}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={HERO_IMAGE} alt={HERO_ALT} className={s.heroImg} />
        <div className={s.heroScrim} aria-hidden="true" />
        <div className={s.heroTop}><TopBar /></div>
        <h3 className={s.heroTitle}>Rides to and from Ifrane, shared.</h3>
      </div>
      <div className={s.searchCard}>
        <div className={s.fieldStack}>
          <div className={s.fieldRow}><span className={s.stopDot} /><div><div className={s.label}>From</div><div className={s.value}>Ifrane (AUI)</div></div></div>
          <div className={s.fieldRow}><span className={`${s.stopDot} ${s.stopEnd}`} /><div><div className={s.label}>To</div><div className={s.value}>Rabat</div></div></div>
          <span className={s.swap} aria-label="Swap"><ArrowsDownUpIcon size={18} weight={W} aria-hidden="true" /></span>
        </div>
        <div className={s.chips}><span className={s.chipOn}>Today</span><span className={s.chip}>Tomorrow</span><span className={s.chip}><CalendarBlankIcon size={14} weight={W} aria-hidden="true" /> Pick a day</span></div>
        <span className={s.btn}>Find rides</span>
      </div>
      <div className={s.trust}>
        <span><SealCheckIcon size={16} weight={W} aria-hidden="true" /> @aui.ma only</span>
        <span><UsersIcon size={16} weight={W} aria-hidden="true" /> Seats confirmed</span>
        <span><GasPumpIcon size={16} weight={W} aria-hidden="true" /> Fair price</span>
      </div>
      <div className={s.section}>
        <div className={s.sectionHead}><h4>Leaving soon</h4><span className={s.link}>See all</span></div>
        <TripRow time="14:30" to="Rabat" fair="80.43" price="90.00" seats={2} />
        <TripRow time="16:00" to="Fez" fair="31.20" price="31.20" seats={3} />
      </div>
      <TabBar active="find" />
    </div>
  );
}

/* ---------- Search, option 2: route-first, popular routes, photo as a story card ---------- */
function SearchRoute() {
  return (
    <div className={s.screen}>
      <div className={s.pad}><TopBar /></div>
      <div className={s.pad}>
        <p className={s.kicker}>Good afternoon, Salma</p>
        <h3 className={s.bigTitle}>Where are you headed?</h3>
      </div>
      <div className={`${s.pad} ${s.routeBox}`}>
        <div className={s.routeLine} aria-hidden="true" />
        <div className={s.routeStop}><span className={s.stopDot} /><span className={s.value}>Ifrane (AUI)</span></div>
        <div className={s.routeStop}><span className={`${s.stopDot} ${s.stopEnd}`} /><span className={s.valueMuted}>Choose a city</span></div>
        <span className={`${s.swap} ${s.swapRight}`} aria-label="Swap"><ArrowsDownUpIcon size={18} weight={W} aria-hidden="true" /></span>
      </div>
      <div className={s.pad}>
        <div className={s.sectionHead}><h4>Popular this week</h4></div>
        <div className={s.popular}>
          {[["Rabat", "80.43", "6 rides"], ["Fez", "31.20", "9 rides"], ["Casablanca", "112.60", "4 rides"], ["Meknes", "29.85", "5 rides"]].map(([c, p, n]) => (
            <div key={c} className={s.popCard}>
              <div className={s.strong}>{c}</div>
              <div className={s.small}>{n}</div>
              <div className={s.popPrice}><span className={s.small}>fair from</span> <span className={s.mono}>{p}</span></div>
            </div>
          ))}
        </div>
      </div>
      <div className={s.pad}>
        <div className={s.story}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={AUTH_IMAGE} alt={AUTH_ALT} className={s.heroImg} />
          <div className={s.storyScrim} aria-hidden="true" />
          <div className={s.storyText}>
            <span className={s.storyTag}>How prices work</span>
            <strong>Fuel, tolls and time, split by seats.</strong>
            <span>The driver&apos;s price always sits next to ours.</span>
          </div>
        </div>
      </div>
      <TabBar active="find" />
    </div>
  );
}

/* ---------- Trip detail pieces ---------- */
function BackBar({ title }: { title: string }) {
  return (
    <div className={s.backBar}>
      <span className={s.iconBtn} aria-label="Back"><ArrowLeftIcon size={20} weight={W} aria-hidden="true" /></span>
      <span className={s.strong}>{title}</span>
      <span className={s.iconBtn} aria-label="Share"><ShareNetworkIcon size={20} weight={W} aria-hidden="true" /></span>
    </div>
  );
}

function Timeline() {
  return (
    <ol className={s.timeline}>
      {[["14:30", "Ifrane (AUI)", "on"], ["15:30", "Meknes", "on"], ["16:15", "Khemisset", "on"], ["17:00", "Rabat", "end"]].map(([t, n, k], i, a) => (
        <li key={n} className={s.tl}>
          <span className={s.mono}>{t}</span>
          <span className={s.tlRail} aria-hidden="true"><span className={k === "end" || i === 0 ? s.tlDotFill : s.tlDot} />{i < a.length - 1 && <span className={s.tlLine} />}</span>
          <span className={i === 0 || k === "end" ? s.strong : undefined}>{n}</span>
        </li>
      ))}
    </ol>
  );
}

function Driver() {
  return (
    <div className={s.driverCard}>
      <span className={s.avatar} aria-hidden="true">YA</span>
      <div className={s.grow}>
        <div className={s.strong}>Youssef Alami <SealCheckIcon size={15} weight={W} className={s.good} aria-label="Verified @aui.ma" /></div>
        <div className={s.small}><CarProfileIcon size={14} weight={W} aria-hidden="true" /> Dacia Logan 1.5 dCi · diesel</div>
      </div>
    </div>
  );
}

function StickyRequest() {
  return (
    <div className={s.sticky}>
      <div>
        <div className={s.monoBig}>94.00 <small>MAD</small></div>
        <div className={s.small}>90.00 + 4.00 Carpula fee</div>
      </div>
      <span className={s.btn}>Request a seat</span>
    </div>
  );
}

/* ---------- Trip, option 1: price comparison at the top, with a scale ---------- */
function TripPriceFirst() {
  return (
    <div className={s.screen}>
      <BackBar title="Tue 8 Dec" />
      <div className={s.pad}>
        <p className={s.kicker}><TimerIcon size={14} weight={W} aria-hidden="true" /> 14:30 → 17:00 · 200 km</p>
        <h3 className={s.bigTitle}>Ifrane to Rabat</h3>
      </div>
      <div className={s.pad}>
        <div className={s.priceHero}>
          <div className={s.priceCols}>
            <div className={s.fairCol}>
              <div className={s.label}>Carpula fair price</div>
              <div className={`${s.price} ${s.good}`}>80.43</div>
            </div>
            <div>
              <div className={s.label}>Driver&apos;s price</div>
              <div className={s.price}>90.00</div>
            </div>
          </div>
          <div className={s.scale} aria-label="Driver's price is 11.9% above the fair price">
            <span className={s.scaleFair} style={{ width: "89%" }} />
            <span className={s.scaleOver} style={{ width: "11%" }} />
          </div>
          <div className={s.gapLine}><strong>+9.57 MAD</strong> above the trip&apos;s cost · +11.9%</div>
          <p className={s.note}><span className={s.badge}>Above cost</span> The driver asks a little more than fuel, tolls and time. Still within normal range.</p>
        </div>
      </div>
      <div className={s.pad}><Driver /></div>
      <div className={s.pad}><div className={s.sectionHead}><h4>Route</h4><span className={s.small}>3 seats · 2 left</span></div><Timeline /></div>
      <StickyRequest />
    </div>
  );
}

/* ---------- Trip, option 2: ticket ---------- */
function TripTicket() {
  return (
    <div className={s.screen}>
      <BackBar title="Trip details" />
      <div className={s.pad}>
        <div className={s.ticket}>
          <div className={s.ticketTop}>
            <div className={s.ticketCities}>
              <div><div className={s.monoBig}>14:30</div><div className={s.strong}>Ifrane</div><div className={s.small}>AUI gate</div></div>
              <div className={s.ticketMid} aria-hidden="true"><RoadHorizonIcon size={22} weight={W} /><span className={s.small}>2 h 30</span></div>
              <div className={s.right}><div className={s.monoBig}>17:00</div><div className={s.strong}>Rabat</div><div className={s.small}>Agdal</div></div>
            </div>
            <Driver />
          </div>
          <div className={s.perf} aria-hidden="true" />
          <div className={s.ticketBottom}>
            <div className={s.priceCols}>
              <div>
                <div className={s.label}>Fair price</div>
                <div className={`${s.price} ${s.good}`}>80.43</div>
              </div>
              <div>
                <div className={s.label}>Driver asks</div>
                <div className={s.price}>90.00</div>
              </div>
            </div>
            <div className={s.gapLine}><strong>+9.57 MAD</strong> above the trip&apos;s cost <span className={s.badge}>Above cost</span></div>
          </div>
        </div>
      </div>
      <div className={s.pad}>
        <details className={s.details} open>
          <summary>How we got 80.43</summary>
          <dl className={s.breakdown}>
            <div><dt><GasPumpIcon size={15} weight={W} aria-hidden="true" /> Diesel · 200 km × 4.1 L/100 km</dt><dd>130.30</dd></div>
            <div><dt><RoadHorizonIcon size={15} weight={W} aria-hidden="true" /> Highway tolls</dt><dd>36.00</dd></div>
            <div><dt><TimerIcon size={15} weight={W} aria-hidden="true" /> Driving time · 150 min</dt><dd>75.00</dd></div>
            <div className={s.total}><dt>Whole trip ÷ 3 seats</dt><dd>241.30 ÷ 3</dd></div>
          </dl>
        </details>
      </div>
      <StickyRequest />
    </div>
  );
}

/* ---------- Fallback: only one price ---------- */
function OnePrice() {
  return (
    <div className={s.onePrice}>
      <div className={s.label}>Price per seat</div>
      <div className={s.price}>90.00</div>
      <p className={s.small}><CompassIcon size={14} weight={W} aria-hidden="true" /> No fair price for this trip yet (missing toll data), so you see the driver&apos;s price only.</p>
    </div>
  );
}

export function ScreenOptions() {
  const [mode, setMode] = useState<Mode>("light");
  const frames = [
    { group: "Search", key: "S1", built: true, name: "S1 · Photo hero", why: "The sunset photo fills the top; the search card overlaps it. Trust points and trips leaving soon below.", el: <SearchHero /> },
    { group: "Search", key: "S2", name: "S2 · Route first", why: "A big two-stop route picker, popular routes with their fair price, and the snow photo as a 'how prices work' story.", el: <SearchRoute /> },
    { group: "Trip", key: "T1", built: true, name: "T1 · Price first", why: "The two prices open the page with a scale showing the gap, the agent's label and note, then driver and route.", el: <TripPriceFirst /> },
    { group: "Trip", key: "T2", name: "T2 · Ticket", why: "The trip as a ticket: times and cities on top, prices under the perforation, and the price breakdown right below.", el: <TripTicket /> },
  ];
  return (
    <div>
      <div className={s.controls}>
        <div className={s.seg} role="group" aria-label="Preview mode">
          {(["light", "dark"] as Mode[]).map((m) => (
            <button key={m} type="button" aria-pressed={mode === m} onClick={() => setMode(m)}>
              {m === "light" ? "Light · Atlas sunset" : "Dark · Ifrane snow"}
            </button>
          ))}
        </div>
      </div>
      <div className={s.frames}>
        {frames.map((f) => (
          <figure key={f.key} className={s.figure}>
            <figcaption>
              <strong>{f.name}{"built" in f && <span className={s.built}>Built</span>}</strong>
              <span>{f.why}</span>
            </figcaption>
            <div className={`${s.phone} ${mode === "dark" ? s.dark : s.light}`}>{f.el}</div>
          </figure>
        ))}
        <figure className={s.figure}>
          <figcaption>
            <strong>Fallback · one price</strong>
            <span>When there&apos;s no fair price (missing data), the card shows the driver&apos;s price alone and says why.</span>
          </figcaption>
          <div className={`${s.phone} ${s.phoneShort} ${mode === "dark" ? s.dark : s.light}`}><div className={s.pad}><OnePrice /></div></div>
        </figure>
      </div>
    </div>
  );
}
