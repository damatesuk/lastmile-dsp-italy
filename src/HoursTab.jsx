import { useMemo, useState } from "react";
import { ResponsiveContainer, ComposedChart, Bar, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend } from "recharts";
import { HOURS } from "./hoursData";

// ─── HORAS — Deputy (horas pagadas) frente a Amazon (horas vendidas) ─────────────────────────────
// Deputy: fichajes, turnos planificados, bajas y ausencias por estación y día (scripts/hours_build.py).
// Amazon: SSD (UIT1, UIT4, UIL7) = rutas del día en Lighthouse × horas de bloque; AMZL (DIT8) = bloques
// facturables de las worksheets de la DSP Console (SUBMITTED y no suprimidos).
export const HOURS_STATIONS = ["UIT1", "UIT4", "UIL7", "DIT8"];
export const HOURS_SERVICE = { UIT1: "ssd", UIT4: "ssd", UIL7: "ssd", DIT8: "amzl" };
export const HOURS_BLOCK_H = { UIT1: 2, UIT4: 2, UIL7: 4 };  // horas por ruta (ventana) en las estaciones SSD
const COLORS = { UIT1: "#059669", UIT4: "#2563eb", UIL7: "#b45309", DIT8: "#0f766e" };
const F = "Arial, Helvetica, sans-serif";
const K = Object.fromEntries(HOURS.keys.map((k, i) => [k, i]));

