"use client";

import { ScalesIcon, SealCheckIcon, UsersIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { signIn, signUp } from "@/lib/api";
import { AUTH_ALT, AUTH_IMAGE } from "@/lib/images";
import { Logo } from "./brand/Logo";
import { ErrorNote, Field } from "./student/ui";

// Sign in or create an account. Each browser tab keeps its own sign-in.
export function AuthScreen({ mode: who }: { mode: "student" | "admin" }) {
  const [mode, setMode] = useState<"in" | "up">("in");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "in") await signIn(email.trim(), password);
      else await signUp(name.trim(), email.trim(), password);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const title = who === "admin" ? "Operations sign in" : mode === "in" ? "Welcome back" : "Join Carpula";
  const sub = who === "admin"
    ? "For the Carpula team."
    : mode === "in" ? "Sign in with your AUI account." : "Rides between your city and Ifrane, shared with other AUI students.";

  return (
    <div style={{ minHeight: "100dvh", display: "grid", gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1fr)" }} className="auth-grid">
      <style>{`@media (max-width: 860px) { .auth-grid { grid-template-columns: minmax(0, 1fr) !important; } .auth-photo { display: none !important; } }`}</style>
      <div className="stack" style={{ padding: "32px 24px", justifyContent: "center", alignItems: "center" }}>
        <form className="stack g16" style={{ width: "100%", maxWidth: 380 }} onSubmit={submit}>
          <span style={{ marginBottom: 20 }}><Logo size={36} /></span>
          <div className="stack g8">
            <h1 style={{ fontSize: 34 }}>{title}</h1>
            <p className="muted">{sub}</p>
          </div>
          {mode === "up" && (
            <Field label="Full name" htmlFor="auth-name">
              <input id="auth-name" className="input" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} autoComplete="name" placeholder="Salma Bennani" />
            </Field>
          )}
          <Field label="AUI email" htmlFor="auth-email">
            <input id="auth-email" className="input" type="email" placeholder="s.bennani@aui.ma" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          </Field>
          <Field label="Password" htmlFor="auth-password" help={mode === "up" ? "At least 8 characters." : undefined}>
            <input
              id="auth-password" className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)}
              required minLength={mode === "up" ? 8 : 1} autoComplete={mode === "in" ? "current-password" : "new-password"}
            />
          </Field>
          <ErrorNote>{error}</ErrorNote>
          <button type="submit" className="btn btn-primary btn-lg btn-block" disabled={busy}>
            {busy ? "One moment…" : mode === "in" ? "Sign in" : "Create account"}
          </button>
          {who === "student" && (
            <p className="muted small" style={{ textAlign: "center" }}>
              {mode === "in" ? "New here? " : "Already have an account? "}
              <button type="button" className="link" onClick={() => { setMode(mode === "in" ? "up" : "in"); setError(""); }}>
                {mode === "in" ? "Create an account" : "Sign in"}
              </button>
            </p>
          )}
          {who === "student" && (
            <p className="muted tiny" style={{ textAlign: "center" }}>Each browser tab keeps its own sign-in, so you can try it as a driver and a rider at once.</p>
          )}
        </form>
      </div>
      <div className="auth-photo" style={{ padding: 16 }}>
        <div className="photo" style={{ height: "100%", minHeight: 480 }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={AUTH_IMAGE} alt={AUTH_ALT} />
          <div className="photo-text stack g12" style={{ padding: 36 }}>
            <h2 style={{ fontSize: 32, maxWidth: "16ch" }}>Home for the weekend, without the bus station.</h2>
            <div className="trust" style={{ color: "#fff6ec" }}>
              <span><SealCheckIcon size={16} aria-hidden="true" /> Only @aui.ma accounts</span>
              <span><UsersIcon size={16} aria-hidden="true" /> Seats confirmed by the driver</span>
              <span><ScalesIcon size={16} aria-hidden="true" /> Fair price next to every price</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
