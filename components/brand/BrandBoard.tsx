"use client";

// Brand board (/brand): the final Horizon system first, then the directions, logos and screen
// layouts explored on the way.
// Every text/background pair here was checked for WCAG AA (4.5:1 or more).

import { useState } from "react";
import { ArrowRightIcon, CarProfileIcon, SealCheckIcon, UsersIcon } from "@phosphor-icons/react";
import { AUTH_ALT, AUTH_IMAGE, HERO_ALT, HERO_IMAGE } from "@/lib/images";
import { ScreenOptions } from "./ScreenOptions";
import { SystemSheet } from "./SystemSheet";
import s from "./BrandBoard.module.css";

type Mode = "light" | "dark";
type Vars = {
  bg: string; surface: string; surface2: string; line: string;
  ink: string; muted: string;
  accent: string; accentInk: string; accentText: string;
  good: string; goodSoft: string; tag: string; tagInk: string;
};
type Direction = {
  id: "A" | "B" | "C";
  name: string;
  pitch: string;
  type: { display: string; body: string; mono: string; names: [string, string, string] };
  feel: string;
  photo: "hero" | "auth";
  light: Vars;
  dark: Vars;
  swatches: [string, string][];
  aa: string[];
};

const DIRECTIONS: Direction[] = [
  {
    id: "A",
    name: "Atlas sunset",
    pitch: "Warm and friendly, straight from the pitch deck. Plum and cream, coral for action, gold to highlight, teal for the fair price.",
    type: { display: "var(--f-sora)", body: "var(--f-inter)", mono: "var(--f-jbm)", names: ["Sora", "Inter", "JetBrains Mono"] },
    feel: "Soft corners, pill buttons, a plum-to-coral scrim on the side-mirror sunset photo.",
    photo: "hero",
    light: { bg: "#FFF6EC", surface: "#FFFFFF", surface2: "#F8EADB", line: "#EEDCC8", ink: "#2B1B3D", muted: "#6E5A7E", accent: "#E8643C", accentInk: "#2B1B3D", accentText: "#B23F1B", good: "#1C7468", goodSoft: "#E0F2EF", tag: "#FFC857", tagInk: "#2B1B3D" },
    dark: { bg: "#1C1027", surface: "#271935", surface2: "#32223F", line: "#3E2D4D", ink: "#FFF6EC", muted: "#B9A9C6", accent: "#F07A52", accentInk: "#1C1027", accentText: "#F28B66", good: "#5CCFBF", goodSoft: "#1F3A3A", tag: "#FFC857", tagInk: "#2B1B3D" },
    swatches: [["Plum", "#2B1B3D"], ["Cream", "#FFF6EC"], ["Coral", "#E8643C"], ["Gold", "#FFC857"], ["Teal", "#2A9D8F"]],
    aa: ["Plum on cream 14.8", "Plum on coral button 4.8", "Coral text #B23F1B 5.4", "Teal text #1C7468 5.2", "Dark: cream on plum 17.0"],
  },
  {
    id: "B",
    name: "Ifrane snow",
    pitch: "Calm and editorial. Fog whites, slate ink and one deep cedar accent. Quiet confidence that lets the prices do the talking.",
    type: { display: "var(--f-instr-serif)", body: "var(--f-instr-sans)", mono: "var(--f-plex-mono)", names: ["Instrument Serif", "Instrument Sans", "IBM Plex Mono"] },
    feel: "Serif headlines with an italic accent, hairline borders, the snowy road fading into the page like fog.",
    photo: "auth",
    light: { bg: "#F4F5F2", surface: "#FFFFFF", surface2: "#ECEEEA", line: "#DDE1DC", ink: "#1A1F24", muted: "#5D6670", accent: "#2F5D57", accentInk: "#FFFFFF", accentText: "#2F5D57", good: "#2F5D57", goodSoft: "#E1ECE9", tag: "#E6E9E4", tagInk: "#1A1F24" },
    dark: { bg: "#121517", surface: "#1A1E21", surface2: "#22272B", line: "#2C3236", ink: "#ECEEEA", muted: "#9AA3AB", accent: "#8CC7BB", accentInk: "#0F1A18", accentText: "#8CC7BB", good: "#8CC7BB", goodSoft: "#1E2E2B", tag: "#22272B", tagInk: "#ECEEEA" },
    swatches: [["Fog", "#F4F5F2"], ["Slate", "#1A1F24"], ["Cedar", "#2F5D57"], ["Stone", "#5D6670"], ["Frost", "#8CC7BB"]],
    aa: ["Slate on fog 15.2", "White on cedar button 7.4", "Stone text 5.3", "Dark: frost on night 8.8"],
  },
  {
    id: "C",
    name: "Road sign",
    pitch: "Bold and unmistakable. Asphalt, bone and signal yellow, like a Moroccan highway marker. Heavy type, square corners, no fuss.",
    type: { display: "var(--f-bricolage)", body: "var(--f-bricolage)", mono: "var(--f-dm-mono)", names: ["Bricolage Grotesque", "Bricolage Grotesque", "DM Mono"] },
    feel: "2px borders, square corners, the sunset photo turned black and white with a yellow route tag.",
    photo: "hero",
    light: { bg: "#F2EEE6", surface: "#FFFFFF", surface2: "#E8E3D8", line: "#15171A", ink: "#15171A", muted: "#5E5A52", accent: "#FFCF33", accentInk: "#15171A", accentText: "#8A5A00", good: "#15171A", goodSoft: "#FFF1BF", tag: "#FFCF33", tagInk: "#15171A" },
    dark: { bg: "#121315", surface: "#1C1D20", surface2: "#26272B", line: "#F2EEE6", ink: "#F2EEE6", muted: "#A39E94", accent: "#FFCF33", accentInk: "#15171A", accentText: "#FFCF33", good: "#FFCF33", goodSoft: "#2E2A1A", tag: "#FFCF33", tagInk: "#15171A" },
    swatches: [["Asphalt", "#15171A"], ["Bone", "#F2EEE6"], ["Signal", "#FFCF33"], ["Ochre", "#8A5A00"], ["Gravel", "#5E5A52"]],
    aa: ["Asphalt on bone 15.5", "Asphalt on yellow 12.2", "Ochre text 5.9", "Dark: yellow on asphalt 11.4"],
  },
];

