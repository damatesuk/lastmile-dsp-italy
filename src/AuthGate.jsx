// Puerta de acceso con Supabase Auth (enlace mágico / código por correo). Sustituye a la contraseña compartida
// cuando el build lleva VITE_SUPABASE_URL + VITE_SUPABASE_ANON_KEY. El rol viene de dsp.profiles (RLS: fila propia).
import React, { createContext, useContext, useState } from "react";
import { useAuth } from "./supabase";

export const AuthContext = createContext({ session: null, profile: null, profileState: "idle", signOut: () => {}, signInWithEmail: async () => "", verifyCode: async () => "" });
export const useAuthCtx = () => useContext(AuthContext);
// Modo de acceso del build: "all" (por defecto) = todo el dashboard tras Supabase Auth; "console" = híbrido: contraseña compartida fuera,
// Supabase Auth sólo dentro del programa DSP Console (DIT8). Se fija con VITE_AUTH_MODE en .env.local.
export const AUTH_MODE = (import.meta.env.VITE_AUTH_MODE || "all") === "console" ? "console" : "all";

// Proveedor del contexto de sesión (una sola instancia de useAuth por página; lo consumen el gate y el dashboard)
export function AuthProvider({ children }) {
  const auth = useAuth();
  return <AuthContext.Provider value={auth}>{children}</AuthContext.Provider>;
}

const GT = {
  en: { sub: "Restricted access", email: "Work e-mail", send: "Send sign-in link", sent: "Check your inbox: open the link, or enter the 6-digit code below.", code: "Code", verify: "Sign in", wrong: "Could not sign in", loading: "Checking session…", noProfile: "This account has no access profile yet — ask the administrator to add it.", signOut: "Sign out", back: "Use another e-mail" },
  it: { sub: "Accesso riservato", email: "E-mail di lavoro", send: "Invia link di accesso", sent: "Controlla la posta: apri il link oppure inserisci qui sotto il codice a 6 cifre.", code: "Codice", verify: "Entra", wrong: "Accesso non riuscito", loading: "Verifica sessione…", noProfile: "Questo account non ha ancora un profilo di accesso — chiedi all'amministratore di aggiungerlo.", signOut: "Esci", back: "Usa un'altra e-mail" },
  es: { sub: "Acceso restringido", email: "Correo de trabajo", send: "Enviar enlace de acceso", sent: "Revisa tu correo: abre el enlace o introduce abajo el código de 6 dígitos.", code: "Código", verify: "Entrar", wrong: "No se pudo iniciar sesión", loading: "Comprobando sesión…", noProfile: "Esta cuenta aún no tiene perfil de acceso — pide al administrador que lo añada.", signOut: "Salir", back: "Usar otro correo" },
};
const F = "Arial, Helvetica, sans-serif";
const input = err => ({ width: "100%", boxSizing: "border-box", background: "#ffffff", color: "#111827", border: `1px solid ${err ? "#dc2626" : "#e5e7eb"}`, borderRadius: 6, padding: "10px 12px", fontSize: 14, fontFamily: F, outline: "none" });
const btn = dis => ({ width: "100%", marginTop: 6, background: dis ? "#e5e7eb" : "#d97706", color: dis ? "#9ca3af" : "#f3f4f6", border: "none", borderRadius: 6, padding: "10px 0", fontSize: 12, fontWeight: 800, fontFamily: F, letterSpacing: 1, textTransform: "uppercase", cursor: dis ? "not-allowed" : "pointer" });

