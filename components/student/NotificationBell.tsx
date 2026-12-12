"use client";

import { BellIcon, CheckCircleIcon, CurrencyCircleDollarIcon, UserPlusIcon, XCircleIcon } from "@phosphor-icons/react";
import { useEffect, useRef, useState } from "react";
import { api, useApi, type Notification } from "@/lib/api";
import { plural, when } from "@/lib/format";
import type { Nav } from "./ui";

// Icon and colour per kind: teal for good news, red for a no, gold for a price, coral for something to answer.
const KIND: Record<string, { icon: React.ReactNode; tone: string }> = {
  "price.ready": { icon: <CurrencyCircleDollarIcon size={18} />, tone: "gold" },
  "seat.requested": { icon: <UserPlusIcon size={18} />, tone: "accent" },
  "rider.accepted": { icon: <CheckCircleIcon size={18} />, tone: "good" },
  "rider.rejected": { icon: <XCircleIcon size={18} />, tone: "danger" },
};

// "Price ready", "New seat request", "You're accepted"... from the notification service.
export function NotificationBell({ nav }: { nav: Nav }) {
  const { data, reload } = useApi<Notification[]>("/notifications", 5000);
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const unread = (data ?? []).filter((n) => !n.read).length;

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", esc);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", esc);
    };
  }, [open]);

  const pick = (n: Notification) => {
    setOpen(false);
    if (!n.read) api(`/notifications/${n.id}/read`, { method: "POST" }).then(reload, () => {});
    if (n.trip_id == null) return;
    // Drivers manage their trip; riders see their requests.
    if (["price.ready", "seat.requested", "seat.cancelled"].includes(n.kind)) nav.openDrive(n.trip_id);
    else nav.go("rides");
  };

  return (
    <div ref={box} className="bell-wrap">
      <button
        type="button"
        className="btn btn-ghost btn-icon bell"
        aria-label={unread ? plural(unread, "new notification") : "Notifications"}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <BellIcon size={22} aria-hidden="true" />
        {unread > 0 && <span className="bell-count num" aria-hidden="true">{unread}</span>}
      </button>
      {open && (
        <div className="popover fade-in" role="dialog" aria-label="Notifications">
          <div className="notif-head">
            <h3>Notifications</h3>
            {unread > 0 && <span className="badge badge-accent">{unread} new</span>}
          </div>
          {(data ?? []).length === 0 && (
            <div className="notif-empty">
              <span className="notif-ic" aria-hidden="true"><BellIcon size={18} /></span>
              <p className="strong small">Nothing yet</p>
              <p className="muted small">Updates about your trips show up here: seat requests, answers from drivers and prices.</p>
            </div>
          )}
          <div className="list">
            {(data ?? []).map((n) => <NotificationRow key={n.id} n={n} onClick={() => pick(n)} />)}
          </div>
        </div>
      )}
    </div>
  );
}

// One notification in the panel. Also shown on the /brand component sheet.
export function NotificationRow({ n, onClick }: { n: Notification; onClick?: () => void }) {
  const k = KIND[n.kind];
  return (
    <button type="button" onClick={onClick} className="notif-item" data-unread={n.read ? undefined : ""}>
      <span className="notif-ic" data-tone={k?.tone} aria-hidden="true">{k?.icon ?? <BellIcon size={18} />}</span>
      <span className="stack g4 grow">
        <span className="row between g8">
          <span className="strong small">
            {!n.read && <span className="sr-only">New: </span>}
            {n.title}
          </span>
          <span className="muted tiny num nowrap">{when(n.created_at)}</span>
        </span>
        <span className="small ink-2">{n.body}</span>
      </span>
      {!n.read && <span className="notif-dot" aria-hidden="true" />}
    </button>
  );
}