function varsOf(d: Direction, mode: Mode): React.CSSProperties {
  const v = d[mode];
  return {
    "--bg": v.bg, "--surface": v.surface, "--surface2": v.surface2, "--line": v.line,
    "--ink": v.ink, "--muted": v.muted, "--accent": v.accent, "--accent-ink": v.accentInk,
    "--accent-text": v.accentText, "--good": v.good, "--good-soft": v.goodSoft,
    "--tag": v.tag, "--tag-ink": v.tagInk,
    "--display": d.type.display, "--body": d.type.body, "--mono": d.type.mono,
  } as React.CSSProperties;
}

/* ---------- Logo concepts (hand-written SVG, 64-unit grid) ---------- */

type Concept = 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 | 13 | 14;
type MarkProps = { concept: Concept; fg: string; accent: string; bg: string; size: number; small?: boolean; title?: string };

export function Mark({ concept, fg, accent, bg, size, small = false, title }: MarkProps) {
  const label = title ?? "Carpula";
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label={label}>
      {concept === 1 && (
        <>
          {/* The route bends into a C: a road with a centre line between two stops. */}
          <path d="M46.1 17.9A20 20 0 1 0 46.1 46.1" fill="none" stroke={fg} strokeWidth={small ? 11 : 9} strokeLinecap="butt" />
          {!small && <path d="M46.1 17.9A20 20 0 1 0 46.1 46.1" fill="none" stroke={bg} strokeWidth={1.8} strokeDasharray="3.2 4.2" />}
          <circle cx="47.5" cy="16.5" r={small ? 7 : 6} fill={fg} />
          <circle cx="47.5" cy="47.5" r={small ? 7 : 6} fill={accent} />
        </>
      )}
      {concept === 2 && (
        <>
          {/* Two map pins sharing one point: you and your driver meet on the same road. */}
          <path
            fillRule="evenodd"
            fill={fg}
            d={`M6 19A13 13 0 0 1 19 6A13 13 0 0 1 32 19V32H19A13 13 0 0 1 6 19Z${small ? "" : "M23.5 19A4.5 4.5 0 1 0 14.5 19A4.5 4.5 0 1 0 23.5 19Z"}`}
          />
          <path
            fillRule="evenodd"
            fill={accent}
            d={`M58 45A13 13 0 0 1 45 58A13 13 0 0 1 32 45V32H45A13 13 0 0 1 58 45Z${small ? "" : "M49.5 45A4.5 4.5 0 1 0 40.5 45A4.5 4.5 0 1 0 49.5 45Z"}`}
          />
        </>
      )}
      {concept === 3 && (
        <>
          {/* The Middle Atlas pass: two peaks with a road winding up between them. */}
          <rect x="4" y="4" width="56" height="56" rx="15" fill={fg} />
          <path d="M9 50L24 26L32 37L41 20L55 50Z" fill={bg} stroke={bg} strokeWidth="2" strokeLinejoin="round" />
          <path d={small ? "M32 50C27 46 37 43 32 39" : "M32 50C26 47 38 44.5 32.5 41.5C30 40.2 31 38.6 32 37.8"} fill="none" stroke={accent === fg ? fg : accent} strokeWidth={small ? 4.5 : 3.6} strokeLinecap="round" />
        </>
      )}
      {concept === 4 && (
        <>
          {/* Two seats side by side, seen from behind: yours and the driver's. */}
          <rect x="13.5" y="7" width="12" height="9" rx="4.5" fill={fg} />
          <rect x="38.5" y="7" width="12" height="9" rx="4.5" fill={accent} />
          <rect x="9" y="19" width="21" height="38" rx="9" fill={fg} />
          <rect x="34" y="19" width="21" height="38" rx="9" fill={accent} />
        </>
      )}
      {concept === 5 && (
        <>
          {/* The trip cost split into equal seat shares; the accent share is yours. */}
          <path d="M30 34L50.78 46A24 24 0 1 1 30 10Z" fill={fg} />
          <path d="M34.5 30.5L34.5 6.5A24 24 0 0 1 55.28 42.5Z" fill={accent} />
        </>
      )}
      {concept === 6 && (
        <>
          {/* An Ifrane cedar whose trunk becomes the road. */}
          <path d="M32 6L42 19H22ZM32 13L48 31H16ZM32 23L54 43H10Z" fill={fg} stroke={fg} strokeWidth="2" strokeLinejoin="round" />
          <path d="M29 43H35L42 59H22Z" fill={accent} stroke={accent} strokeWidth="1.5" strokeLinejoin="round" />
          {!small && <path d="M32 46V57" stroke={bg} strokeWidth="1.8" strokeDasharray="3 2.6" />}
        </>
      )}
      {concept === 7 && (
        <>
          {/* The road to the horizon at sunset, like our side-mirror photo. */}
          <rect x="4" y="4" width="56" height="56" rx="15" fill={fg} />
          <path d="M19 37A13 13 0 0 1 45 37Z" fill={accent === fg ? bg : accent} />
          <path d="M30.5 37H33.5L49 56H15Z" fill={bg} />
          {!small && <path d="M32 40.5V53" stroke={fg} strokeWidth="1.8" strokeDasharray="3 2.6" />}
        </>
      )}
      {concept === 8 && (
        <>
          {/* A seat ticket: confirmed, with the route printed on it. */}
          <rect x="5" y="15" width="54" height="34" rx="8" fill={fg} />
          <circle cx="5" cy="32" r="6" fill={bg} />
          <circle cx="59" cy="32" r="6" fill={bg} />
          {!small && <path d="M17 32H38" stroke={bg} strokeWidth="2.4" strokeDasharray="3.5 3" strokeLinecap="round" />}
          <circle cx="45" cy="32" r={small ? 6 : 5} fill={accent === fg ? bg : accent} />
        </>
      )}
      {concept === 9 && (
        <>
          {/* A C made only of road dashes, ending at the destination. */}
          <path d="M46.1 17.9A20 20 0 1 0 46.1 46.1" pathLength={100} fill="none" stroke={fg} strokeWidth={small ? 11 : 9} strokeDasharray={small ? undefined : "30 5"} />
          <circle cx="47.5" cy="47.5" r={small ? 7 : 6.5} fill={accent} />
        </>
      )}
      {concept === 10 && (
        <>
          {/* A gauge whose needle rests on the fair zone. */}
          <path d="M10 46A22 22 0 0 1 54 46" fill="none" stroke={fg} strokeWidth={small ? 10 : 8} />
          <path d="M24.48 25.32A22 22 0 0 1 39.52 25.32" fill="none" stroke={accent === fg ? bg : accent} strokeWidth={small ? 10 : 8} />
          <path d="M32 46V32" stroke={fg} strokeWidth={small ? 5 : 4} strokeLinecap="round" />
          <circle cx="32" cy="46" r={small ? 6.5 : 5.5} fill={fg} />
        </>
      )}
      {concept === 11 && (
        <>
          {/* A side mirror with the road and the sun in it, like our hero photo. */}
          <path d="M8 24C8 15 14 11 23 11H48C55 11 57 16 56 22L53 43C52 50 48 53 41 53H18C11 53 8 49 8 42Z" fill={fg} />
          <path d="M31.5 30H33.5L42 50H23Z" fill={bg} />
          <circle cx="32.5" cy="23.5" r="5.5" fill={accent === fg ? bg : accent} />
        </>
      )}
      {concept === 12 && (
        <g transform="translate(0 -6)">
          {/* A route with a stop in the middle; the part you ride is highlighted. */}
          <path d="M12 50L28 34" stroke={fg} strokeWidth="6.5" strokeLinecap="round" />
          <path d="M28 34H51" stroke={accent} strokeWidth="6.5" strokeLinecap="round" />
          <circle cx="12" cy="50" r="6.5" fill={fg} />
          <circle cx="52" cy="34" r="6.5" fill={accent} />
          <circle cx="28" cy="34" r="6" fill={bg} stroke={fg} strokeWidth="3.5" />
        </g>
      )}
      {concept === 13 && (
        <>
          {/* A map pin holding one seat: a place for you on this trip. */}
          <path d="M32 59C32 59 12 39 12 25A20 20 0 0 1 52 25C52 39 32 59 32 59Z" fill={fg} />
          <rect x="23.5" y="11.5" width="6.5" height="18" rx="3.25" transform="rotate(-14 26.75 20.5)" fill={accent === fg ? bg : accent} />
          <rect x="24" y="27" width="18" height="6.5" rx="3.25" fill={accent === fg ? bg : accent} />
        </>
      )}
      {concept === 14 && (
        <>
          {/* The C road wrapped around an Ifrane cedar. */}
          <path d="M46.1 17.9A20 20 0 1 0 46.1 46.1" fill="none" stroke={fg} strokeWidth={small ? 9 : 7.5} strokeLinecap="round" />
          <path d="M32 19L37.5 26H26.5ZM32 23.5L40.5 32.5H23.5ZM32 28.5L43 38.5H21Z" fill={accent} stroke={accent} strokeWidth="1.5" strokeLinejoin="round" />
          <rect x="30.25" y="38" width="3.5" height="6" fill={accent} />
        </>
      )}
    </svg>
  );
}

