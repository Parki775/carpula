"use client";

import { IconContext, MagnifyingGlassIcon, SignOutIcon, SteeringWheelIcon, TicketIcon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { signOut, useSession, type User } from "@/lib/api";
import { IFRANE } from "@/lib/format";
import { AuthScreen } from "../AuthScreen";
import { ThemeSwitch } from "../ThemeSwitch";
import { Logo } from "../brand/Logo";
import { BookingScreen } from "./BookingScreen";
import { DriveScreen } from "./DriveScreen";
import { NotificationBell } from "./NotificationBell";
import { PostScreen } from "./PostScreen";
import { ResultsScreen } from "./ResultsScreen";
import { RidesScreen } from "./RidesScreen";
import { SearchScreen } from "./SearchScreen";
import { TripScreen } from "./TripScreen";
import { Avatar, type Nav, type Route, type Screen } from "./ui";

type Tab = "search" | "post" | "rides";

const TABS: { key: Tab; label: string; icon: (on: boolean) => React.ReactNode }[] = [
  { key: "search", label: "Find a ride", icon: () => <MagnifyingGlassIcon size={22} aria-hidden="true" /> },
  { key: "post", label: "Offer a ride", icon: () => <SteeringWheelIcon size={22} aria-hidden="true" /> },
  { key: "rides", label: "My rides", icon: () => <TicketIcon size={22} aria-hidden="true" /> },
];

const TAB_OF: Record<Screen, Tab> = { search: "search", results: "search", trip: "search", booking: "search", post: "post", rides: "rides", drive: "rides" };

export function StudentApp() {
  const session = useSession();
  const isAdmin = session?.user.role === "admin";
  // Admins work in the operations console, so signing in here takes them there.
  useEffect(() => {
    if (isAdmin) window.location.replace("/admin");
  }, [isAdmin]);
  if (session === undefined || isAdmin) return null; // before the tab's sign-in is read, or while leaving for /admin
  return (
    <IconContext.Provider value={{ weight: "bold" }}>
      {session === null ? <AuthScreen mode="student" /> : <SignedIn key={session.user.id} me={session.user} />}
    </IconContext.Provider>
  );
}

function SignedIn({ me }: { me: User }) {
  const [screen, setScreen] = useState<Screen>("search");
  const [tripId, setTripId] = useState<number | null>(null);
  const [seg, setSeg] = useState<Route | null>(null);
  const [flash, setFlash] = useState("");
  const [route, setRoute] = useState<Route>({ from: "Casablanca", to: IFRANE });

  const show = (s: Screen) => {
    setScreen(s);
    window.scrollTo(0, 0);
  };

  const nav: Nav = {
    me,
    go: (s) => {
      setFlash("");
      show(s);
    },
    openTrip: (id, s) => {
      setTripId(id);
      setSeg(s ?? null);
      setFlash("");
      show("trip");
    },
    openDrive: (id) => {
      setTripId(id);
      setFlash("");
      show("drive");
    },
    done: (msg, s = "rides") => {
      setFlash(msg);
      show(s);
    },
  };

  let body: React.ReactNode;
  if (screen === "trip" && tripId != null) body = <TripScreen tripId={tripId} seg={seg} nav={nav} />;
  else if (screen === "booking" && tripId != null) body = <BookingScreen key={tripId} tripId={tripId} seg={seg} nav={nav} />;
  else if (screen === "drive" && tripId != null) body = <DriveScreen tripId={tripId} flash={flash} nav={nav} />;
  else if (screen === "results") body = <ResultsScreen route={route} setRoute={setRoute} nav={nav} />;
  else if (screen === "post") body = <PostScreen nav={nav} />;
  else if (screen === "rides") body = <RidesScreen flash={flash} nav={nav} />;
  else body = <SearchScreen route={route} setRoute={setRoute} nav={nav} />;

  const activeTab = TAB_OF[screen];

  return (
    <div style={{ minHeight: "100dvh" }}>
      <a href="#main" className="skip">Skip to content</a>
      <header className="topbar">
        <div className="container topbar-inner">
          <a href="#" className="brand" aria-label="Carpula, home" onClick={(e) => { e.preventDefault(); nav.go("search"); }}>
            <Logo size={30} />
          </a>
          <nav className="nav" aria-label="Main">
            {TABS.map((t) => (
              <button key={t.key} type="button" aria-current={activeTab === t.key ? "page" : undefined} onClick={() => nav.go(t.key)}>
                {t.icon(activeTab === t.key)}
                {t.label}
              </button>
            ))}
          </nav>
          <div className="row g4" style={{ marginLeft: "auto" }}>
            <NotificationBell nav={nav} />
            <AccountMenu me={me} />
          </div>
        </div>
      </header>

      <main id="main" className="container page">{body}</main>

      <nav className="tabbar" aria-label="Main">
        {TABS.map((t) => (
          <button key={t.key} type="button" aria-current={activeTab === t.key ? "page" : undefined} onClick={() => nav.go(t.key)}>
            {t.icon(activeTab === t.key)}
            {t.label}
          </button>
        ))}
      </nav>
    </div>
  );
}

function AccountMenu({ me }: { me: User }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => box.current && !box.current.contains(e.target as Node) && setOpen(false);
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  return (
    <div ref={box} style={{ position: "relative" }}>
      <button type="button" className="btn btn-ghost" style={{ padding: "0 6px" }} aria-label="Your account" aria-expanded={open} onClick={() => setOpen(!open)}>
        <Avatar name={me.name} size={34} />
      </button>
      {open && (
        <div className="popover fade-in" style={{ width: 260 }}>
          <div className="row g12" style={{ padding: 16 }}>
            <Avatar name={me.name} size={40} />
            <div className="grow">
              <div className="strong">{me.name}</div>
              <div className="muted small" style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{me.email}</div>
            </div>
          </div>
          <hr className="divider" />
          <div className="stack g4" style={{ padding: 8 }}>
            <ThemeSwitch />
            <button type="button" className="btn btn-ghost btn-block menu-item" onClick={signOut}>
              <SignOutIcon size={18} aria-hidden="true" /> Sign out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