function Frame({ g, children, inline }) {
  return (
    <div data-kpi={inline ? "console-gate" : "auth-gate"} style={{ background: inline ? "transparent" : "#f3f4f6", color: "#111827", minHeight: inline ? undefined : "100vh", display: "flex", alignItems: "center", justifyContent: "center", fontFamily: F, padding: inline ? "24px 16px" : 16 }}>
      <div style={{ width: "100%", maxWidth: 360, background: "linear-gradient(135deg,#ffffff 0%,#f3f4f6 100%)", border: "1px solid #e5e7eb", borderRadius: 12, padding: "28px 28px 24px", boxShadow: "0 20px 60px rgba(0,0,0,0.25)" }}>
        <div style={{ fontSize: 10, fontWeight: 600, color: "#d97706", letterSpacing: 2, textTransform: "uppercase", marginBottom: 6 }}>Last Mile DSP — Italy</div>
        <h1 style={{ fontSize: 22, fontWeight: 800, margin: 0, letterSpacing: "-0.03em", lineHeight: 1.1 }}>Delivery Performance</h1>
        <div style={{ fontSize: 11, color: "#6b7280", marginTop: 6, marginBottom: 22 }}>{g.sub}</div>
        {children}
      </div>
    </div>
  );
}

export default function AuthGate({ children, inline = false }) {
  const auth = useAuthCtx();
  const lang = (typeof navigator !== "undefined" ? navigator.language : "en").slice(0, 2);
  const g = GT[lang] || GT.en;
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  if (auth.session === undefined) return <Frame g={g} inline={inline}><div style={{ fontSize: 11, color: "#6b7280" }}>{g.loading}</div></Frame>;
  if (!auth.session) {
    const send = async e => { e.preventDefault(); if (!email || busy) return; setBusy(true); setErr(""); const m = await auth.signInWithEmail(email.trim()); setBusy(false); if (m) setErr(`${g.wrong}: ${m}`); else setSent(true); };
    const verify = async e => { e.preventDefault(); if (!code || busy) return; setBusy(true); setErr(""); const m = await auth.verifyCode(email.trim(), code.trim()); setBusy(false); if (m) setErr(`${g.wrong}: ${m}`); };
    return (
      <Frame g={g} inline={inline}>
        {!sent ? (
          <form onSubmit={send}>
            <label style={{ display: "block", fontSize: 9, color: "#6b7280", letterSpacing: 1.5, textTransform: "uppercase", marginBottom: 6 }}>{g.email}</label>
            <input type="email" value={email} onChange={e => { setEmail(e.target.value); setErr(""); }} autoFocus autoComplete="email" style={input(err)} />
            <div style={{ minHeight: 18, fontSize: 10, color: "#b91c1c", marginTop: 10 }}>{err}</div>
            <button type="submit" disabled={!email || busy} style={btn(!email || busy)}>{g.send}</button>
          </form>
        ) : (
          <form onSubmit={verify}>
            <div style={{ fontSize: 11, color: "#374151", lineHeight: 1.5, marginBottom: 12 }}>{g.sent}</div>
            <label style={{ display: "block", fontSize: 9, color: "#6b7280", letterSpacing: 1.5, textTransform: "uppercase", marginBottom: 6 }}>{g.code}</label>
            <input inputMode="numeric" value={code} onChange={e => { setCode(e.target.value); setErr(""); }} autoFocus autoComplete="one-time-code" style={input(err)} />
            <div style={{ minHeight: 18, fontSize: 10, color: "#b91c1c", marginTop: 10 }}>{err}</div>
            <button type="submit" disabled={!code || busy} style={btn(!code || busy)}>{g.verify}</button>
            <button type="button" onClick={() => { setSent(false); setCode(""); }} style={{ ...btn(false), background: "transparent", color: "#6b7280", fontWeight: 600, textTransform: "none", letterSpacing: 0 }}>{g.back}</button>
          </form>
        )}
      </Frame>
    );
  }
  if (auth.profileState === "loading" || auth.profileState === "idle") return <Frame g={g} inline={inline}><div style={{ fontSize: 11, color: "#6b7280" }}>{g.loading}</div></Frame>;
  if (auth.profileState !== "ready") {
    return <Frame g={g} inline={inline}><div style={{ fontSize: 11, color: "#374151", lineHeight: 1.5 }}>{g.noProfile}<br /><span style={{ color: "#6b7280" }}>{auth.session.user.email}</span></div><button onClick={auth.signOut} style={{ ...btn(false), marginTop: 16 }}>{g.signOut}</button></Frame>;
  }
  return <>{children}</>;
}