const CONCEPTS: { n: Concept; name: string; idea: string }[] = [
  { n: 1, name: "The loop", idea: "A road bends into a C, with a stop at each end. The dashed centre line drops out at small sizes." },
  { n: 2, name: "Meeting point", idea: "Two map pins whose tips touch at one spot: a driver and a rider on the same road." },
  { n: 4, name: "Two seats", idea: "Two seats side by side, seen from the back seat: the driver's and yours. The simplest picture of sharing a ride." },
  { n: 5, name: "Fair share", idea: "The trip's cost split into equal seat shares, one highlighted: the fair-price idea as a symbol." },
  { n: 6, name: "Cedar road", idea: "An Ifrane cedar whose trunk turns into the road out of town." },
  { n: 7, name: "Horizon", idea: "A road running to the horizon under a setting sun, echoing the side-mirror photo." },
  { n: 8, name: "Seat ticket", idea: "A ticket with the route printed on it: a confirmed seat, nothing hidden." },
  { n: 3, name: "Atlas pass", idea: "Two Middle Atlas peaks with a road winding up between them, in an app-icon tile. Ifrane, without saying it." },
  { n: 9, name: "Dashed C", idea: "New. The C drawn as three stretches of road, ending at your destination. Lighter than the loop." },
  { n: 10, name: "Fair gauge", idea: "New. A gauge whose needle rests in the fair zone: the price check, as a symbol." },
  { n: 11, name: "Side mirror", idea: "New. A wing mirror with the road and the sun in it, straight from our hero photo." },
  { n: 12, name: "Your part of the route", idea: "New. A route with a stop in the middle; the part you ride is highlighted, because you only pay for that part." },
  { n: 13, name: "Seat pin", idea: "New. A map pin holding a seat: there's a place for you on this trip." },
  { n: 14, name: "Cedar loop", idea: "New. The C road wrapped around an Ifrane cedar: the loop and the cedar together." },
];

