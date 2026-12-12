"use client";

import { CarIcon, ChartBarIcon, CheckIcon, GasPumpIcon, ListChecksIcon, PencilSimpleIcon, RoadHorizonIcon, RobotIcon, SignOutIcon, XIcon, IconContext } from "@phosphor-icons/react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, signOut, useApi, useSession, type CarModel, type FuelType } from "@/lib/api";
import { mad, when } from "@/lib/format";
import { AuthScreen } from "../AuthScreen";
import { Logo } from "../brand/Logo";
import { ErrorNote, Field, SkeletonCards } from "../student/ui";

type FuelRow = {
  id: number; fuel: FuelType; price_per_l: string; effective_from: string; source: string; status: string;
  proposed_by: string; sources: { url: string; quote: string }[] | null; check_id: number | null; created_at: string;
};
type FuelNow = Record<FuelType, FuelRow | null>;
type FuelCheck = {
  id: number; created_at: string; result: string; reason: string; agent_status: string;
  agent_attempts: number; agent_latency_ms: number | null;
};
type CarLookup = {
  id: number; created_at: string; make: string; model: string; fuel_type: FuelType | null; l_per_100km: string | null;
  sources: { url: string; quote: string }[]; status: "pending" | "approved" | "rejected"; reason: string;
  agent_status: string; agent_latency_ms: number | null;
};
type TollProposal = {
  id: number; created_at: string; from_place: string; to_place: string; toll_mad: string | null;
  sources: { url: string; quote: string }[]; status: "pending" | "approved" | "rejected"; reason: string; agent_status: string;
};
type Toll = { id: number; from_place: string; to_place: string; highway: boolean; toll_mad: string | null; source: string };
type Criteria = {
  runs: number;
  criteria: Record<string, { pass_rate: number; checked: number }>;
  agent_status: Record<string, number>;
  agent_latency_ms_p50: number | null;
  agent_latency_ms_p95: number | null;
};
type LogEntry = {
  id: number; trip_id: number; kind: "price" | "verdict"; created_at: string; inputs: Record<string, unknown>;
  price: string | null; no_price_field: string | null; explanation: string[] | null; verdict_label: string | null;
  agent_status: string; agent_latency_ms: number | null; criteria: Record<string, boolean>;
};

const CRITERIA_LABELS: Record<string, string> = {
  C1_price_correct: "C1 Price matches the formula",
  C3_refuses_bad_input: "C3 Bad input gets no price",
  C4_driver_price_kept: "C4 Saved prices never change",
  C5_output_filter: "C5 Agent text passes the filter",
  schema_valid: "Agent reply matches the schema",
  verdict_label_consistent: "Verdict label matches the numbers",
};

const AGENT_LABELS: Record<string, string> = {
  ok: "Explained", disabled: "AI off", timeout: "Timed out", error: "Error", schema_fail: "Bad format",
  c5_fail: "Blocked by C5", refused: "Declined", cannot_know: "Said it can't know", skipped: "No price",
  label_fail: "Wrong label (hidden)",
};

const CHECK_LABELS: Record<string, string> = {
  proposed: "Proposed", partial: "Partly proposed", unchanged: "No change", rejected: "Kept old price",
  cannot_know: "Not found", timeout: "Timed out", schema_fail: "Bad format", refused: "Declined", error: "Error",
  disabled: "AI off",
};

export function AdminConsole() {
  return (
    <IconContext.Provider value={{ weight: "bold" }}>
      <AdminGate />
    </IconContext.Provider>
  );
}

function AdminGate() {
  const session = useSession();
  const isStudent = !!session && session.user.role !== "admin";
  // A student account (signed in here by mistake, or opening /admin) belongs in the student app.
  // To make an account an admin: .venv\Scripts\python -m app.cli make-admin EMAIL (in backend/).
  useEffect(() => {
    if (isStudent) window.location.replace("/");
  }, [isStudent]);
  if (session === undefined || isStudent) return null;
  if (session === null) return <AuthScreen mode="admin" />;
  return <Console name={session.user.name} />;
}

