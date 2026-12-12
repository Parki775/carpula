"use client";

import { ArrowClockwiseIcon, CheckCircleIcon, IconContext, WarningIcon } from "@phosphor-icons/react";
import { useCallback, useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { Logo } from "./brand/Logo";

// Public status page: the 2 KPIs from GET /kpi, refreshed every 30 s.

type Kpi = {
  key: string;
  kind: "technical" | "agent";
  name: string;
  description: string;
  value: number | null;
  unit: string;
  threshold: number;
  worry_if: "above" | "below";
  status: "ok" | "alert" | "no_data";
  sample: Record<string, number>;
};
type KpiResponse = { window_hours: number; generated_at: string; kpis: Kpi[] };

const REFRESH_MS = 30_000;

function sampleText(k: Kpi): string {
  if (k.key === "api_error_rate") return `${k.sample.errors ?? 0} errors in ${k.sample.requests ?? 0} requests`;
  return `${k.sample.passed ?? 0} of ${k.sample.checked ?? 0} AI texts passed`;
}

function KpiCard({ k }: { k: Kpi }) {
  const alert = k.status === "alert";
  const badge =
    k.status === "alert" ? <span className="badge badge-danger"><WarningIcon size={14} aria-hidden="true" /> Needs attention</span>
    : k.status === "ok" ? <span className="badge badge-accent"><CheckCircleIcon size={14} aria-hidden="true" /> Healthy</span>
    : <span className="badge badge-neutral">No data yet</span>;
  return (
    <section className={`card stack g12 kpi${alert ? " kpi-alert" : k.status === "no_data" ? " kpi-nodata" : ""}`} aria-labelledby={`kpi-${k.key}`}>
      <div className="row g8 wrap" style={{ justifyContent: "space-between" }}>
        <span className="muted small strong">{k.kind === "technical" ? "Technical KPI" : "Agent KPI"}</span>
        {badge}
      </div>
      <h2 id={`kpi-${k.key}`} className="h3">{k.name}</h2>
      <p className="price price-xl kpi-value">{k.value === null ? "—" : `${k.value}${k.unit}`}</p>
      <p className="ink-2">{k.description}</p>
      <p className="small muted">
        Worry if {k.worry_if} <strong className="mono">{k.threshold}{k.unit}</strong> · {sampleText(k)}
      </p>
    </section>
  );
}

export function StatusPage() {
  const [data, setData] = useState<KpiResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(`${API_URL}/kpi`, { cache: "no-store" });
      if (!r.ok) throw new Error(`The API answered ${r.status}.`);
      setData((await r.json()) as KpiResponse);
      setError("");
    } catch (e) {
      setError(e instanceof Error && e.message.startsWith("The API") ? e.message : "Can't reach the Carpula API right now.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  const alerts = data?.kpis.filter((k) => k.status === "alert").length ?? 0;
  const measured = data?.kpis.filter((k) => k.status !== "no_data").length ?? 0;
  const summary = alerts ? `${alerts} KPI${alerts > 1 ? "s" : ""} past threshold`
    : measured === 0 ? "No data yet in this window"
    : measured < (data?.kpis.length ?? 0) ? "Measured KPIs within threshold" : "All KPIs within threshold";

  return (
    <IconContext.Provider value={{ weight: "bold" }}>
      <header className="topbar">
        <div className="container topbar-inner">
          <a href="/" className="brand" aria-label="Carpula, home"><Logo size={30} /></a>
        </div>
      </header>
      <main id="main" className="container page stack g24" style={{ maxWidth: 880 }}>
        <div className="row g12 wrap" style={{ justifyContent: "space-between", alignItems: "flex-end" }}>
          <div className="stack g8">
            <h1>Status</h1>
            <p className="ink-2">
              Two numbers over the last {data?.window_hours ?? 24} hours. A card turns red when it crosses its threshold.
            </p>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => void load()} disabled={loading}>
            <ArrowClockwiseIcon size={16} aria-hidden="true" /> {loading ? "Refreshing…" : "Refresh"}
          </button>
        </div>

        <div aria-live="polite" className="stack g16">
          {error && <div className="alert alert-danger" role="alert">{error} The numbers below may be out of date.</div>}
          {data && (
            <p className="small strong" style={{ color: alerts ? "var(--danger-ink)" : measured ? "var(--good-ink)" : "var(--muted)" }}>
              {summary}
            </p>
          )}
        </div>

        {data ? (
          <div className="kpi-grid">{data.kpis.map((k) => <KpiCard key={k.key} k={k} />)}</div>
        ) : !error ? (
          <div className="kpi-grid" aria-hidden="true">
            <div className="skel" style={{ height: 240, borderRadius: 16 }} />
            <div className="skel" style={{ height: 240, borderRadius: 16 }} />
          </div>
        ) : null}

        {data && (
          <p className="small muted">
            Updated {new Date(data.generated_at).toLocaleTimeString()} · refreshes every 30 s · raw data:{" "}
            <a className="link" href={`${API_URL}/kpi`}>GET /kpi</a>
          </p>
        )}
      </main>
    </IconContext.Provider>
  );
}