/* ---------- Pieces of a direction preview ---------- */

function TripCard() {
  return (
    <article className={s.trip}>
      <div className={s.tripHead}>
        <div>
          <div className={s.times}><span className={s.mono}>14:30</span><span className={s.arrow}><ArrowRightIcon size={14} weight="bold" aria-hidden="true" /></span><span className={s.mono}>17:00</span></div>
          <div className={s.route}>Ifrane (AUI) <span className={s.mutedTxt}>to</span> Rabat</div>
        </div>
        <span className={s.tag}>Tue 8 Dec</span>
      </div>
      <div className={s.driver}>
        <span className={s.avatar} aria-hidden="true">YA</span>
        <div className={s.grow}>
          <div className={s.strong}>Youssef A. <SealCheckIcon size={15} weight="fill" className={s.goodIcon} aria-label="Verified @aui.ma" /></div>
          <div className={s.meta}><CarProfileIcon size={14} weight="bold" aria-hidden="true" /> Dacia Logan dCi <span aria-hidden="true">·</span> <UsersIcon size={14} weight="bold" aria-hidden="true" /> 2 of 3 seats left</div>
        </div>
      </div>
      <div className={s.prices}>
        <div>
          <div className={s.priceLabel}>Carpula fair price</div>
          <div className={`${s.price} ${s.priceFair}`}>80.43</div>
        </div>
        <div>
          <div className={s.priceLabel}>Driver&apos;s price</div>
          <div className={s.price}>90.00</div>
        </div>
      </div>
      <div className={s.gap}>+9.57 MAD above the trip&apos;s cost <span className={s.mutedTxt}>(+11.9%)</span></div>
      <button type="button" className={s.btn}>Request a seat <ArrowRightIcon size={16} weight="bold" aria-hidden="true" /></button>
    </article>
  );
}

