"use client";

// The final "Horizon" system on /brand: logo, colour, type and components.
// Everything is drawn with the app's own CSS (app/globals.css) and components, so it can't drift
// from the app. data-theme="light" / "dark" forces one mode on a panel; hex values and contrast
// ratios are read from the live CSS variables after the page loads.

import { useEffect, useRef, useState } from "react";
import {
  ArrowsDownUpIcon, CheckCircleIcon, IconContext, InfoIcon, MagnifyingGlassIcon, SteeringWheelIcon, TicketIcon, WarningCircleIcon,
} from "@phosphor-icons/react";
import type { Notification } from "@/lib/api";
import { NotificationRow } from "@/components/student/NotificationBell";
import { BookingBadge, Empty, Field, PriceCompare, SkeletonCards, TripBadge } from "@/components/student/ui";
import { Logo, LogoMark } from "./Logo";
import s from "./SystemSheet.module.css";

type Theme = "light" | "dark";
const THEME_NAME: Record<Theme, string> = { light: "Light · Atlas sunset", dark: "Dark · Ifrane snow" };

/* ---------- Contrast (WCAG 2) ---------- */

function luminance(hex: string) {
  const h = hex.replace("#", "");
  const full = h.length === 3 ? [...h].map((c) => c + c).join("") : h;
  const [r, g, b] = [0, 2, 4].map((i) => {
    const c = parseInt(full.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const isHex = (v: string | undefined): v is string => !!v && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v);

// Reads CSS variables from an element once it is on screen.
function useTokens(ref: React.RefObject<HTMLElement | null>, names: string[]) {
  const [vals, setVals] = useState<Record<string, string>>({});
  const key = names.join(",");
  useEffect(() => {
    if (!ref.current) return;
    const cs = getComputedStyle(ref.current);
    setVals(Object.fromEntries(key.split(",").map((n) => [n, cs.getPropertyValue(n).trim().toLowerCase()])));
  }, [ref, key]);
  return vals;
}

function useMounted() {
  const [mounted, setMounted] = useState(false);
  useEffect(() => setMounted(true), []);
  return mounted;
}

/* ---------- Logo ---------- */

function LogoBlock() {
  return (
    <>
      <div className={s.logoRow}>
        {(["light", "dark"] as Theme[]).map((t) => (
          <div key={t} data-theme={t} className={`${s.panel} ${s.logoPanel}`}>
            <p className={s.panelName}>{THEME_NAME[t]}</p>
            <Logo size={56} />
            <div className={s.sizes}>
              <span><LogoMark size={48} />48 px</span>
              <span><LogoMark size={32} />32 px</span>
              <span><LogoMark size={16} />16 px</span>
            </div>
          </div>
        ))}
        <div className={`${s.panel} ${s.logoPanel} ${s.oneColour}`}>
          <p className={s.panelName}>One colour</p>
          <LogoMark size={64} title="Carpula logo in one colour" />
        </div>
        <div className={`${s.panel} ${s.logoPanel} ${s.reversed}`}>
          <p className={s.panelName}>Reversed</p>
          <LogoMark size={64} title="Carpula logo in one colour, reversed" />
        </div>
      </div>
      <ul className={s.files} aria-label="Logo files">
        <li><code>components/brand/Logo.tsx</code> mark and wordmark, colours from the theme</li>
        <li><code>public/logo.svg</code> mark and wordmark, switches to dark colours on its own</li>
        <li><code>public/logo-mark.svg</code> the mark alone</li>
        <li><code>app/icon.svg</code> favicon</li>
      </ul>
    </>
  );
}

/* ---------- Colour ---------- */

type Role = { token: string; name: string; use: string; text?: string[]; label?: string; min?: number };

const ROLES: Role[] = [
  { token: "--bg", name: "Background", use: "The page" },
  { token: "--surface", name: "Surface", use: "Cards and panels" },
  { token: "--ink", name: "Ink", use: "Text and headings", text: ["--bg", "--surface"] },
  { token: "--muted", name: "Muted", use: "Secondary text", text: ["--bg", "--surface"] },
  { token: "--accent", name: "Action", use: "Main buttons", label: "--accent-ink" },
  { token: "--accent-text", name: "Action text", use: "Links, active tab", text: ["--bg", "--surface"] },
  { token: "--good", name: "Fair price", use: "Carpula's price, verified, accepted", text: ["--bg", "--surface"] },
  { token: "--over", name: "Above fair", use: "What a driver adds on top", text: ["--bg", "--surface"] },
  { token: "--gold", name: "Highlight", use: "Day badges", label: "--gold-ink" },
  { token: "--line-strong", name: "Field border", use: "Inputs and selects", text: ["--bg", "--surface"], min: 3 },
];
const NAME: Record<string, string> = { "--bg": "background", "--surface": "surface" };
const ALL_TOKENS = [...new Set(ROLES.flatMap((r) => [r.token, ...(r.text ?? []), ...(r.label ? [r.label] : [])]))];

function Palette({ theme }: { theme: Theme }) {
  const ref = useRef<HTMLDivElement>(null);
  const v = useTokens(ref, ALL_TOKENS);
  return (
    <div ref={ref} data-theme={theme} className={s.panel}>
      <p className={s.panelName}>{THEME_NAME[theme]}</p>
      <ul className={s.swatches}>
        {ROLES.map((r) => {
          const hex = v[r.token];
          // Text roles: the worse of background and surface. Fills: against their own label colour.
          let check: { ratio: number; on: string } | null = null;
          if (isHex(hex) && r.label && isHex(v[r.label])) check = { ratio: contrast(hex, v[r.label]), on: "with its label" };
          if (isHex(hex) && r.text) {
            for (const bg of r.text) {
              if (!isHex(v[bg])) continue;
              const ratio = contrast(hex, v[bg]);
              if (!check || ratio < check.ratio) check = { ratio, on: "on " + NAME[bg] };
            }
          }
          const ok = check && check.ratio >= (r.min ?? 4.5);
          return (
            <li key={r.token} className={s.swatch}>
              <span className={s.chip} style={{ background: `var(${r.token})`, color: r.label ? `var(${r.label})` : undefined }} aria-hidden="true">
                {r.label ? "Aa" : null}
              </span>
              <span className={s.swText}>
                <strong>{r.name}</strong>
                <span className={s.swUse}>{r.use}</span>
                <code className={s.code}>{r.token} {hex || "…"}</code>
                {check && (
                  <span className={s.ratio} data-ok={ok || undefined}>
                    {check.ratio.toFixed(1)}:1 {check.on}{r.min ? ", 3:1 needed" : ""}
                  </span>
                )}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

/* ---------- Type ---------- */

const TYPE: { name: string; spec: string; sample: React.ReactNode }[] = [
  { name: "Display, H1", spec: "Sora 600 · 30 to 44 px", sample: <p className="h1">Rides to and from Ifrane, shared.</p> },
  { name: "H2", spec: "Sora 600 · 22 px", sample: <p className="h2">Seat requests</p> },
  { name: "H3", spec: "Sora 600 · 17 px", sample: <p className="h3">How we got the fair price</p> },
  { name: "Body", spec: "Inter 400 · 15 px · line height 1.55", sample: <p>Riders on part of the route pay this price times their share of the distance.</p> },
  { name: "Label", spec: "Inter 600 · 13 px", sample: <p className="label">Phone number</p> },
  { name: "Small", spec: "Inter 400 · 13 px", sample: <p className="small ink-2">Only Yassine Lamrani sees it, to find you at pick-up.</p> },
  { name: "Tiny", spec: "Inter 400 · 12 px", sample: <p className="tiny muted">From Carpula&apos;s pricing agent. Every number comes from the trip&apos;s costs.</p> },
  { name: "Price XL", spec: "JetBrains Mono 500 · 44 px, 38 on phones", sample: <p><span className="price price-xl">132.31</span><span className="unit">MAD</span></p> },
  { name: "Price L", spec: "JetBrains Mono 500 · 34 px", sample: <p><span className="price price-lg">80.43</span><span className="unit">MAD</span></p> },
  { name: "Price M", spec: "JetBrains Mono 500 · 22 px", sample: <p><span className="price price-md">90.00</span><span className="unit">MAD</span></p> },
];

function TypeSheet() {
  return (
    <div className={s.panel}>
      <dl className={s.typeList}>
        {TYPE.map((t) => (
          <div key={t.name} className={s.typeRow}>
            <dt><strong>{t.name}</strong><span>{t.spec}</span></dt>
            <dd>{t.sample}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

/* ---------- Components ---------- */

// Real notification texts from backend/app/notify.py.
const SAMPLE_NOTIFICATIONS: Notification[] = [
  { id: 1, kind: "seat.requested", title: "New seat request", body: "Salma Bennani asks for 1 seat(s), Ifrane → Rabat.", trip_id: 1, booking_id: 1, read: false, created_at: "2026-12-07T19:14:00Z" },
  { id: 2, kind: "rider.accepted", title: "You're accepted", body: "Youssef Alami accepted your seat, Ifrane → Rabat.", trip_id: 1, booking_id: 2, read: false, created_at: "2026-12-07T18:02:00Z" },
  { id: 3, kind: "price.ready", title: "Price ready", body: "Casablanca → Ifrane: 132.31 MAD per seat. Tap to save it.", trip_id: 2, booking_id: null, read: true, created_at: "2026-12-06T09:30:00Z" },
  { id: 4, kind: "rider.rejected", title: "Request declined", body: "Yassine Lamrani declined your request, Ifrane → Casablanca.", trip_id: 3, booking_id: 3, read: true, created_at: "2026-12-05T16:45:00Z" },
];

function Group({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <div className={s.group}>
      <h4 className={s.groupH}>{title}</h4>
      {note && <p className={s.groupNote}>{note}</p>}
      {children}
    </div>
  );
}

function Example({ caption, children }: { caption: string; children: React.ReactNode }) {
  return (
    <figure className={s.example}>
      <figcaption>{caption}</figcaption>
      <div className="card">{children}</div>
    </figure>
  );
}

function Components({ theme }: { theme: Theme }) {
  const id = (x: string) => `${theme}-${x}`;
  const mounted = useMounted(); // notification times use the viewer's time zone
  return (
    <div data-theme={theme} className={s.panel}>
      <p className={s.panelName}>{THEME_NAME[theme]}</p>

      <Group title="Buttons" note="Pills, at least 44 px tall. Press Tab to see the focus ring.">
        <div className="row g8 wrap">
          <button type="button" className="btn btn-primary">Request a seat</button>
          <button type="button" className="btn btn-secondary">Change search</button>
          <button type="button" className="btn btn-ghost">Cancel</button>
        </div>
        <div className="row g8 wrap">
          <button type="button" className="btn btn-danger btn-sm">Decline</button>
          <button type="button" className="btn btn-primary btn-sm" disabled>Saving…</button>
          <button type="button" className="btn btn-secondary btn-icon" aria-label="Swap from and to"><ArrowsDownUpIcon size={20} aria-hidden="true" /></button>
        </div>
      </Group>

      <Group title="Fields" note="Labels above, help below, a red border and a sentence when something is wrong.">
        <Field label="Phone number" htmlFor={id("phone")} help="Only the driver sees it, to find you at pick-up.">
          <input id={id("phone")} className="input" type="tel" placeholder="06 12 34 56 78" />
        </Field>
        <Field label="From" htmlFor={id("from")}>
          <select id={id("from")} className="select" defaultValue="Ifrane">
            <option value="Ifrane">Ifrane (AUI)</option>
            <option value="Rabat">Rabat</option>
            <option value="Casablanca">Casablanca</option>
          </select>
        </Field>
        <div className="stack g8">
          <Field label="Your price per seat" htmlFor={id("price")}>
            <div className="input-unit">
              <input id={id("price")} className="input mono" inputMode="decimal" defaultValue="9999" aria-invalid="true" aria-describedby={id("price-err")} />
              <span aria-hidden="true">MAD</span>
            </div>
          </Field>
          <p id={id("price-err")} className="small danger-text">Enter a price between 0.01 and 2000 MAD, with at most 2 decimals.</p>
        </div>
      </Group>

      <Group title="Status badges" note="What each status says in the app.">
        <dl className={s.badges}>
          <div><dt>Priced</dt><dd><TripBadge trip={{ status: "priced", booking_open: false, full: false }} /></dd></div>
          <div><dt>No price</dt><dd><TripBadge trip={{ status: "no_price", booking_open: false, full: false }} /></dd></div>
          <div><dt>Open</dt><dd><TripBadge trip={{ status: "open", booking_open: true, full: false }} /></dd></div>
          <div><dt>Requested</dt><dd><BookingBadge status="requested" expired={false} /></dd></div>
          <div><dt>Accepted</dt><dd><BookingBadge status="accepted" expired={false} /></dd></div>
          <div><dt>Declined</dt><dd><BookingBadge status="rejected" expired={false} /></dd></div>
        </dl>
      </Group>

      <Group title="Fair price and driver's price" note="The two prices side by side, the gap as a bar and in words. With one price, it says why.">
        <Example caption="Driver above the fair price, with the agent's verdict">
          <PriceCompare fair="80.43" price="90.00" diff="9.57" pct="11.9"
            verdict={{ label: "above_cost", note: "9.57 MAD a seat more than fuel, tolls and driving time cost on this route." }} />
        </Example>
        <Example caption="Same as the fair price">
          <PriceCompare fair="99.23" price="99.23" diff="0.00" pct="0.0" />
        </Example>
        <Example caption="Driver below the fair price">
          <PriceCompare fair="132.31" price="120.00" diff="-12.31" pct="-9.3" />
        </Example>
        <Example caption="Fallback: only the driver's price">
          <PriceCompare fair={null} price="90.00" diff={null} />
        </Example>
      </Group>

      <Group title="Notification panel" note="New items carry a tint and a dot; the icon colour says what happened.">
        <div className="popover" role="group" aria-label="Example notifications">
          <div className="notif-head">
            <p className="h3">Notifications</p>
            <span className="badge badge-accent">2 new</span>
          </div>
          <div className="list">{mounted && SAMPLE_NOTIFICATIONS.map((n) => <NotificationRow key={n.id} n={n} />)}</div>
        </div>
      </Group>

      <Group title="Tab bar and toast" note="On phones the tab bar floats at the bottom and the toast sits just above it.">
        <div className="toast">
          <CheckCircleIcon size={20} aria-hidden="true" />
          <span>Request sent to Yassine Lamrani. You&apos;ll get a notification when they answer.</span>
        </div>
        <nav className="tabbar" aria-label={`Example tab bar, ${theme}`}>
          <button type="button" aria-current="page"><MagnifyingGlassIcon size={22} aria-hidden="true" />Find a ride</button>
          <button type="button"><SteeringWheelIcon size={22} aria-hidden="true" />Offer a ride</button>
          <button type="button"><TicketIcon size={22} aria-hidden="true" />My rides</button>
        </nav>
      </Group>

      <Group title="Empty state">
        <Empty
          icon={<SteeringWheelIcon size={24} />}
          title="You're not driving anywhere yet"
          body="Going home or back to campus anyway? Offer your empty seats and split the cost of the drive."
          action={<button type="button" className="btn btn-primary"><SteeringWheelIcon size={18} aria-hidden="true" />Offer a ride</button>}
        />
      </Group>

      <Group title="Loading" note="Skeletons in the shape of the cards they stand for.">
        <SkeletonCards count={2} height={84} />
      </Group>

      <Group title="Messages">
        <div className="alert alert-danger"><WarningCircleIcon size={18} aria-hidden="true" className={s.alertIc} /><span>Can&apos;t reach the Carpula server. Is the backend running?</span></div>
        <div className="alert alert-success"><CheckCircleIcon size={18} aria-hidden="true" className={s.alertIc} /><span>Price saved. Your trip is open for requests.</span></div>
        <div className="alert alert-info"><InfoIcon size={18} aria-hidden="true" className={s.alertIc} /><span>Requests close 1 hour before departure.</span></div>
      </Group>
    </div>
  );
}

/* ---------- Sheet ---------- */

function Block({ title, note, children }: { title: string; note: string; children: React.ReactNode }) {
  return (
    <div className={s.block}>
      <div>
        <h3 className={s.blockH}>{title}</h3>
        <p className={s.note}>{note}</p>
      </div>
      {children}
    </div>
  );
}

export function SystemSheet() {
  return (
    <IconContext.Provider value={{ weight: "bold" }}>
      <div className={s.sheet}>
        <Block title="Logo · Horizon" note="A sun setting behind the Atlas, with the road we share cut out of the tile. Below 24 px the centre line drops out.">
          <LogoBlock />
        </Block>
        <Block title="Colour" note="Atlas sunset in light mode, Ifrane snow in dark mode. The app follows the device until someone presses Switch theme in the profile menu. Hex values and contrast are read from the app's CSS as you look at them.">
          <div className={s.pair}><Palette theme="light" /><Palette theme="dark" /></div>
        </Block>
        <Block title="Type" note="Sora for headings, Inter for text, JetBrains Mono for every price. One scale: 12 · 13 · 15 · 17 · 22 · 30 to 44 px.">
          <TypeSheet />
        </Block>
        <Block title="Components" note="The app's own components in both modes. Icons are Phosphor, bold. Motion runs 160 to 220 ms and stops when reduced motion is on.">
          <div className={s.pair}><Components theme="light" /><Components theme="dark" /></div>
        </Block>
      </div>
    </IconContext.Provider>
  );
}