function Console({ name }: { name: string }) {
  const fuel = useApi<FuelNow>("/admin/fuel-price");
  const pending = useApi<FuelRow[]>("/admin/fuel-prices/pending", 15000);
  const checks = useApi<FuelCheck[]>("/admin/fuel-checks?limit=8", 15000);
  const cars = useApi<CarModel[]>("/admin/car-models");
  const lookups = useApi<CarLookup[]>("/admin/car-lookups?limit=8", 15000);
  const tolls = useApi<Toll[]>("/admin/tolls");
  const tollProps = useApi<TollProposal[]>("/admin/toll-proposals?limit=30", 15000);
  const criteria = useApi<Criteria>("/admin/criteria", 10000);
  const log = useApi<LogEntry[]>("/admin/price-log?limit=30", 10000);
  const placeholders = (tolls.data ?? []).filter((t) => t.source.startsWith("placeholder")).length;
  const reloadFuel = () => { fuel.reload(); pending.reload(); checks.reload(); };

  return (
    <div style={{ minHeight: "100dvh" }}>
      <header className="topbar">
        <div className="container topbar-inner">
          <span className="brand row g8">
            <Logo size={30} />
            <span className="badge badge-gold">Operations</span>
          </span>
          <nav className="nav" aria-label="Sections">
            <a className="btn btn-ghost btn-sm" href="#checks">Checks</a>
            <a className="btn btn-ghost btn-sm" href="#fuel">Fuel</a>
            <a className="btn btn-ghost btn-sm" href="#cars">Cars</a>
            <a className="btn btn-ghost btn-sm" href="#tolls">Tolls</a>
            <a className="btn btn-ghost btn-sm" href="#log">Price log</a>
          </nav>
          <div className="row g8" style={{ marginLeft: "auto" }}>
            <span className="small muted desktop-only">{name}</span>
            <button type="button" className="btn btn-ghost btn-icon" aria-label="Sign out" onClick={signOut}><SignOutIcon size={20} aria-hidden="true" /></button>
          </div>
        </div>
      </header>

      <main className="container page stack g32">
        <div className="stack g8">
          <h1>Operations</h1>
          <p className="muted" style={{ maxWidth: "70ch" }}>
            Fair prices come from the formula; each driver saves the fair price or their own. Keep cars, fuel prices and tolls current, because a missing value means no price, never a guess. The fuel agent only proposes prices: you approve them.
          </p>
        </div>

        {placeholders > 0 && (
          <div className="alert" style={{ background: "var(--warn-soft)", color: "var(--warn-ink)" }}>
            {placeholders} tolls are still placeholders. Replace them with the ADM toll table before trusting prices on those roads.
          </div>
        )}

        <section id="checks" className="stack g16">
          <h2 className="section-h"><span className="section-ic"><ListChecksIcon size={18} aria-hidden="true" /></span> Price checks</h2>
          <ErrorNote>{criteria.error}</ErrorNote>
          {!criteria.data ? <SkeletonCards count={1} height={160} /> : criteria.data.runs === 0 ? (
            <p className="muted">No trips priced yet.</p>
          ) : (
            <div className="split" style={{ gridTemplateColumns: "minmax(0, 1.4fr) minmax(0, 1fr)" }}>
              <div className="stat-grid">
                {Object.entries(criteria.data.criteria).map(([k, v]) => {
                  const pct = Math.round(v.pass_rate * 1000) / 10;
                  const bad = v.pass_rate < 1;
                  return (
                    <div key={k} className={"card stat" + (bad ? " stat-bad" : "")}>
                      <span><span className="price price-lg">{pct}</span><span className="unit">%</span></span>
                      <span className="stat-bar" aria-hidden="true"><span style={{ width: pct + "%" }} /></span>
                      <span className="small strong ink-2">{CRITERIA_LABELS[k] ?? k}</span>
                      <span className="muted tiny">{v.checked} checked</span>
                    </div>
                  );
                })}
              </div>
              <div className="card stack g12">
                <h3 className="row g8"><ChartBarIcon size={18} aria-hidden="true" /> Pricing agent, last {criteria.data.runs} runs</h3>
                {Object.entries(criteria.data.agent_status).map(([k, n]) => (
                  <div key={k} className="row between small"><span className="muted">{AGENT_LABELS[k] ?? k}</span><span className="mono strong">{n}</span></div>
                ))}
                <hr className="divider" />
                <div className="row between small">
                  <span className="muted">Latency, median and p95</span>
                  <span className="mono strong">{criteria.data.agent_latency_ms_p50 ?? "-"} / {criteria.data.agent_latency_ms_p95 ?? "-"} ms</span>
                </div>
              </div>
            </div>
          )}
        </section>

        <section id="fuel" className="stack g16">
          <h2 className="section-h"><span className="section-ic"><GasPumpIcon size={18} aria-hidden="true" /></span> Fuel prices</h2>
          <FuelForm current={fuel.data} error={fuel.error} onSaved={reloadFuel} />
          <PendingFuel rows={pending.data} error={pending.error} onDone={reloadFuel} />
          <FuelChecks rows={checks.data} onRun={reloadFuel} />
        </section>

        <section id="cars" className="stack g16">
          <div className="stack g4">
            <h2 className="section-h"><span className="section-ic"><CarIcon size={18} aria-hidden="true" /></span> Car models</h2>
            <p className="muted small">Drivers pick one when posting. Trips already posted keep the figures they were priced with.</p>
          </div>
          <CarLookups rows={lookups.data} error={lookups.error} onDone={() => { lookups.reload(); cars.reload(); }} />
          <ErrorNote>{cars.error}</ErrorNote>
          {!cars.data ? <SkeletonCards count={1} height={160} /> : (
            <div className="card table-wrap" style={{ padding: 8 }}>
              <table className="table">
                <thead>
                  <tr><th>Make</th><th>Model</th><th>Fuel</th><th style={{ textAlign: "right" }}>L/100 km</th><th>Shown</th><th /></tr>
                </thead>
                <tbody>
                  {cars.data.map((c) => <CarRow key={c.id} car={c} onSaved={cars.reload} />)}
                  <CarRow onSaved={cars.reload} />
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section id="tolls" className="stack g16">
          <div className="stack g4">
            <h2 className="section-h"><span className="section-ic"><RoadHorizonIcon size={18} aria-hidden="true" /></span> Highway tolls</h2>
            <p className="muted small">One row per leg between two stops. A highway leg without a toll stops every trip on it from being priced.</p>
          </div>
          <TollAgent rows={tollProps.data} error={tollProps.error} onDone={() => { tollProps.reload(); tolls.reload(); }} />
          <ErrorNote>{tolls.error}</ErrorNote>
          {!tolls.data ? <SkeletonCards count={1} height={300} /> : (
            <div className="card table-wrap" style={{ padding: 8 }}>
              <table className="table">
                <thead>
                  <tr><th>Leg</th><th>Road</th><th style={{ textAlign: "right" }}>Toll</th><th>Source</th><th /></tr>
                </thead>
                <tbody>
                  {tolls.data.map((t) => <TollRow key={t.id} toll={t} onSaved={tolls.reload} />)}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <section id="log" className="stack g16">
          <h2 className="section-h"><span className="section-ic"><ChartBarIcon size={18} aria-hidden="true" /></span>Recent price runs</h2>
          <ErrorNote>{log.error}</ErrorNote>
          {!log.data ? <SkeletonCards count={1} height={200} /> : log.data.length === 0 ? <p className="muted">Nothing yet.</p> : (
            <div className="card table-wrap" style={{ padding: 8 }}>
              <table className="table">
                <thead>
                  <tr><th>When</th><th>Trip</th><th>Task</th><th style={{ textAlign: "right" }}>Price</th><th>Agent</th><th>Checks</th></tr>
                </thead>
                <tbody>
                  {log.data.map((e) => (
                    <tr key={e.id}>
                      <td className="num" style={{ whiteSpace: "nowrap" }}>{when(e.created_at)}</td>
                      <td>#{e.trip_id}{e.kind === "price" ? ` ${String(e.inputs.origin)} to ${String(e.inputs.destination)}` : ""}</td>
                      <td className="small">{e.kind === "verdict"
                        ? <>Verdict{e.verdict_label ? <> <span className="badge badge-neutral">{e.verdict_label}</span></> : null}
                            <div className="muted tiny num">fair {String(e.inputs.fair_price_mad)}, {String(e.inputs.diff_pct)}%</div></>
                        : "Fair price"}</td>
                      <td className="num" style={{ textAlign: "right", whiteSpace: "nowrap" }}>{e.price ? mad(e.price) : <span className="badge badge-danger">No price: {e.no_price_field}</span>}</td>
                      <td className="small">{AGENT_LABELS[e.agent_status] ?? e.agent_status}{e.agent_latency_ms != null ? `, ${e.agent_latency_ms} ms` : ""}</td>
                      <td>
                        <div className="row g4 wrap">
                          {Object.entries(e.criteria).map(([k, ok]) => (
                            <span key={k} className={"badge " + (ok ? "badge-accent" : "badge-danger")}>{k.split("_")[0]}</span>
                          ))}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <p className="muted small"><Link href="/">Student app</Link> · <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer">API docs</a></p>
      </main>
    </div>
  );
}

function FuelForm({ current, error, onSaved }: { current: FuelNow | undefined; error?: string; onSaved: () => void }) {
  const [fuel, setFuel] = useState<FuelType>("diesel");
  const [price, setPrice] = useState("");
  const [source, setSource] = useState("");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setMsg("");
    try {
      await api("/admin/fuel-price", { body: { fuel, price_per_l: price, source } });
      setPrice("");
      setSource("");
      onSaved();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="split" style={{ gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.3fr)" }}>
      <div className="card stack g12">
        <ErrorNote>{error}</ErrorNote>
        {current === undefined ? <div className="skel" style={{ height: 60 }} /> : (["diesel", "petrol"] as FuelType[]).map((f) => {
          const c = current[f];
          return (
            <div key={f} className="stack g4">
              <span className="muted small">Approved {f} price</span>
              {c ? (
                <>
                  <span><span className="price price-lg">{c.price_per_l}</span><span className="unit">MAD/L</span></span>
                  <span className="muted tiny">Since {c.effective_from}. {c.source}</span>
                </>
              ) : <span className="danger-text small">Not set: {f} cars get no price.</span>}
            </div>
          );
        })}
      </div>
      <form className="card stack g16" onSubmit={save}>
        <div className="row g12 wrap">
          <div style={{ width: 130 }}>
            <Field label="Fuel" htmlFor="fuel-type">
              <select id="fuel-type" className="select" value={fuel} onChange={(e) => setFuel(e.target.value as FuelType)}>
                <option value="diesel">Diesel</option>
                <option value="petrol">Petrol</option>
              </select>
            </Field>
          </div>
          <div style={{ width: 140 }}>
            <Field label="MAD per litre" htmlFor="fuel-price">
              <input id="fuel-price" className="input num" type="number" step="0.01" min="0.01" max="50" required value={price} onChange={(e) => setPrice(e.target.value)} />
            </Field>
          </div>
          <div className="grow" style={{ minWidth: 200 }}>
            <Field label="Source" htmlFor="fuel-source">
              <input id="fuel-source" className="input" required minLength={3} placeholder="Afriquia pump price, 1 Dec" value={source} onChange={(e) => setSource(e.target.value)} />
            </Field>
          </div>
        </div>
        <ErrorNote>{msg}</ErrorNote>
        <div className="row between g12 wrap">
          <span className="muted tiny">A price you type is approved at once. It applies to trips priced from now on; saved prices never change.</span>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? "Saving…" : "Set fuel price"}</button>
        </div>
      </form>
    </div>
  );
}

function PendingFuel({ rows, error, onDone }: { rows: FuelRow[] | undefined; error?: string; onDone: () => void }) {
  const [busy, setBusy] = useState(0);
  const [msg, setMsg] = useState("");
  const decide = async (id: number, action: "approve" | "reject") => {
    setBusy(id);
    setMsg("");
    try {
      await api(`/admin/fuel-prices/${id}/${action}`, { method: "POST" });
      onDone();
    } catch (e) {
      setMsg((e as Error).message);
    } finally {
      setBusy(0);
    }
  };
  if (!rows?.length && !error) return null;
  return (
    <div className="stack g12">
      <h3 className="row g8">Proposed by the fuel agent <span className="badge badge-warn">{rows?.length ?? 0} waiting</span></h3>
      <ErrorNote>{error || msg}</ErrorNote>
      {rows?.map((r) => (
        <div key={r.id} className="card stack g12 pending">
          <div className="row between g12 wrap">
            <span className="row g12 wrap">
              <span className="strong" style={{ textTransform: "capitalize" }}>{r.fuel}</span>
              <span><span className="price price-md">{r.price_per_l}</span><span className="unit">MAD/L</span></span>
              <span className="muted small">from {r.effective_from}</span>
            </span>
            <span className="row g8">
              <button type="button" className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "reject")}>
                <XIcon size={16} aria-hidden="true" /> Reject
              </button>
              <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "approve")}>
                <CheckIcon size={16} aria-hidden="true" /> {busy === r.id ? "Saving…" : "Approve"}
              </button>
            </span>
          </div>
          <ul className="stack g8 small" style={{ margin: 0, paddingLeft: 18 }}>
            {(r.sources ?? []).map((src) => (
              <li key={src.url}>
                <a href={src.url} target="_blank" rel="noreferrer noopener" style={{ wordBreak: "break-all" }}>{src.url}</a>
                <div className="muted">&ldquo;{src.quote}&rdquo;</div>
              </li>
            ))}
          </ul>
          <span className="muted tiny">Open the sources before approving. Code already checked the range, the change, the date and that two websites agree.</span>
        </div>
      ))}
    </div>
  );
}

function FuelChecks({ rows, onRun }: { rows: FuelCheck[] | undefined; onRun: () => void }) {
  const [msg, setMsg] = useState("");
  const run = async () => {
    setMsg("");
    try {
      await api("/admin/fuel-checks", { method: "POST" });
      setMsg("Started. The agent searches the web; results appear here within a minute or two.");
      setTimeout(onRun, 3000);
    } catch (e) {
      setMsg((e as Error).message);
    }
  };
  return (
    <div className="card stack g12">
      <div className="row between g12 wrap">
        <h3 className="row g8"><RobotIcon size={18} aria-hidden="true" /> Fuel agent runs</h3>
        <button type="button" className="btn btn-secondary btn-sm" onClick={run}>Run a check now</button>
      </div>
      {msg && <p className="muted small">{msg}</p>}
      {!rows ? <div className="skel" style={{ height: 40 }} /> : rows.length === 0 ? (
        <p className="muted small">No runs yet. It runs daily at 06:00 when CARPULA_FUEL_WATCH_ENABLED is on.</p>
      ) : (
        <div className="stack g8">
          {rows.map((c) => (
            <div key={c.id} className="row between g12 small" style={{ alignItems: "flex-start" }}>
              <span className="num muted" style={{ whiteSpace: "nowrap" }}>{when(c.created_at)}</span>
              <span className="grow ink-2">{c.reason || (c.result === "proposed" ? "Prices proposed, see above." : "")}</span>
              <span className={"badge " + (["proposed", "partial", "unchanged"].includes(c.result) ? "badge-accent" : "badge-warn")}>
                {CHECK_LABELS[c.result] ?? c.result}{c.agent_latency_ms != null ? `, ${Math.round(c.agent_latency_ms / 1000)} s` : ""}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function CarLookups({ rows, error, onDone }: { rows: CarLookup[] | undefined; error?: string; onDone: () => void }) {
  const [make, setMake] = useState("");
  const [model, setModel] = useState("");
  const [running, setRunning] = useState(false);
  const [busy, setBusy] = useState(0);
  const [msg, setMsg] = useState("");
  const lookUp = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setMsg("");
    try {
      const r = await api<CarLookup>("/admin/car-lookups", { method: "POST", body: { make: make.trim(), model: model.trim() } });
      setMsg(r.status === "pending" ? "Found. Check the sources below, then approve or reject." : `Not proposed: ${r.reason}`);
      setMake("");
      setModel("");
      onDone();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setRunning(false);
    }
  };
  const decide = async (id: number, action: "approve" | "reject") => {
    setBusy(id);
    setMsg("");
    try {
      await api(`/admin/car-lookups/${id}/${action}`, { method: "POST" });
      onDone();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setBusy(0);
    }
  };
  const waiting = (rows ?? []).filter((r) => r.status === "pending");
  const recent = (rows ?? []).filter((r) => r.status !== "pending").slice(0, 4);
  return (
    <div className="card stack g12">
      <h3 className="row g8"><RobotIcon size={18} aria-hidden="true" /> Look up a car with the AI</h3>
      <p className="muted small">The car agent searches the web for the maker&apos;s fuel consumption. Code checks the figure and its sources; it only joins the list once you approve it.</p>
      <form className="row g8 wrap" onSubmit={lookUp} style={{ alignItems: "flex-end" }}>
        <Field label="Make" htmlFor="lookup-make"><input id="lookup-make" className="input" value={make} onChange={(e) => setMake(e.target.value)} placeholder="Dacia" required minLength={2} /></Field>
        <Field label="Model" htmlFor="lookup-model"><input id="lookup-model" className="input" value={model} onChange={(e) => setModel(e.target.value)} placeholder="Sandero 1.0 TCe 90" required /></Field>
        <button type="submit" className="btn btn-primary btn-sm" disabled={running}>{running ? "Searching… (up to a minute)" : "Look up"}</button>
      </form>
      <ErrorNote>{error}</ErrorNote>
      {msg && <p className="muted small" role="status">{msg}</p>}
      {waiting.map((r) => (
        <div key={r.id} className="card stack g12 pending">
          <div className="row between g12 wrap">
            <span className="row g12 wrap">
              <span className="strong">{r.make} {r.model}</span>
              <span><span className="price price-md">{r.l_per_100km}</span><span className="unit">L/100 km</span></span>
              <span className="badge" style={{ textTransform: "capitalize" }}>{r.fuel_type}</span>
              {r.reason && <span className="muted small">{r.reason}</span>}
            </span>
            <span className="row g8">
              <button type="button" className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "reject")}>
                <XIcon size={16} aria-hidden="true" /> Reject
              </button>
              <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "approve")}>
                <CheckIcon size={16} aria-hidden="true" /> {busy === r.id ? "Saving…" : "Approve"}
              </button>
            </span>
          </div>
          <ul className="stack g8 small" style={{ margin: 0, paddingLeft: 18 }}>
            {r.sources.map((src) => (
              <li key={src.url}>
                <a href={src.url} target="_blank" rel="noreferrer noopener" style={{ wordBreak: "break-all" }}>{src.url}</a>
                <div className="muted">&ldquo;{src.quote}&rdquo;</div>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {recent.length > 0 && (
        <div className="stack g8">
          {recent.map((r) => (
            <div key={r.id} className="row between g12 small" style={{ alignItems: "flex-start" }}>
              <span className="num muted" style={{ whiteSpace: "nowrap" }}>{when(r.created_at)}</span>
              <span className="grow ink-2">{r.make} {r.model}{r.l_per_100km ? `, ${r.l_per_100km} L/100 km` : ""}{r.status === "rejected" && r.reason ? `: ${r.reason}` : ""}</span>
              <span className={"badge " + (r.status === "approved" ? "badge-accent" : "badge-warn")}>{r.status === "approved" ? "Approved" : "Not added"}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function TollAgent({ rows, error, onDone }: { rows: TollProposal[] | undefined; error?: string; onDone: () => void }) {
  const [running, setRunning] = useState(false);
  const [busy, setBusy] = useState(0);
  const [msg, setMsg] = useState("");
  const run = async () => {
    setRunning(true);
    setMsg("");
    try {
      const out = await api<TollProposal[]>("/admin/toll-checks", { method: "POST" });
      const n = out.filter((p) => p.status === "pending").length;
      const failed = out.find((p) => p.from_place === "-");
      setMsg(failed ? `Not proposed: ${failed.reason}` : n ? `${n} toll${n > 1 ? "s" : ""} to check below.` : "No changes found: the tolls match the ADM tariff the agent read.");
      onDone();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setRunning(false);
    }
  };
  const decide = async (id: number, action: "approve" | "reject") => {
    setBusy(id);
    setMsg("");
    try {
      await api(`/admin/toll-proposals/${id}/${action}`, { method: "POST" });
      onDone();
    } catch (err) {
      setMsg((err as Error).message);
    } finally {
      setBusy(0);
    }
  };
  const waiting = (rows ?? []).filter((r) => r.status === "pending");
  const recent = (rows ?? []).filter((r) => r.status === "rejected").slice(0, 4);
  return (
    <div className="card stack g12">
      <div className="row between g12 wrap">
        <h3 className="row g8"><RobotIcon size={18} aria-hidden="true" /> Toll agent</h3>
        <button type="button" className="btn btn-secondary btn-sm" onClick={run} disabled={running}>{running ? "Checking… (up to a minute)" : "Check tolls with the AI"}</button>
      </div>
      <p className="muted small">Reads the ADM tariff on the web for every highway leg. Code checks each amount against the pages it read; the table only changes when you approve.</p>
      <ErrorNote>{error}</ErrorNote>
      {msg && <p className="muted small" role="status">{msg}</p>}
      {waiting.map((r) => (
        <div key={r.id} className="card stack g12 pending">
          <div className="row between g12 wrap">
            <span className="row g12 wrap">
              <span className="strong">{r.from_place} → {r.to_place}</span>
              <span><span className="price price-md">{r.toll_mad}</span><span className="unit">MAD</span></span>
            </span>
            <span className="row g8">
              <button type="button" className="btn btn-secondary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "reject")}>
                <XIcon size={16} aria-hidden="true" /> Reject
              </button>
              <button type="button" className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => decide(r.id, "approve")}>
                <CheckIcon size={16} aria-hidden="true" /> {busy === r.id ? "Saving…" : "Approve"}
              </button>
            </span>
          </div>
          <ul className="stack g8 small" style={{ margin: 0, paddingLeft: 18 }}>
            {r.sources.map((src) => (
              <li key={src.url}>
                <a href={src.url} target="_blank" rel="noreferrer noopener" style={{ wordBreak: "break-all" }}>{src.url}</a>
                <div className="muted">&ldquo;{src.quote}&rdquo;</div>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {recent.length > 0 && (
        <div className="stack g8">
          {recent.map((r) => (
            <div key={r.id} className="row between g12 small" style={{ alignItems: "flex-start" }}>
              <span className="num muted" style={{ whiteSpace: "nowrap" }}>{when(r.created_at)}</span>
              <span className="grow ink-2">{r.from_place === "-" ? r.reason : `${r.from_place} → ${r.to_place}${r.toll_mad ? `, ${r.toll_mad} MAD` : ""}: ${r.reason || "rejected"}`}</span>
              <span className="badge badge-warn">Not used</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function CarRow({ car, onSaved }: { car?: CarModel; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [make, setMake] = useState(car?.make ?? "");
  const [model, setModel] = useState(car?.model ?? "");
  const [fuel, setFuel] = useState<FuelType>(car?.fuel_type ?? "diesel");
  const [l100, setL100] = useState(car?.l_per_100km ?? "");
  const [active, setActive] = useState(car?.active ?? true);
  const [msg, setMsg] = useState("");

  const save = async () => {
    setMsg("");
    try {
      const body = { make, model, fuel_type: fuel, l_per_100km: l100, active };
      await api(car ? `/admin/car-models/${car.id}` : "/admin/car-models", { method: car ? "PUT" : "POST", body });
      setEditing(false);
      if (!car) { setMake(""); setModel(""); setL100(""); }
      onSaved();
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  if (!editing) {
    if (!car) {
      return (
        <tr><td colSpan={6}>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)}>+ Add a car model</button>
        </td></tr>
      );
    }
    return (
      <tr>
        <td className="strong">{car.make}</td>
        <td>{car.model}</td>
        <td className="small">{car.fuel_type}</td>
        <td className="num" style={{ textAlign: "right" }}>{car.l_per_100km}</td>
        <td className="small">{car.active ? "Yes" : <span className="muted">Hidden</span>}</td>
        <td style={{ textAlign: "right" }}>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)} aria-label={`Edit ${car.label}`}>
            <PencilSimpleIcon size={16} aria-hidden="true" /> Edit
          </button>
        </td>
      </tr>
    );
  }
  return (
    <tr>
      <td><input className="input" style={{ minHeight: 38 }} value={make} onChange={(e) => setMake(e.target.value)} aria-label="Make" placeholder="Renault" /></td>
      <td>
        <input className="input" style={{ minHeight: 38 }} value={model} onChange={(e) => setModel(e.target.value)} aria-label="Model" placeholder="Clio 1.5 dCi 85" />
        {msg && <div className="tiny danger-text">{msg}</div>}
      </td>
      <td>
        <select className="select" style={{ minHeight: 38 }} value={fuel} onChange={(e) => setFuel(e.target.value as FuelType)} aria-label="Fuel">
          <option value="diesel">diesel</option>
          <option value="petrol">petrol</option>
        </select>
      </td>
      <td style={{ textAlign: "right" }}>
        <input className="input num" style={{ width: 84, minHeight: 38 }} type="number" min="2" max="25" step="0.1" value={l100} onChange={(e) => setL100(e.target.value)} aria-label="L/100 km" />
      </td>
      <td><label className="row g8 small"><input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} style={{ accentColor: "var(--accent)" }} /> Shown</label></td>
      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>Cancel</button>{" "}
        <button type="button" className="btn btn-primary btn-sm" onClick={save}>Save</button>
      </td>
    </tr>
  );
}

function TollRow({ toll, onSaved }: { toll: Toll; onSaved: () => void }) {
  const [editing, setEditing] = useState(false);
  const [highway, setHighway] = useState(toll.highway);
  const [fee, setFee] = useState(toll.toll_mad ?? "");
  const [source, setSource] = useState(toll.source);
  const [msg, setMsg] = useState("");

  const save = async () => {
    setMsg("");
    try {
      await api("/admin/tolls", {
        method: "PUT",
        body: { from_place: toll.from_place, to_place: toll.to_place, highway, toll_mad: highway ? fee || null : null, source },
      });
      setEditing(false);
      onSaved();
    } catch (e) {
      setMsg((e as Error).message);
    }
  };

  const placeholder = toll.source.startsWith("placeholder");
  if (!editing) {
    return (
      <tr>
        <td className="strong">{toll.from_place} to {toll.to_place}</td>
        <td className="small">{toll.highway ? "Highway" : "National road"}</td>
        <td className="num" style={{ textAlign: "right" }}>{toll.highway ? (toll.toll_mad ? mad(toll.toll_mad) : <span className="badge badge-danger">Missing</span>) : "-"}</td>
        <td className="small">{placeholder ? <span className="badge badge-warn">Placeholder</span> : <span className="muted">{toll.source}</span>}</td>
        <td style={{ textAlign: "right" }}>
          <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(true)} aria-label={`Edit ${toll.from_place} to ${toll.to_place}`}>
            <PencilSimpleIcon size={16} aria-hidden="true" /> Edit
          </button>
        </td>
      </tr>
    );
  }
  return (
    <tr>
      <td className="strong">{toll.from_place} to {toll.to_place}</td>
      <td>
        <label className="row g8 small"><input type="checkbox" checked={highway} onChange={(e) => setHighway(e.target.checked)} style={{ accentColor: "var(--accent)" }} /> Highway</label>
      </td>
      <td style={{ textAlign: "right" }}>
        <input className="input num" style={{ width: 96, minHeight: 38 }} type="number" min="0" step="0.5" disabled={!highway} value={fee} onChange={(e) => setFee(e.target.value)} aria-label="Toll in MAD" />
      </td>
      <td>
        <input className="input" style={{ minHeight: 38, fontSize: 13 }} value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source" />
        {msg && <div className="tiny danger-text">{msg}</div>}
      </td>
      <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
        <button type="button" className="btn btn-ghost btn-sm" onClick={() => setEditing(false)}>Cancel</button>{" "}
        <button type="button" className="btn btn-primary btn-sm" onClick={save}>Save</button>
      </td>
    </tr>
  );
}