function Preview({ d, mode }: { d: Direction; mode: Mode }) {
  const photo = d.photo === "hero" ? { src: HERO_IMAGE, alt: HERO_ALT } : { src: AUTH_IMAGE, alt: AUTH_ALT };
  return (
    <div className={`${s.preview} ${s["dir" + d.id]}`} style={varsOf(d, mode)} data-mode={mode}>
      <div className={s.modeLabel}>{mode === "light" ? "Light" : "Dark"}</div>
      <div className={s.hero}>
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={photo.src} alt={photo.alt} className={s.heroImg} />
        <div className={s.scrim} aria-hidden="true" />
        <div className={s.heroText}>
          {d.id === "C" && <span className={s.roadTag}>Ifrane ⇄ Rabat</span>}
          <h3 className={s.headline}>
            {d.id === "B" ? <>Rides to and from Ifrane, <em>shared.</em></> : <>Rides to and from Ifrane, shared.</>}
          </h3>
        </div>
      </div>
      <div className={s.body}>
        <div className={s.btnRow}>
          <button type="button" className={s.btn}>Find a ride</button>
          <button type="button" className={s.btnSecondary}>Offer a ride</button>
        </div>
        <TripCard />
      </div>
    </div>
  );
}

function Swatches({ d }: { d: Direction }) {
  return (
    <ul className={s.swatches}>
      {d.swatches.map(([name, hex]) => (
        <li key={hex}>
          <span className={s.chip} style={{ background: hex }} aria-hidden="true" />
          <span className={s.swName}>{name}</span>
          <span className={s.swHex}>{hex}</span>
        </li>
      ))}
    </ul>
  );
}