const L = {
  en: { title: "Hours — Deputy paid hours vs hours sold to Amazon", sub: "Deputy clock-ins, rosters and leave against Amazon routes (SSD · Lighthouse) and billable blocks (AMZL · DSP Console).",
    period: "Period", all: "Whole period", stations: "Stations", paid: "Paid hours", paidSub: "worked + paid leave", worked: "Driver hours worked", sold: "Sold to Amazon", soldPct: "Sold %", unsold: "Unsold hours",
    mgmt: "Management hours", mgmtPct: "Mgmt %", sick: "Sick hours", ofPaid: "of paid hours", noShow: "No-shows", shifts: "shifts", station: "Station", rostered: "Rostered", leavePaid: "Paid leave", injury: "Injury",
    leaveUnpaid: "Unpaid leave", drvShifts: "Driver shifts", total: "Total", ssd: "SSD · Lighthouse", amzl: "AMZL · DSP Console", hq: "HQ & fleet (shared)", hqNote: "rostered, not clocked",
    byStation: "By station", daily: "Daily — driver hours worked vs sold", weekly: "By week (Sunday–Saturday)", week: "Week", pending: "Amazon data pending", days: "days", soldLine: "Sold %", notes: "How to read",
    n1: "Sold % = hours sold ÷ driver hours worked, on days where both sources exist. Unsold = worked − sold; a negative value means Amazon blocks without a matching clock-in.",
    n2: "SSD sold hours = Lighthouse routes × block length (UIT1 and UIT4 2 h, UIL7 4 h). DIT8 sold hours = planned duration of submitted, non-suppressed work orders; DIT8 started on 03/12/2026.",
    n3: "Management = Supervisor, training and DIT8 station staff areas in Deputy. HQ staff are rostered but do not clock, so their line shows rostered hours and is excluded from the station totals.",
    n4: "No-show = published shift with no clock-in and no leave that day. Leave is attributed to the employee's usual area. Deputy holds no pay rates, so everything here is in hours, not euros.",
    sickTitle: "Sick hours paid — hours and % of paid hours", sickSub: "Paid sick leave (Malattia) per station. % = sick hours ÷ paid hours of that station in the period (worked + management + paid leave).", gDay: "Day", gWeek: "Week", gMonth: "Month", periodCol: "Period", hrsCol: "Hours", sickPctLine: "Sick % (selected stations)",
    source: "Deputy data", to: "to", empty: "No stations selected." },
  it: { title: "Ore — ore pagate Deputy vs ore vendute ad Amazon", sub: "Timbrature, turni e assenze di Deputy a confronto con le route Amazon (SSD · Lighthouse) e i blocchi fatturabili (AMZL · DSP Console).",
    period: "Periodo", all: "Tutto il periodo", stations: "Stazioni", paid: "Ore pagate", paidSub: "lavorate + assenze retribuite", worked: "Ore autisti lavorate", sold: "Vendute ad Amazon", soldPct: "% venduto", unsold: "Ore non vendute",
    mgmt: "Ore di gestione", mgmtPct: "% gestione", sick: "Ore di malattia", ofPaid: "delle ore pagate", noShow: "Assenze senza timbratura", shifts: "turni", station: "Stazione", rostered: "Pianificate", leavePaid: "Assenze retribuite", injury: "Infortunio",
    leaveUnpaid: "Assenze non retribuite", drvShifts: "Turni autisti", total: "Totale", ssd: "SSD · Lighthouse", amzl: "AMZL · DSP Console", hq: "Sede e flotta (condivisi)", hqNote: "pianificate, senza timbratura",
    byStation: "Per stazione", daily: "Giornaliero — ore autisti lavorate vs vendute", weekly: "Per settimana (domenica–sabato)", week: "Settimana", pending: "Dati Amazon in attesa", days: "giorni", soldLine: "% venduto", notes: "Come leggere",
    n1: "% venduto = ore vendute ÷ ore autisti lavorate, nei giorni in cui esistono entrambe le fonti. Non vendute = lavorate − vendute; un valore negativo indica blocchi Amazon senza timbratura corrispondente.",
    n2: "Ore vendute SSD = route Lighthouse × durata del blocco (UIT1 e UIT4 2 h, UIL7 4 h). Ore vendute DIT8 = durata pianificata dei work order inviati e non soppressi; DIT8 è partita il 03/12/2026.",
    n3: "Gestione = aree Supervisor, formazione e staff di stazione DIT8 in Deputy. Il personale di sede è pianificato ma non timbra: la riga mostra le ore pianificate ed è esclusa dai totali di stazione.",
    n4: "Assenza senza timbratura = turno pubblicato senza timbratura né assenza quel giorno. Le assenze sono attribuite all'area abituale del dipendente. Deputy non contiene le tariffe: tutto è in ore, non in euro.",
    sickTitle: "Ore di malattia pagate — ore e % delle ore pagate", sickSub: "Malattia retribuita per stazione. % = ore di malattia ÷ ore pagate della stazione nel periodo (lavorate + gestione + assenze retribuite).", gDay: "Giorno", gWeek: "Settimana", gMonth: "Mese", periodCol: "Periodo", hrsCol: "Ore", sickPctLine: "% malattia (stazioni selezionate)",
    source: "Dati Deputy", to: "al", empty: "Nessuna stazione selezionata." },
  es: { title: "Horas — horas pagadas (Deputy) frente a horas vendidas a Amazon", sub: "Fichajes, turnos y ausencias de Deputy frente a las rutas de Amazon (SSD · Lighthouse) y los bloques facturables (AMZL · DSP Console).",
    period: "Periodo", all: "Todo el periodo", stations: "Estaciones", paid: "Horas pagadas", paidSub: "trabajadas + ausencias retribuidas", worked: "Horas de conductor trabajadas", sold: "Vendidas a Amazon", soldPct: "% vendido", unsold: "Horas no vendidas",
    mgmt: "Horas de gestión", mgmtPct: "% gestión", sick: "Horas de baja médica", ofPaid: "de las horas pagadas", noShow: "Ausencias sin fichar", shifts: "turnos", station: "Estación", rostered: "Planificadas", leavePaid: "Ausencias retribuidas", injury: "Accidente",
    leaveUnpaid: "Ausencias no retribuidas", drvShifts: "Turnos de conductor", total: "Total", ssd: "SSD · Lighthouse", amzl: "AMZL · DSP Console", hq: "Sede y flota (compartidos)", hqNote: "planificadas, sin fichaje",
    byStation: "Por estación", daily: "Diario — horas de conductor trabajadas frente a vendidas", weekly: "Por semana (domingo–sábado)", week: "Semana", pending: "Datos de Amazon pendientes", days: "días", soldLine: "% vendido", notes: "Cómo leerlo",
    n1: "% vendido = horas vendidas ÷ horas de conductor trabajadas, en los días con ambas fuentes. No vendidas = trabajadas − vendidas; un valor negativo indica bloques de Amazon sin fichaje.",
    n2: "Horas vendidas SSD = rutas de Lighthouse × duración del bloque (UIT1 y UIT4 2 h, UIL7 4 h). Horas vendidas DIT8 = duración planificada de las órdenes enviadas y no suprimidas; DIT8 empezó el 03/12/2026.",
    n3: "Gestión = áreas Supervisor, formación y personal de estación DIT8 en Deputy. El personal de sede está planificado pero no ficha: su fila muestra horas planificadas y queda fuera de los totales de estación.",
    n4: "Ausencia sin fichar = turno publicado sin fichaje ni ausencia ese día. Las ausencias se asignan al área habitual del empleado. Deputy no tiene tarifas: todo está en horas, no en euros.",
    sickTitle: "Horas de baja médica pagadas — horas y % de las horas pagadas", sickSub: "Baja médica retribuida (Malattia) por estación. % = horas de baja ÷ horas pagadas de la estación en el periodo (trabajadas + gestión + ausencias retribuidas).", gDay: "Día", gWeek: "Semana", gMonth: "Mes", periodCol: "Periodo", hrsCol: "Horas", sickPctLine: "% baja médica (estaciones seleccionadas)",
    source: "Datos de Deputy", to: "a", empty: "Ninguna estación seleccionada." },
};

