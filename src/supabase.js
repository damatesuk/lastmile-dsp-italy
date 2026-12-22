// Cliente Supabase del dashboard (sólo clave publicable; la de servicio nunca llega al bundle).
// Sin VITE_SUPABASE_URL / VITE_SUPABASE_ANON_KEY en el build → `supabase` es null y el dashboard
// conserva la puerta por contraseña y las pestañas Lighthouse (sin DSP Console).
import { createClient } from "@supabase/supabase-js";
import { useEffect, useState, useCallback } from "react";

const URL = import.meta.env.VITE_SUPABASE_URL || "";
const KEY = import.meta.env.VITE_SUPABASE_ANON_KEY || "";
export const SUPABASE_ENABLED = Boolean(URL && KEY);
export const supabase = SUPABASE_ENABLED
  ? createClient(URL, KEY, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true, flowType: "pkce" } })
  : null;

const dsp = () => supabase.schema("dsp");

// ── sesión + perfil (rol y estaciones permitidas, tabla dsp.profiles, RLS: sólo la fila propia) ──
export function useAuth() {
  const [session, setSession] = useState(undefined);   // undefined = cargando
  const [profile, setProfile] = useState(null);
  const [profileState, setProfileState] = useState("idle"); // idle | loading | ready | missing | error
  useEffect(() => {
    if (!supabase) { setSession(null); return; }
    supabase.auth.getSession().then(({ data }) => setSession(data.session ?? null));
    const { data: sub } = supabase.auth.onAuthStateChange((_e, s) => setSession(s ?? null));
    return () => sub.subscription.unsubscribe();
  }, []);
  useEffect(() => {
    if (!supabase || !session) { setProfile(null); setProfileState("idle"); return; }
    let alive = true;
    setProfileState("loading");
    dsp().from("profiles").select("user_id,email,role,stations").eq("user_id", session.user.id).maybeSingle().then(({ data, error }) => {
      if (!alive) return;
      if (error) { setProfile(null); setProfileState("error"); return; }
      setProfile(data); setProfileState(data ? "ready" : "missing");
    });
    return () => { alive = false; };
  }, [session]);
  const signInWithEmail = useCallback(async email => {
    const { error } = await supabase.auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin + window.location.pathname, shouldCreateUser: false } });
    return error ? error.message : null;
  }, []);
  const verifyCode = useCallback(async (email, token) => {
    const { error } = await supabase.auth.verifyOtp({ email, token, type: "email" });
    return error ? error.message : null;
  }, []);
  const signOut = useCallback(async () => { await supabase.auth.signOut(); }, []);
  return { session, profile, profileState, signInWithEmail, verifyCode, signOut };
}

export const roleAllows = (profile, ...roles) => !!profile && (profile.role === "admin" || roles.includes(profile.role));

// ── datos DSP Console (vistas y tablas con RLS; el usuario sólo ve lo que su rol permite) ──
const take = async q => { const { data, error } = await q; if (error) throw new Error(error.message); return data || []; };

export const fetchStations = () => take(dsp().from("stations").select("code,service_area_name,program,time_zone,first_service_date,active").order("code"));

export const fetchStationWeeks = (station, fromKey, toKey) =>
  take(dsp().from("v_station_week").select("*").eq("station", station).gte("starts_on", weekStartIso(fromKey)).lte("starts_on", weekStartIso(toKey)).order("starts_on"));

export const fetchStationDays = (station, fromIso, toIso) =>
  take(dsp().from("v_station_day").select("*").eq("station", station).gte("service_date", fromIso).lte("service_date", toIso).order("service_date"));

export const fetchScorecardHistory = (station, fromKey, toKey) =>
  take(dsp().from("station_week_scorecard_history").select("year_week,overall_score,overall_tier,dcr,cc,content_hash,superseded_at").eq("station", station).order("superseded_at", { ascending: false }).limit(50));

export const fetchInvoices = station =>
  take(dsp().from("invoices").select("batch_id,draft_invoice_number,invoice_week,invoice_date,service_period_start_v2,service_period_start,service_period_end,amount,currency,workflow_tab,approval_status,status,govt_approval_status,payment_date,expected_payment_date,dispute_due_date,dispute_window_status,retrieved_at").eq("station", station).order("invoice_date", { ascending: false }));

export const fetchInvoiceLines = batchId =>
  take(dsp().from("invoice_lines").select("section,line_no,service_date,description,quantity,unit_price,tax_rate,net_amount,tax_amount,total_amount").eq("batch_id", batchId).order("section").order("line_no"));

export const fetchInvoiceDocument = batchId =>
  take(dsp().from("invoice_documents").select("draft_invoice_number,sha256,byte_size,parsed,parse_note,retrieved_at").eq("batch_id", batchId)).then(r => r[0] || null);

export const fetchHours = (station, fromIso, toIso) =>
  take(dsp().from("v_planned_block_hours_day").select("*").eq("station", station).gte("service_date", fromIso).lte("service_date", toIso).order("service_date"));

export const fetchBillableBlocks = (station, fromIso, toIso) =>
  take(dsp().from("v_billable_blocks_day").select("*").eq("station", station).gte("service_date", fromIso).lte("service_date", toIso).order("service_date").order("service_type_name").order("planned_minutes"));

export const fetchWorksheetStatus = (station, fromIso, toIso) =>
  take(dsp().from("worksheet_status_daily").select("service_date,provider_id,unverified,completed,submitted,disputed,dispute_resolved").eq("station", station).gte("service_date", fromIso).lte("service_date", toIso).order("service_date"));

export const fetchLastRun = () =>
  take(dsp().from("import_runs").select("command,status,started_at,finished_at,summary").order("started_at", { ascending: false }).limit(1)).then(r => r[0] || null);

// ── calendario Amazon (dom–sáb; W1 = semana que contiene el 1 de enero), idéntico a scSunday del dashboard y a dsp.week_of ──
export function weekStart(key) {
  const [y, w] = key.split("-W").map(Number);
  const d = new Date(Date.UTC(y, 0, 1));
  d.setUTCDate(d.getUTCDate() - d.getUTCDay() + (w - 1) * 7);
  return d;
}
export const weekStartIso = key => weekStart(key).toISOString().slice(0, 10);
export const weekEndIso = key => { const d = weekStart(key); d.setUTCDate(d.getUTCDate() + 6); return d.toISOString().slice(0, 10); };