/* ---------- Board ---------- */

export function BrandBoard() {
  const [logoDir, setLogoDir] = useState<Direction["id"] | "H">("H");
  const ld = DIRECTIONS.find((d) => d.id === (logoDir === "H" ? "A" : logoDir))!;
  const stageVars = (m: Mode) => (logoDir === "H" && m === "dark" ? DIRECTIONS[1].dark : ld[m]);

  return (
    <div className={s.board}>
      <header className={s.top}>
        <div>
          <p className={s.kicker}>Carpula · Horizon design system</p>
          <h1 className={s.title}>Carpula brand board</h1>
          <p className={s.lede}>The system the app uses now, then the directions, logos and layouts we explored to get there. Every text colour passes WCAG AA.</p>
        </div>
        <nav className={s.jump} aria-label="Sections">
          <a href="#system">1 · Final system</a>
          <a href="#directions">2 · Directions</a>
          <a href="#logos">3 · Logos</a>
          <a href="#screens">4 · Key screens</a>
        </nav>
      </header>

      <section id="system" aria-labelledby="sys-h" className={s.section}>
        <h2 id="sys-h" className={s.h2}>1 · Final system</h2>
        <p className={s.decisions}>
          <strong>Chosen:</strong> Atlas sunset in light mode, Ifrane snow in dark mode · Sora, Inter and JetBrains Mono ·
          Horizon logo · Search layout S1, photo hero: the sunset in light mode, the snowy road in dark mode · Trip layout T1, price first.
        </p>
        <SystemSheet />
      </section>

      <section id="directions" aria-labelledby="dir-h" className={s.section}>
        <h2 id="dir-h" className={s.h2}>2 · Design directions explored</h2>
        <div className={s.columns}>
          {DIRECTIONS.map((d) => (
            <div key={d.id} className={s.column}>
              <div className={s.colHead}>
                <span className={s.letter}>{d.id}</span>
                <div>
                  <h3 className={s.dirName}>{d.name}</h3>
                  {d.id !== "C" && <span className={s.pick}>{d.id === "A" ? "Chosen for light mode" : "Its colours, in dark mode"}</span>}
                  <p className={s.pitch}>{d.pitch}</p>
                </div>
              </div>
              <Swatches d={d} />
              <dl className={s.typeSpec}>
                <div><dt>Display</dt><dd style={{ fontFamily: d.type.display }}>{d.type.names[0]}</dd></div>
                <div><dt>Text</dt><dd style={{ fontFamily: d.type.body }}>{d.type.names[1]}</dd></div>
                <div><dt>Numbers</dt><dd style={{ fontFamily: d.type.mono }}>{d.type.names[2]} 80.43</dd></div>
              </dl>
              <p className={s.feel}>{d.feel}</p>
              <Preview d={d} mode="light" />
              <Preview d={d} mode="dark" />
              <p className={s.aa}><strong>Contrast checked:</strong> {d.aa.join(" · ")}</p>
            </div>
          ))}
        </div>
      </section>

      <section id="logos" aria-labelledby="logo-h" className={s.section}>
        <div className={s.logoTop}>
          <h2 id="logo-h" className={s.h2}>3 · Logo concepts explored</h2>
          <div className={s.seg} role="group" aria-label="Show logos in the colours of direction">
            <button type="button" aria-pressed={logoDir === "H"} onClick={() => setLogoDir("H")}>Your pick: A light · B dark</button>
            {DIRECTIONS.map((d) => (
              <button key={d.id} type="button" aria-pressed={logoDir === d.id} onClick={() => setLogoDir(d.id)}>
                {d.id} · {d.name}
              </button>
            ))}
          </div>
        </div>
        <div className={s.logoGrid}>
          {CONCEPTS.map((c, i) => (
            <div key={c.n} className={s.logoCard}>
              <h3 className={s.dirName}>{i + 1} · {c.name}</h3>
              {c.n === 7 && <span className={s.pick}>Chosen</span>}
              <p className={s.pitch}>{c.idea}</p>
              {(["light", "dark"] as Mode[]).map((m) => {
                const v = stageVars(m);
                const fg = v.ink;
                return (
                  <div key={m} className={s.logoStage} style={{ background: v.bg, color: v.ink }}>
                    <div className={s.lockup}>
                      <Mark concept={c.n} fg={fg} accent={v.accent} bg={v.bg} size={96} />
                      <span className={s.wordmark} style={{ fontFamily: ld.type.display }}>carpula</span>
                    </div>
                    <div className={s.sizes}>
                      <span className={s.sizeItem}><Mark concept={c.n} fg={fg} accent={v.accent} bg={v.bg} size={32} small /> <small>32 px</small></span>
                      <span className={s.sizeItem}><Mark concept={c.n} fg={fg} accent={v.accent} bg={v.bg} size={16} small /> <small>16 px</small></span>
                      <span className={s.sizeItem}>
                        <span className={s.smallLockup}><Mark concept={c.n} fg={fg} accent={v.accent} bg={v.bg} size={28} small /><span style={{ fontFamily: ld.type.display }}>carpula</span></span>
                        <small>nav bar</small>
                      </span>
                    </div>
                  </div>
                );
              })}
              <div className={s.oneColor}>
                <div className={s.logoStage} style={{ background: "#FFFFFF", color: "#111" }}>
                  <Mark concept={c.n} fg="#111111" accent="#111111" bg="#FFFFFF" size={56} title="Carpula, one colour" />
                  <small>One colour</small>
                </div>
                <div className={s.logoStage} style={{ background: "#111111", color: "#fff" }}>
                  <Mark concept={c.n} fg="#FFFFFF" accent="#FFFFFF" bg="#111111" size={56} title="Carpula, one colour reversed" />
                  <small>Reversed</small>
                </div>
              </div>
            </div>
          ))}
        </div>
      </section>
      <section id="screens" aria-labelledby="screens-h" className={s.section}>
        <h2 id="screens-h" className={s.h2}>4 · Key screen layouts explored</h2>
        <ScreenOptions />
      </section>
    </div>
  );
}