const ALL_DAYS = Object.keys(HOURS.days).sort();
const isoAdd = (iso, n) => { const d = new Date(iso + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
const sundayOf = iso => isoAdd(iso, -new Date(iso + "T00:00:00Z").getUTCDay());
// Semana de Amazon (domingo–sábado): número ISO del lunes siguiente al domingo
export const amzWeek = sunday => { const t = new Date(isoAdd(sunday, 4) + "T00:00:00Z"); const y = t.getUTCFullYear(); const jan1 = Date.UTC(y, 0, 1); return { year: y, week: Math.ceil(((t - jan1) / 864e5 + 1) / 7) }; };
const dm = iso => iso.slice(8, 10) + "/" + iso.slice(5, 7);

// Horas vendidas de una estación en un día: null = dato de Amazon aún no disponible
export function soldHours(daily, dailyLast, st, iso) {
  if (st === "DIT8") { if (iso < HOURS.dit8SoldFrom) return 0; if (iso > HOURS.dit8SoldTo) return null; return HOURS.dit8Sold[iso]?.[1] ?? 0; }
  if (!daily || iso > dailyLast) return null;
  const row = daily[iso]; if (!row) return null;
  return (row[st]?.r || 0) * HOURS_BLOCK_H[st];
}

const ZERO = () => ({ r: 0, w: 0, s: 0, mr: 0, mw: 0, sk: 0, ij: 0, pl: 0, ul: 0, ld: 0, nn: 0, nh: 0, sold: 0, wCmp: 0, pend: 0, n: 0 });
export function aggregate(daily, dailyLast, stations, days) {
  const a = ZERO();
  days.forEach(iso => stations.forEach(st => {
    const v = HOURS.days[iso]?.[st]; const g = k => (v ? v[K[k]] : 0);
    ["r", "w", "s", "mr", "mw", "sk", "ij", "pl", "ul", "ld", "nn", "nh"].forEach(k => { a[k] += g(k); });
    if (st === "HQ") return;
    const sold = soldHours(daily, dailyLast, st, iso);
    if (sold == null) { if (g("w") > 0) a.pend++; } else { a.sold += sold; a.wCmp += g("w"); a.n++; }
  }));
  a.paidLeave = a.sk + a.ij + a.pl; a.paid = a.w + a.mw + a.paidLeave;
  a.soldPct = a.wCmp > 0 ? 100 * a.sold / a.wCmp : null; a.unsold = a.n ? a.wCmp - a.sold : null;
  a.mgmtPct = a.w + a.mw > 0 ? 100 * a.mw / (a.w + a.mw) : null; a.sickPct = a.w + a.mw > 0 ? 100 * a.sk / a.paid : null;
  return a;
}

export default function HoursTab({ daily, lang = "en", isMobile }) {
  const t = k => (L[lang] || L.en)[k] ?? L.en[k];
  const loc = lang === "it" ? "it-IT" : lang === "es" ? "es-ES" : "en-GB";
  const h = v => v == null ? "—" : v.toLocaleString(loc, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const p = v => v == null ? "—" : v.toFixed(1) + "%";
  const dailyLast = useMemo(() => Object.keys(daily || {}).sort().pop() || "", [daily]);
  const weeks = useMemo(() => { const m = new Map(); ALL_DAYS.forEach(iso => { const s = sundayOf(iso); if (!m.has(s)) m.set(s, []); m.get(s).push(iso); }); return [...m.entries()].map(([sunday, days]) => ({ sunday, days, ...amzWeek(sunday) })); }, []);
  const [wk, setWk] = useState("all");
  const [sel, setSel] = useState(HOURS_STATIONS);
  const days = wk === "all" ? ALL_DAYS : (weeks.find(w => w.sunday === wk)?.days || ALL_DAYS);
  const toggle = st => setSel(s => s.includes(st) ? s.filter(x => x !== st) : HOURS_STATIONS.filter(x => x === st || s.includes(x)));
  const tot = useMemo(() => aggregate(daily, dailyLast, sel, days), [daily, dailyLast, sel, days]);
  const hq = useMemo(() => aggregate(daily, dailyLast, ["HQ"], days), [daily, dailyLast, days]);
  const rows = useMemo(() => {
    const out = [];
    ["ssd", "amzl"].forEach(svc => { const sts = sel.filter(s => HOURS_SERVICE[s] === svc); if (!sts.length) return;
      sts.forEach(st => out.push({ key: st, label: st, color: COLORS[st], a: aggregate(daily, dailyLast, [st], days) }));
      out.push({ key: svc, label: t(svc), sub: true, a: aggregate(daily, dailyLast, sts, days) }); });
    return out;
  }, [daily, dailyLast, sel, days, lang]);
  const chart = useMemo(() => days.map(iso => { const a = aggregate(daily, dailyLast, sel, [iso]); return { day: dm(iso), worked: +a.w.toFixed(1), sold: a.n && !a.pend ? +a.sold.toFixed(1) : null, pct: a.pend === 0 && a.soldPct != null ? +a.soldPct.toFixed(1) : null }; }), [daily, dailyLast, sel, days]);
  const [gran, setGran] = useState("week");
  // Baja médica por periodo (día = días del periodo elegido; semana y mes = todo el rango de datos)
  const sick = useMemo(() => {
    const src = gran === "day" ? days : ALL_DAYS; const m = new Map();
    src.forEach(iso => {
      let key, label, note = "";
      if (gran === "day") { key = iso; label = dm(iso); }
      else if (gran === "week") { key = sundayOf(iso); label = "W" + amzWeek(key).week; }
      else { key = iso.slice(0, 7); label = iso.slice(5, 7) + "/" + iso.slice(0, 4); }
      if (!m.has(key)) m.set(key, { key, label, days: [] }); m.get(key).days.push(iso);
    });
    const rows = [...m.values()].map(b => ({ ...b, span: gran === "day" ? "" : `${dm(b.days[0])}–${dm(b.days[b.days.length - 1])}`, per: Object.fromEntries(sel.map(st => [st, aggregate(daily, dailyLast, [st], b.days)])), tot: aggregate(daily, dailyLast, sel, b.days) }));
    return { rows, per: Object.fromEntries(sel.map(st => [st, aggregate(daily, dailyLast, [st], src)])), tot: aggregate(daily, dailyLast, sel, src) };
  }, [gran, days, daily, dailyLast, sel]);
  const sickChart = useMemo(() => sick.rows.map(b => ({ label: b.label, ...Object.fromEntries(sel.map(st => [st, +b.per[st].sk.toFixed(1)])), pct: b.tot.sickPct != null ? +b.tot.sickPct.toFixed(2) : null })), [sick, sel]);
  const weekRows = useMemo(() => weeks.map(w => ({ ...w, a: aggregate(daily, dailyLast, sel, w.days) })), [weeks, daily, dailyLast, sel]);

  const card = { background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 12, padding: isMobile ? 14 : 18, marginBottom: 16 };
  const th = { padding: "7px 8px", fontSize: 10, color: "#6b7280", textAlign: "right", fontWeight: 700, borderBottom: "1px solid #e5e7eb", whiteSpace: "nowrap", fontFamily: F };
  const td = { padding: "7px 8px", fontSize: 12, color: "#111827", textAlign: "right", borderBottom: "1px solid #f3f4f6", whiteSpace: "nowrap", fontFamily: F, fontVariantNumeric: "tabular-nums" };
  const p2 = v => v == null ? "—" : v.toFixed(2) + "%";
  const sickColor = v => v == null || v === 0 ? "#6b7280" : v >= 5 ? "#b91c1c" : v >= 3 ? "#b45309" : "#111827";
  const pctColor = v => v == null ? "#6b7280" : v >= 95 ? "#15803d" : v >= 88 ? "#b45309" : "#b91c1c";
  const tile = (key, label, value, sub, color) => (
    <div key={key} data-kpi={"hrs-" + key} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 12, padding: "14px 16px" }}>
      <div style={{ fontSize: 10, color: "#6b7280", fontFamily: F, letterSpacing: 0.5 }}>{label}</div>
      <div style={{ fontSize: 24, fontWeight: 800, color: color || "#111827", fontFamily: F, marginTop: 4 }}>{value}</div>
      <div style={{ fontSize: 10, color: "#6b7280", fontFamily: F, marginTop: 2 }}>{sub}</div>
    </div>);
  const cells = a => (<>
    <td style={td}>{h(a.r)}</td><td style={{ ...td, fontWeight: 700 }}>{h(a.w)}</td><td style={td}>{a.n ? h(a.sold) : "—"}</td><td style={td}>{h(a.unsold)}</td>
    <td style={{ ...td, fontWeight: 700, color: pctColor(a.soldPct) }}>{p(a.soldPct)}</td><td style={td}>{h(a.mw)}</td><td style={td}>{p(a.mgmtPct)}</td>
    <td style={td}>{h(a.paidLeave)}</td><td style={td}>{h(a.sk)}</td><td style={td}>{h(a.ul)}</td><td style={td}>{a.nn} / {h(a.nh)}</td><td style={td}>{a.s.toLocaleString(loc)}</td></>);
  const head = (first) => (<tr><th style={{ ...th, textAlign: "left" }}>{first}</th>{["rostered", "worked", "sold", "unsold", "soldPct", "mgmt", "mgmtPct", "leavePaid", "sick", "leaveUnpaid", "noShow", "drvShifts"].map(k => <th key={k} style={th}>{t(k)}</th>)}</tr>);

  return (
    <div data-kpi="hours-tab" style={{ color: "#111827", fontFamily: F }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 12, alignItems: "flex-end", justifyContent: "space-between", marginBottom: 14 }}>
        <div style={{ maxWidth: 760 }}>
          <div style={{ fontSize: 18, fontWeight: 800 }}>{t("title")}</div>
          <div style={{ fontSize: 11, color: "#6b7280", marginTop: 4, lineHeight: 1.5 }}>{t("sub")}</div>
          <div data-kpi="hrs-coverage" style={{ fontSize: 10, color: "#6b7280", marginTop: 4 }}>{t("source")}: {dm(HOURS.from)}/{HOURS.from.slice(0, 4)} {t("to")} {dm(HOURS.to)}/{HOURS.to.slice(0, 4)} · Lighthouse → {dailyLast ? dm(dailyLast) : "—"} · DSP Console → {dm(HOURS.dit8SoldTo)}</div>
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center" }}>
          {HOURS_STATIONS.map(st => { const on = sel.includes(st); return (
            <button key={st} type="button" data-kpi={"hrs-chip-" + st} aria-pressed={on} onClick={() => toggle(st)} style={{ cursor: "pointer", border: `1px solid ${on ? COLORS[st] : "#d1d5db"}`, background: on ? COLORS[st] : "#ffffff", color: on ? "#ffffff" : "#374151", borderRadius: 999, padding: "5px 12px", fontSize: 11, fontWeight: 700, fontFamily: F }}>{st}</button>); })}
          <label htmlFor="hrs-week" style={{ fontSize: 10, color: "#6b7280", marginLeft: 6 }}>{t("period")}</label>
          <select id="hrs-week" data-kpi="hrs-week" value={wk} onChange={e => setWk(e.target.value)} style={{ border: "1px solid #d1d5db", borderRadius: 8, padding: "6px 10px", fontFamily: F, fontSize: 12, background: "#fff" }}>
            <option value="all">{t("all")} ({dm(HOURS.from)}–{dm(HOURS.to)})</option>
            {weeks.map(w => <option key={w.sunday} value={w.sunday}>W{w.week} · {dm(w.days[0])}–{dm(w.days[w.days.length - 1])}{w.days.length < 7 ? ` (${w.days.length} ${t("days")})` : ""}</option>)}
          </select>
        </div>
      </div>
      {!sel.length ? <div style={{ ...card, textAlign: "center", color: "#6b7280", fontSize: 12 }}>{t("empty")}</div> : (<>
        <div style={{ display: "grid", gridTemplateColumns: isMobile ? "repeat(2,1fr)" : "repeat(4,1fr)", gap: 12, marginBottom: 16 }}>
          {tile("paid", t("paid"), h(tot.paid), t("paidSub"))}
          {tile("worked", t("worked"), h(tot.w), `${tot.s.toLocaleString(loc)} ${t("shifts")}`)}
          {tile("sold", t("sold"), tot.n ? h(tot.sold) : "—", tot.pend ? `${t("pending")}: ${tot.pend}` : " ")}
          {tile("soldpct", t("soldPct"), p(tot.soldPct), `${t("unsold")}: ${h(tot.unsold)}`, pctColor(tot.soldPct))}
          {tile("mgmt", t("mgmt"), h(tot.mw), `${p(tot.mgmtPct)} · ${t("hq")}: ${h(hq.mr)}`)}
          {tile("sick", t("sick"), h(tot.sk), `${p(tot.sickPct)} ${t("ofPaid")}`)}
          {tile("leave", t("leavePaid"), h(tot.paidLeave), `${t("injury")}: ${h(tot.ij)} · ${t("leaveUnpaid")}: ${h(tot.ul)}`)}
          {tile("noshow", t("noShow"), String(tot.nn), `${h(tot.nh)} h`)}
        </div>
        <div style={card}>
          <div style={{ fontSize: 13, fontWeight: 800, marginBottom: 10 }}>{t("byStation")}</div>
          <div style={{ overflowX: "auto" }}>
            <table data-kpi="hrs-stations" style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>{head(t("station"))}</thead>
              <tbody>
                {rows.map(r => (<tr key={r.key} data-row={r.key} style={r.sub ? { background: "#f9fafb" } : undefined}>
                  <td style={{ ...td, textAlign: "left", fontWeight: 700, color: r.color || "#374151" }}>{r.label}</td>{cells(r.a)}</tr>))}
                <tr data-row="total" style={{ background: "#eef2ff" }}><td style={{ ...td, textAlign: "left", fontWeight: 800 }}>{t("total")}</td>{cells(tot)}</tr>
                <tr data-row="hq"><td style={{ ...td, textAlign: "left", color: "#6b7280" }}>{t("hq")}<span style={{ fontSize: 10 }}> — {t("hqNote")}</span></td>
                  <td style={td}>{h(hq.mr)}</td><td style={td}>—</td><td style={td}>—</td><td style={td}>—</td><td style={td}>—</td><td style={td}>{h(hq.mw)}</td><td style={td}>—</td><td style={td}>{h(hq.paidLeave)}</td><td style={td}>{h(hq.sk)}</td><td style={td}>{h(hq.ul)}</td><td style={td}>—</td><td style={td}>—</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div style={card} data-kpi="hrs-sick">
          <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "flex-end", justifyContent: "space-between", marginBottom: 10 }}>
            <div><div style={{ fontSize: 13, fontWeight: 800 }}>{t("sickTitle")}</div><div style={{ fontSize: 11, color: "#6b7280", marginTop: 3, maxWidth: 760, lineHeight: 1.5 }}>{t("sickSub")}</div></div>
            <div role="group" style={{ display: "flex", gap: 6 }}>
              {[["day", "gDay"], ["week", "gWeek"], ["month", "gMonth"]].map(([g, k]) => (
                <button key={g} type="button" data-kpi={"hrs-sick-" + g} aria-pressed={gran === g} onClick={() => setGran(g)} style={{ cursor: "pointer", border: `1px solid ${gran === g ? "#111827" : "#d1d5db"}`, background: gran === g ? "#111827" : "#ffffff", color: gran === g ? "#ffffff" : "#374151", borderRadius: 8, padding: "5px 12px", fontSize: 11, fontWeight: 700, fontFamily: F }}>{t(k)}</button>))}
            </div>
          </div>
          <div style={{ width: "100%", height: 240, marginBottom: 10 }}>
            <ResponsiveContainer>
              <ComposedChart data={sickChart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#f3f4f6" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} interval={gran === "day" ? (isMobile ? 3 : 1) : 0} />
                <YAxis yAxisId="h" tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} width={44} />
                <YAxis yAxisId="p" orientation="right" tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} width={40} unit="%" />
                <Tooltip contentStyle={{ fontFamily: F, fontSize: 11, borderRadius: 8, border: "1px solid #e5e7eb" }} />
                <Legend wrapperStyle={{ fontFamily: F, fontSize: 11 }} />
                {sel.map(st => <Bar key={st} isAnimationActive={false} yAxisId="h" stackId="sick" dataKey={st} name={st} fill={COLORS[st]} />)}
                <Line isAnimationActive={false} yAxisId="p" dataKey="pct" name={t("sickPctLine")} stroke="#111827" strokeWidth={2} dot={{ r: 2 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
          <div style={{ overflowX: "auto", maxHeight: gran === "day" ? 420 : undefined, overflowY: gran === "day" ? "auto" : undefined }}>
            <table data-kpi="hrs-sick-table" style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>
                <tr><th style={{ ...th, textAlign: "left" }} rowSpan={2}>{t("periodCol")}</th>{sel.map(st => <th key={st} colSpan={2} style={{ ...th, textAlign: "center", color: COLORS[st] }}>{st}</th>)}<th colSpan={2} style={{ ...th, textAlign: "center", color: "#111827" }}>{t("total")}</th></tr>
                <tr>{[...sel, "total"].map(st => [<th key={st + "h"} style={th}>{t("hrsCol")}</th>, <th key={st + "p"} style={th}>%</th>])}</tr>
              </thead>
              <tbody>
                {sick.rows.map(b => (<tr key={b.key} data-row={b.key}>
                  <td style={{ ...td, textAlign: "left", fontWeight: 700 }}>{b.label}{b.span && <span style={{ color: "#6b7280", fontWeight: 400, fontSize: 10 }}> {b.span}</span>}</td>
                  {sel.map(st => [<td key={st + "h"} style={td}>{h(b.per[st].sk)}</td>, <td key={st + "p"} style={{ ...td, color: sickColor(b.per[st].sickPct) }}>{p2(b.per[st].sickPct)}</td>])}
                  <td style={{ ...td, fontWeight: 700 }}>{h(b.tot.sk)}</td><td style={{ ...td, fontWeight: 700, color: sickColor(b.tot.sickPct) }}>{p2(b.tot.sickPct)}</td></tr>))}
                <tr data-row="total" style={{ background: "#eef2ff" }}><td style={{ ...td, textAlign: "left", fontWeight: 800 }}>{t("total")}</td>
                  {sel.map(st => [<td key={st + "h"} style={{ ...td, fontWeight: 700 }}>{h(sick.per[st].sk)}</td>, <td key={st + "p"} style={{ ...td, fontWeight: 700, color: sickColor(sick.per[st].sickPct) }}>{p2(sick.per[st].sickPct)}</td>])}
                  <td style={{ ...td, fontWeight: 800 }}>{h(sick.tot.sk)}</td><td style={{ ...td, fontWeight: 800, color: sickColor(sick.tot.sickPct) }}>{p2(sick.tot.sickPct)}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div style={card}>
          <div style={{ fontSize: 13, fontWeight: 800, marginBottom: 10 }}>{t("daily")}</div>
          <div style={{ width: "100%", height: 300 }}>
            <ResponsiveContainer>
              <ComposedChart data={chart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <CartesianGrid stroke="#f3f4f6" vertical={false} />
                <XAxis dataKey="day" tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} interval={isMobile ? 3 : 1} />
                <YAxis yAxisId="h" tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} width={44} />
                <YAxis yAxisId="p" orientation="right" domain={[50, 120]} tick={{ fontSize: 10, fill: "#6b7280", fontFamily: F }} width={40} unit="%" />
                <Tooltip contentStyle={{ fontFamily: F, fontSize: 11, borderRadius: 8, border: "1px solid #e5e7eb" }} />
                <Legend wrapperStyle={{ fontFamily: F, fontSize: 11 }} />
                <Bar isAnimationActive={false} yAxisId="h" dataKey="worked" name={t("worked")} fill="#93c5fd" radius={[3, 3, 0, 0]} />
                <Bar isAnimationActive={false} yAxisId="h" dataKey="sold" name={t("sold")} fill="#1d4ed8" radius={[3, 3, 0, 0]} />
                <Line isAnimationActive={false} yAxisId="p" dataKey="pct" name={t("soldLine")} stroke="#b45309" strokeWidth={2} dot={{ r: 2 }} connectNulls={false} />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div style={card}>
          <div style={{ fontSize: 13, fontWeight: 800, marginBottom: 10 }}>{t("weekly")}</div>
          <div style={{ overflowX: "auto" }}>
            <table data-kpi="hrs-weeks" style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead>{head(t("week"))}</thead>
              <tbody>{weekRows.map(w => (<tr key={w.sunday} data-row={"W" + w.week}><td style={{ ...td, textAlign: "left", fontWeight: 700 }}>W{w.week} <span style={{ color: "#6b7280", fontWeight: 400, fontSize: 10 }}>{dm(w.days[0])}–{dm(w.days[w.days.length - 1])}{w.days.length < 7 ? ` · ${w.days.length} ${t("days")}` : ""}{w.a.pend ? ` · ${t("pending")}` : ""}</span></td>{cells(w.a)}</tr>))}</tbody>
            </table>
          </div>
        </div>
        <div style={{ ...card, background: "#f9fafb" }}>
          <div style={{ fontSize: 12, fontWeight: 800, marginBottom: 6 }}>{t("notes")}</div>
          {["n1", "n2", "n3", "n4"].map(k => <div key={k} style={{ fontSize: 11, color: "#4b5563", lineHeight: 1.6 }}>• {t(k)}</div>)}
        </div>
      </>)}
    </div>
  );
}
