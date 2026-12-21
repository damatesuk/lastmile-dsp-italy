// Informe por conductor — DOCX a partir de data.json (salida de scripts/driver_report.py)
// Uso: node driver_report_docx.js data.json <salida.docx | carpeta> [--lang en|it] [--split]
//   --split: un documento por conductor (sólo con sus datos) en la carpeta indicada
const fs = require("fs"); const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  HeadingLevel, ShadingType, BorderStyle, PageBreak, LevelFormat, Footer, PageNumber,
} = require("docx");

const args = process.argv.slice(2);
const DATA = args[0] || "data.json"; const OUT = args[1] || "report.docx";
const LANG = args.includes("--lang") ? args[args.indexOf("--lang") + 1] : "en";
const SPLIT = args.includes("--split");
const J = JSON.parse(fs.readFileSync(DATA, "utf8"));
const FONT = "Arial";
const GREY = "F2F2F2", HEAD = "D9E2EC", RED = "C0392B", INK = "1F2933", MUTED = "5B6770";

// ── textos ───────────────────────────────────────────────────────────────────
const L = {
  en: {
    dec: ".", title: "Individual delivery performance vs. station colleagues",
    subtitle: (st) => `Amazon Fresh last-mile deliveries · station ${st} (Rome) · LSRL — Last Mile Solutions S.r.l.`,
    prepared: (g, to) => `Prepared ${g} from Amazon Lighthouse (QuickSight) extracts. Delivery data through ${to} (Amazon publishes with a 2–3 day lag; Saturday 19/12 is not yet available).`,
    driverLine: (t, st) => `Transporter ID ${t} · station ${st} · colleagues = all other ${st} drivers active in the same period`,
    summary: "Summary — the three requested indicators", detail: "Detail by period",
    sumHdr: ["Period", "Late >15 min — % of deliveries (colleagues)", "Late >15 min — orders (colleagues avg)", "Late any — orders (colleagues avg)", "Missed deliveries FTDC (colleagues avg)", "NCC — contact procedure (colleagues avg)"],
    sumHdrDriver: "Driver / period",
    pW51: "Week 51", pDec: "December to date", pNov: "November", pSix: "Last 6 months (W27–W51), per active week",
    colW51: (a, b) => `Week 51 (${a}–${b})`, colDec: (a, b) => `December to date (${a}–${b})`, colNov: (a, b) => `November (${a}–${b})`, colSix: (a, b) => `Last 6 months (W27–W51, ${a}–${b})`,
    indicator: "Indicator", na: "n/a ¹", notInExtract: "not in extract ¹", colleagues: "colleagues", ofWorked: (a, b) => `${a} of ${b} worked`, of: (a, b) => `${a} of ${b}`,
    perWeek: "/week", perDW: "/driver-week", drivers: "drivers", driverWeeks: "driver-weeks", ordersDays: (o, d) => `${o} orders / ${d} days`,
    r1: ["Late deliveries (>15 min after the customer's window)", "% of the driver's delivered orders — Amazon's 'Late' KPI"],
    r2: ["Late deliveries (>15 min) — number of orders", "colleagues: average per driver"],
    r3: ["Late deliveries (any delay) — number of orders", "colleagues: average per driver"],
    r4: ["Days with >15 min late deliveries", "a late route departure delays every order on the route, so days are the most robust measure"],
    r5: ["Missed deliveries attributed to the DSP/driver (Amazon class FTDC)", "orders not delivered for DSP-controllable reasons; colleagues: average per driver"],
    r6: ["Customer-contact procedure not followed (Amazon 'Not call compliant', NCC)", "orders marked undeliverable without the required customer / support contact; colleagues: average per driver"],
    r7: ["Delivered orders / days worked in the period ²", "from Amazon's DA-level summary; colleagues: average per driver"],
    r8: ["Colleagues in the comparison", "other drivers active at the station in the period"],
    ftdcNote: "Amazon's root cause for the missed deliveries (FTDC) — ", ftdcNone: "none in the periods above",
    pdNote: "Of the >15 min late deliveries, Amazon attributes to 'Pickup Delay' (route left the station late) — ",
    weekly: (n) => `${n} — weekly detail, last 6 months (Amazon weeks, Sunday to Saturday)`,
    wk: "Week", dates: "Dates", collAvg: "Colleagues — average per active driver", active: "Active", lateAny: "Late any", late15: "Late >15", total: "Total", activeWeeks: (n) => `${n} active weeks`, avgWeek: "avg/week",
    wkNote: "Colleague columns = average per active driver in that week (drivers with at least one Amazon-recorded defect). Red = more than twice the colleagues' average (and at least 10 late / 5 late >15 / 3 FTDC / 3 NCC).",
    redNote: (p) => `Red = more than twice the colleagues' figure. Colleagues = all other drivers active at the station in the same period (W51: ${p[0]}; December: ${p[1]}; November: ${p[2]}; 6 months: ${p[3]} driver-weeks).`,
    howTo: "How to read the figures",
    bullets: (J, P, fmtD) => [
      ["Late deliveries. ", "Orders delivered after the end of the customer's chosen delivery window. Amazon's scorecard metric counts those more than 15 minutes late ('Late >15 min'); the 'any delay' line also includes shorter delays. The percentage is the driver's late orders divided by the orders he delivered in the same days (Amazon DA-level summary)."],
      ["Missed deliveries (FTDC). ", "Amazon's defect class for orders not delivered for reasons Amazon attributes to the DSP or driver (root causes such as 'OTR SDS Non Compliant', 'Order Not Picked Up (DSP)', 'Open Order'). Orders not delivered for customer-side reasons (customer unavailable, no safe location, road closures) are a different class and are not counted here."],
      ["Customer-contact procedure (NCC). ", "Orders the driver marked undeliverable without following the required contact procedure (customer call / support), Amazon root cause 'Not call compliant'."],
      ["Colleagues' average. ", "Same indicator for every other driver active at the station in the same period, averaged per driver (per driver-week for the 6-month view). Averages for November and the 6-month view count drivers with at least one Amazon-recorded defect in the period."],
      ["¹ Per-driver delivered-order counts ", `exist in the Amazon extract only from ${fmtD(J.da_level_range[0])}; percentages are therefore given for Week 51 and for December (${fmtD(P[1].denominator_from)}–${fmtD(P[1].denominator_to)}). Earlier periods show order counts against the colleagues' average count, which is the same comparison without a denominator.`],
      ["² December counts ", `cover ${fmtD(P[1].from)}–${fmtD(P[1].to)}; delivered orders, days worked and the percentage cover ${fmtD(P[1].denominator_from)}–${fmtD(P[1].denominator_to)} (the days for which Amazon's DA-level summary is available).`],
      ["Pickup Delay. ", "For most late deliveries at the station Amazon records the root cause 'Pickup Delay' — the route left the station after its planned departure, which makes every order on that route late. Amazon holds the DSP accountable for it; whether the late departure was caused by the driver's arrival time or by dispatch is not recorded in Lighthouse and should be checked against the clock-in records (Deputy) before it is relied on."],
      ["Consistency check. ", `The order-level and DA-level Amazon extracts agree: ${J.consistency_check.order_level_late15} late >15 min orders at the station in both for ${fmtD(J.consistency_check.from)}–${fmtD(J.consistency_check.to)}.`],
      ["Names ", "are matched to Amazon transporter IDs from the HR roster; Amazon's data identifies drivers only by transporter ID."],
    ],
    footer: "LSRL · Amazon Lighthouse extract · confidential — internal use · page ",
  },
  it: {
    dec: ",", title: "Prestazioni di consegna individuali rispetto ai colleghi della stazione",
    subtitle: (st) => `Consegne Amazon Fresh ultimo miglio · stazione ${st} (Roma) · LSRL — Last Mile Solutions S.r.l.`,
    prepared: (g, to) => `Documento predisposto il ${g} dagli estratti Amazon Lighthouse (QuickSight). Dati di consegna fino al ${to} (Amazon pubblica con 2–3 giorni di ritardo; sabato 19/12 non è ancora disponibile).`,
    driverLine: (t, st) => `Transporter ID ${t} · stazione ${st} · colleghi = tutti gli altri autisti ${st} attivi nello stesso periodo`,
    summary: "Sintesi — i tre indicatori richiesti", detail: "Dettaglio per periodo",
    sumHdr: ["Periodo", "Ritardi >15 min — % delle consegne (colleghi)", "Ritardi >15 min — ordini (media colleghi)", "Ritardi, qualsiasi — ordini (media colleghi)", "Mancate consegne FTDC (media colleghi)", "NCC — procedura di contatto (media colleghi)"],
    sumHdrDriver: "Autista / periodo",
    pW51: "Settimana 51", pDec: "Dicembre (fino al 18/12)", pNov: "Novembre", pSix: "Ultimi 6 mesi (W27–W51), per settimana attiva",
    colW51: (a, b) => `Settimana 51 (${a}–${b})`, colDec: (a, b) => `Dicembre (${a}–${b})`, colNov: (a, b) => `Novembre (${a}–${b})`, colSix: (a, b) => `Ultimi 6 mesi (W27–W51, ${a}–${b})`,
    indicator: "Indicatore", na: "n/d ¹", notInExtract: "non nell'estratto ¹", colleagues: "colleghi", ofWorked: (a, b) => `${a} su ${b} lavorati`, of: (a, b) => `${a} su ${b}`,
    perWeek: "/sett.", perDW: "/autista-sett.", drivers: "autisti", driverWeeks: "autista-settimane", ordersDays: (o, d) => `${o} ordini / ${d} giorni`,
    r1: ["Consegne in ritardo (oltre 15 minuti dopo la fascia oraria del cliente)", "% degli ordini consegnati dall'autista — KPI Amazon 'Late'"],
    r2: ["Consegne in ritardo (>15 min) — numero di ordini", "colleghi: media per autista"],
    r3: ["Consegne in ritardo (qualsiasi ritardo) — numero di ordini", "colleghi: media per autista"],
    r4: ["Giorni con consegne in ritardo >15 min", "una partenza in ritardo della rotta ritarda tutti gli ordini della rotta: i giorni sono la misura più robusta"],
    r5: ["Mancate consegne attribuite al DSP/autista (classe Amazon FTDC)", "ordini non consegnati per cause controllabili dal DSP; colleghi: media per autista"],
    r6: ["Mancato rispetto della procedura di contatto con il cliente (Amazon 'Not call compliant', NCC)", "ordini segnati come non consegnabili senza il contatto richiesto con cliente / assistenza; colleghi: media per autista"],
    r7: ["Ordini consegnati / giorni lavorati nel periodo ²", "dal riepilogo Amazon per autista; colleghi: media per autista"],
    r8: ["Colleghi nel confronto", "altri autisti attivi nella stazione nel periodo"],
    ftdcNote: "Causa radice Amazon delle mancate consegne (FTDC) — ", ftdcNone: "nessuna nei periodi indicati",
    pdNote: "Dei ritardi >15 min, Amazon attribuisce a 'Pickup Delay' (rotta partita in ritardo dalla stazione) — ",
    weekly: (n) => `${n} — dettaglio settimanale, ultimi 6 mesi (settimane Amazon, da domenica a sabato)`,
    wk: "Sett.", dates: "Date", collAvg: "Colleghi — media per autista attivo", active: "Attivi", lateAny: "Ritardi", late15: "Ritardi >15", total: "Totale", activeWeeks: (n) => `${n} settimane attive`, avgWeek: "media/sett.",
    wkNote: "Colonne colleghi = media per autista attivo in quella settimana (autisti con almeno un difetto registrato da Amazon). Rosso = oltre il doppio della media dei colleghi (e almeno 10 ritardi / 5 ritardi >15 / 3 FTDC / 3 NCC).",
    redNote: (p) => `Rosso = oltre il doppio del valore dei colleghi. Colleghi = tutti gli altri autisti attivi nella stazione nello stesso periodo (sett. 51: ${p[0]}; dicembre: ${p[1]}; novembre: ${p[2]}; 6 mesi: ${p[3]} autista-settimane).`,
    howTo: "Come leggere i dati",
    bullets: (J, P, fmtD) => [
      ["Consegne in ritardo. ", "Ordini consegnati dopo la fine della fascia oraria scelta dal cliente. La metrica Amazon della scorecard conta quelli con oltre 15 minuti di ritardo ('Late >15 min'); la riga 'qualsiasi ritardo' include anche i ritardi più brevi. La percentuale è il rapporto tra gli ordini in ritardo dell'autista e gli ordini da lui consegnati negli stessi giorni (riepilogo Amazon per autista)."],
      ["Mancate consegne (FTDC). ", "Classe di difetto Amazon per gli ordini non consegnati per cause che Amazon attribuisce al DSP o all'autista (cause radice come 'OTR SDS Non Compliant', 'Order Not Picked Up (DSP)', 'Open Order'). Gli ordini non consegnati per cause riconducibili al cliente (cliente assente, nessun luogo sicuro, strade chiuse) appartengono a una classe diversa e non sono conteggiati."],
      ["Procedura di contatto con il cliente (NCC). ", "Ordini segnati dall'autista come non consegnabili senza seguire la procedura di contatto richiesta (chiamata al cliente / assistenza), causa radice Amazon 'Not call compliant'."],
      ["Media dei colleghi. ", "Lo stesso indicatore per tutti gli altri autisti attivi nella stazione nello stesso periodo, in media per autista (per autista-settimana nella vista a 6 mesi). Le medie di novembre e della vista a 6 mesi considerano gli autisti con almeno un difetto registrato da Amazon nel periodo."],
      ["¹ Il numero di ordini consegnati per autista ", `è presente nell'estratto Amazon solo dal ${fmtD(J.da_level_range[0])}; le percentuali sono quindi indicate per la settimana 51 e per dicembre (${fmtD(P[1].denominator_from)}–${fmtD(P[1].denominator_to)}). Per i periodi precedenti si riporta il numero di ordini a confronto con il numero medio dei colleghi: lo stesso confronto, senza denominatore.`],
      ["² I conteggi di dicembre ", `coprono ${fmtD(P[1].from)}–${fmtD(P[1].to)}; ordini consegnati, giorni lavorati e percentuale coprono ${fmtD(P[1].denominator_from)}–${fmtD(P[1].denominator_to)} (giorni per i quali è disponibile il riepilogo Amazon per autista).`],
      ["Pickup Delay. ", "Per la maggior parte dei ritardi della stazione Amazon registra la causa radice 'Pickup Delay': la rotta è partita dalla stazione dopo l'orario previsto, il che rende in ritardo tutti gli ordini della rotta. Amazon ne attribuisce la responsabilità al DSP; se la partenza in ritardo sia dovuta all'orario di arrivo dell'autista o alla dispatch non è registrato in Lighthouse e va verificato con le timbrature (Deputy) prima di farvi affidamento."],
      ["Verifica di coerenza. ", `Gli estratti Amazon a livello di ordine e a livello di autista coincidono: ${J.consistency_check.order_level_late15} ordini in ritardo >15 min nella stazione in entrambi per ${fmtD(J.consistency_check.from)}–${fmtD(J.consistency_check.to)}.`],
      ["Nomi ", "abbinati ai Transporter ID Amazon tramite l'anagrafica HR; i dati Amazon identificano gli autisti solo tramite Transporter ID."],
    ],
    footer: "LSRL · estratto Amazon Lighthouse · riservato — uso interno · pagina ",
  },
}[LANG];

const fmtD = (iso) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y}`; };
const pct = (num, den, dp = 1) => den ? `${(100 * num / den).toFixed(dp).replace(".", L.dec)}%` : L.na;
const n1 = (x, dp = 1) => (x == null ? "—" : Number(x).toFixed(dp).replace(".", L.dec));
const n0 = (x) => (x == null ? "—" : String(x));

// ── helpers docx ─────────────────────────────────────────────────────────────
const run = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || 20, bold: !!o.bold, italics: !!o.italics, color: o.color || INK });
const p = (text, o = {}) => new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { before: o.before ?? 0, after: o.after ?? 120, line: 276 }, keepNext: !!o.keepNext,
  children: Array.isArray(text) ? text : [run(text, o)] });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t, { size: 28, bold: true })] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t, { size: 24, bold: true })] });
const bullet = (children) => new Paragraph({ numbering: { reference: "bul", level: 0 }, spacing: { after: 40, line: 264 }, children });
const border = { style: BorderStyle.SINGLE, size: 4, color: "BFC7D1" };
const borders = { top: border, bottom: border, left: border, right: border };
const cell = (content, w, o = {}) => new TableCell({
  width: { size: w, type: WidthType.DXA }, borders, verticalAlign: "center", columnSpan: o.span,
  shading: o.fill ? { type: ShadingType.CLEAR, fill: o.fill, color: "auto" } : undefined,
  margins: { top: 50, bottom: 50, left: 80, right: 80 },
  children: (Array.isArray(content) ? content : [content]).map((c) => typeof c === "string"
    ? new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { after: 0, line: 240 }, children: [run(c, { size: o.size || 18, bold: !!o.bold, color: o.color || INK, italics: !!o.italics })] })
    : c),
});
const table = (widths, rows) => new Table({ width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA }, columnWidths: widths, rows });
const hdrRow = (labels, widths) => new TableRow({ tableHeader: true, children: labels.map((l, i) => cell(l, widths[i], { fill: HEAD, bold: true, align: i ? AlignmentType.CENTER : AlignmentType.LEFT })) });
const pageBreak = () => new Paragraph({ children: [new PageBreak()] });

// ── datos ────────────────────────────────────────────────────────────────────
const periods = J.periods; // W51, December to date, November
const FW = J.flow.weeks;
const flowTot = (t) => { const o = { active: 0 }; for (const w of FW) { const d = w.drivers[t] || {}; if ((d.defects || 0) > 0) o.active++; for (const [k, v] of Object.entries(d)) o[k] = (o[k] || 0) + v; } return o; };
const peersFlow = (() => { const o = { daWeeks: 0 }; for (const w of FW) { o.daWeeks += w.n_peers; for (const [k, v] of Object.entries(w.peers_total)) o[k] = (o[k] || 0) + v; } return o; })();
const pfAvg = (k) => peersFlow[k] / peersFlow.daWeeks;
const colLabel = (P) => P.label === "W51" ? L.colW51(fmtD(P.from), fmtD(P.to)) : P.label === "December to date" ? L.colDec(fmtD(P.from), fmtD(P.to)) : L.colNov(fmtD(P.from), fmtD(P.to));
const rowLabel = (P) => P.label === "W51" ? L.pW51 : P.label === "December to date" ? L.pDec : L.pNov;
const sixLabel = L.colSix(fmtD(J.flow.from), fmtD(J.order_level_range[1]));
const red = (a, b, min) => a >= min && a > 2 * b;

// ── tabla sintética (filas = periodos) para uno o varios conductores ─────────
function summaryTable(tids) {
  const SW = [2300, 1700, 1700, 1700, 1700, 1700];
  const srows = [hdrRow([tids.length > 1 ? L.sumHdrDriver : L.sumHdr[0], ...L.sumHdr.slice(1)], SW)];
  const cc = (v, w, isRed) => cell(v, w, { align: AlignmentType.CENTER, color: isRed ? RED : INK, bold: !!isRed });
  for (const t of tids) {
    if (tids.length > 1) srows.push(new TableRow({ cantSplit: true, children: [cell(J.names[t], SW[0], { fill: GREY, bold: true }), ...SW.slice(1).map((w) => cell("", w, { fill: GREY }))] }));
    for (const P of periods) {
      const c = P.drivers[t].counts, da = P.drivers[t].da, pk = P.peers, hasDen = !!P.denominator_from;
      const pctCell = hasDen ? `${pct(c.late15_in_denom, da.orders)} (${pct(pk.counts_total.late15_in_denom, pk.da_total.orders)})` : L.na;
      srows.push(new TableRow({ cantSplit: true, children: [
        cell(rowLabel(P), SW[0]),
        cc(pctCell, SW[1], hasDen && c.late15_in_denom / da.orders > 2 * pk.counts_total.late15_in_denom / pk.da_total.orders),
        cc(`${c.late15 || 0} (${n1(pk.avg.late15 || 0)})`, SW[2], red(c.late15 || 0, pk.avg.late15 || 0, 5)),
        cc(`${c.late || 0} (${n1(pk.avg.late || 0)})`, SW[3], red(c.late || 0, pk.avg.late || 0, 10)),
        cc(`${c.ftdc || 0} (${n1(pk.avg.ftdc || 0, 2)})`, SW[4], red(c.ftdc || 0, pk.avg.ftdc || 0, 3)),
        cc(`${c.ncc || 0} (${n1(pk.avg.ncc || 0, 2)})`, SW[5], red(c.ncc || 0, pk.avg.ncc || 0, 3)),
      ] }));
    }
    const six = flowTot(t);
    srows.push(new TableRow({ cantSplit: true, children: [
      cell(L.pSix, SW[0]), cc(L.na, SW[1], false),
      cc(`${n1((six.late15 || 0) / six.active)} (${n1(pfAvg("late15"))})`, SW[2], (six.late15 || 0) / six.active > 2 * pfAvg("late15")),
      cc(`${n1((six.late || 0) / six.active)} (${n1(pfAvg("late"))})`, SW[3], (six.late || 0) / six.active > 2 * pfAvg("late")),
      cc(`${n1((six.ftdc || 0) / six.active, 2)} (${n1(pfAvg("ftdc"), 2)})`, SW[4], (six.ftdc || 0) / six.active > 2 * pfAvg("ftdc")),
      cc(`${n1((six.ncc || 0) / six.active, 2)} (${n1(pfAvg("ncc"), 2)})`, SW[5], (six.ncc || 0) / six.active > 2 * pfAvg("ncc")),
    ] }));
  }
  return [table(SW, srows), p([run(L.redNote([periods[0].n_peers, periods[1].n_peers, periods[2].n_peers, peersFlow.daWeeks]), { size: 15, color: MUTED })], { before: 80, after: 200 })];
}

// ── tabla de detalle por periodo (columnas = periodos) ───────────────────────
function detailTable(t) {
  const out = [];
  const W = [3000, 1700, 1700, 1700, 1800];
  const rows = [hdrRow([L.indicator, ...periods.map(colLabel), sixLabel], W)];
  const val = (driver, peer, o = {}) => cell([
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: [run(driver, { size: 18, bold: true, color: o.red ? RED : INK })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: [run(peer == null ? "" : `${L.colleagues}: ${peer}`, { size: 15, color: MUTED })] }),
  ], o.w);
  const lab = (t1, t2) => cell([
    new Paragraph({ spacing: { after: 0, line: 240 }, children: [run(t1, { size: 18, bold: true })] }),
    ...(t2 ? [new Paragraph({ spacing: { after: 0, line: 240 }, children: [run(t2, { size: 15, color: MUTED })] })] : []),
  ], W[0], { fill: GREY });
  const per = (P) => { const d = P.drivers[t]; return { c: d.counts, da: d.da, pk: P.peers, hasDen: !!P.denominator_from }; };
  const six = flowTot(t);
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r1),
    ...periods.map((P, i) => { const { c, da, pk, hasDen } = per(P);
      if (!hasDen) return val(L.na, null, { w: W[i + 1] });
      const dv = da.orders ? 100 * c.late15_in_denom / da.orders : null, pv = 100 * pk.counts_total.late15_in_denom / pk.da_total.orders;
      return val(dv == null ? L.na : pct(c.late15_in_denom, da.orders), pct(pk.counts_total.late15_in_denom, pk.da_total.orders), { w: W[i + 1], red: dv != null && dv > 2 * pv }); }),
    val(L.na, null, { w: W[4] })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r2),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.late15 || 0), n1(pk.avg.late15 || 0), { w: W[i + 1], red: red(c.late15 || 0, pk.avg.late15 || 0, 5) }); }),
    val(`${n0(six.late15 || 0)} (${n1((six.late15 || 0) / six.active)}${L.perWeek})`, `${n1(pfAvg("late15"))}${L.perDW}`, { w: W[4], red: (six.late15 || 0) / six.active > 2 * pfAvg("late15") })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r3),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.late || 0), n1(pk.avg.late || 0), { w: W[i + 1], red: red(c.late || 0, pk.avg.late || 0, 10) }); }),
    val(`${n0(six.late || 0)} (${n1((six.late || 0) / six.active)}${L.perWeek})`, `${n1(pfAvg("late"))}${L.perDW}`, { w: W[4], red: (six.late || 0) / six.active > 2 * pfAvg("late") })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r4),
    ...periods.map((P, i) => { const { c, da, pk, hasDen } = per(P);
      const dd = hasDen ? L.ofWorked(c.late15_days_in_denom, da.days) : `${c.late15_days}`;
      const pp = hasDen ? L.of(n1(pk.avg.late15_days_in_denom), n1(pk.avg_da.days)) : n1(pk.avg.late15_days);
      return val(dd, pp, { w: W[i + 1] }); }),
    val("—", null, { w: W[4] })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r5),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.ftdc || 0), n1(pk.avg.ftdc || 0, 2), { w: W[i + 1], red: red(c.ftdc || 0, pk.avg.ftdc || 0, 3) }); }),
    val(`${n0(six.ftdc || 0)} (${n1((six.ftdc || 0) / six.active, 2)}${L.perWeek})`, `${n1(pfAvg("ftdc"), 2)}${L.perDW}`, { w: W[4], red: (six.ftdc || 0) / six.active > 2 * pfAvg("ftdc") })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r6),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.ncc || 0), n1(pk.avg.ncc || 0, 2), { w: W[i + 1], red: red(c.ncc || 0, pk.avg.ncc || 0, 3) }); }),
    val(`${n0(six.ncc || 0)} (${n1((six.ncc || 0) / six.active, 2)}${L.perWeek})`, `${n1(pfAvg("ncc"), 2)}${L.perDW}`, { w: W[4], red: (six.ncc || 0) / six.active > 2 * pfAvg("ncc") })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r7),
    ...periods.map((P, i) => { const { da, pk, hasDen } = per(P); return hasDen
      ? val(L.ordersDays(da.orders || 0, da.days || 0), `${n1(pk.avg_da.orders, 0)} / ${n1(pk.avg_da.days)}`, { w: W[i + 1] })
      : val(L.notInExtract, null, { w: W[i + 1] }); }),
    val(L.notInExtract, null, { w: W[4] })] }));
  rows.push(new TableRow({ cantSplit: true, children: [lab(...L.r8),
    ...periods.map((P, i) => val(`${P.n_peers} ${L.drivers}`, null, { w: W[i + 1] })),
    val(`${peersFlow.daWeeks} ${L.driverWeeks}`, null, { w: W[4] })] }));
  out.push(table(W, rows));
  const notes = [];
  for (const P of periods) { const c = P.drivers[t].counts; const parts = Object.entries(c).filter(([k, v]) => k.startsWith("ftdc:") && v).map(([k, v]) => `${k.slice(5)} ${v}`); if (parts.length) notes.push(`${rowLabel(P)}: ${parts.join(", ")}`); }
  out.push(p([run(L.ftdcNote, { size: 16, color: MUTED, bold: true }), run(notes.length ? notes.join(" · ") : L.ftdcNone, { size: 16, color: MUTED })], { before: 100, after: 60 }));
  const pdl = periods.map((P) => { const c = P.drivers[t].counts; return `${rowLabel(P)}: ${c.late15_pickup || 0} ${LANG === "it" ? "su" : "of"} ${c.late15 || 0}`; }).join(" · ");
  out.push(p([run(L.pdNote, { size: 16, color: MUTED, bold: true }), run(pdl, { size: 16, color: MUTED })], { after: 160 }));
  return out;
}

// ── tabla semanal ────────────────────────────────────────────────────────────
function weeklyTable(t) {
  const name = J.names[t]; const six = flowTot(t); const out = [];
  out.push(h2(L.weekly(name)));
  const WW = [1000, 1200, 800, 800, 700, 700, 1100, 1100, 1000, 1000, 700];
  const hc = (txt, w, fill, span) => cell(txt, w, { fill, bold: true, align: AlignmentType.CENTER, span });
  const wrows = [
    new TableRow({ tableHeader: true, cantSplit: true, children: [hc(L.wk, WW[0], HEAD), hc(L.dates, WW[1], HEAD), hc(name.split(",")[0], WW[2] + WW[3] + WW[4] + WW[5], HEAD, 4), hc(L.collAvg, WW[6] + WW[7] + WW[8] + WW[9], GREY, 4), hc(L.active, WW[10], GREY)] }),
    new TableRow({ tableHeader: true, cantSplit: true, children: [hc("", WW[0], HEAD), hc("", WW[1], HEAD), hc(L.lateAny, WW[2], HEAD), hc(L.late15, WW[3], HEAD), hc("FTDC", WW[4], HEAD), hc("NCC", WW[5], HEAD), hc(L.lateAny, WW[6], GREY), hc(L.late15, WW[7], GREY), hc("FTDC", WW[8], GREY), hc("NCC", WW[9], GREY), hc(L.drivers, WW[10], GREY)] }),
  ];
  for (const w of FW) {
    const d = w.drivers[t] || {}; const np = Math.max(w.n_peers, 1); const pt = w.peers_total;
    const c = (v, w_, isRed) => cell(v, w_, { align: AlignmentType.CENTER, color: isRed ? RED : INK, bold: !!isRed });
    const g = (v, w_) => cell(v, w_, { align: AlignmentType.CENTER, color: MUTED });
    const lateAny = d.late || 0, l15 = d.late15 || 0;
    wrows.push(new TableRow({ cantSplit: true, children: [
      cell(w.week.replace("2026-", ""), WW[0]), cell(`${fmtD(w.from).slice(0, 5)}–${fmtD(w.to).slice(0, 5)}`, WW[1]),
      c(String(lateAny), WW[2], red(lateAny, (pt.late || 0) / np, 10)), c(String(l15), WW[3], red(l15, (pt.late15 || 0) / np, 5)),
      c(String(d.ftdc || 0), WW[4], (d.ftdc || 0) >= 3), c(String(d.ncc || 0), WW[5], (d.ncc || 0) >= 3),
      g(n1((pt.late || 0) / np), WW[6]), g(n1((pt.late15 || 0) / np), WW[7]), g(n1((pt.ftdc || 0) / np, 2), WW[8]), g(n1((pt.ncc || 0) / np, 2), WW[9]), g(String(w.n_das), WW[10]),
    ] }));
  }
  const tc = (v, w_, bold = true) => cell(v, w_, { fill: GREY, bold, align: AlignmentType.CENTER, color: bold ? INK : MUTED });
  wrows.push(new TableRow({ cantSplit: true, children: [
    cell(L.total, WW[0], { fill: GREY, bold: true }), cell(L.activeWeeks(six.active), WW[1], { fill: GREY, bold: true }),
    tc(String(six.late || 0), WW[2]), tc(String(six.late15 || 0), WW[3]), tc(String(six.ftdc || 0), WW[4]), tc(String(six.ncc || 0), WW[5]),
    tc(n1(pfAvg("late")), WW[6], false), tc(n1(pfAvg("late15")), WW[7], false), tc(n1(pfAvg("ftdc"), 2), WW[8], false), tc(n1(pfAvg("ncc"), 2), WW[9], false), tc(L.avgWeek, WW[10], false),
  ] }));
  out.push(table(WW, wrows));
  out.push(p([run(L.wkNote, { size: 15, color: MUTED })], { before: 80 }));
  return out;
}

function howTo() {
  return [h2(L.howTo), ...L.bullets(J, periods, fmtD).map(([b, t]) => bullet([run(b, { bold: true, size: 18 }), run(t, { size: 18 })]))];
}

function header() {
  return [
    new Paragraph({ heading: HeadingLevel.TITLE, children: [run(L.title, { size: 36, bold: true })] }),
    p([run(L.subtitle(J.station), { size: 22, color: MUTED })], { after: 60 }),
    p([run(L.prepared(fmtD(J.generated), fmtD(J.order_level_range[1])), { size: 18, color: MUTED })], { after: 200 }),
  ];
}

function buildDoc(body) {
  return new Document({
    creator: "LSRL — Ops quality", title: L.title,
    styles: { default: { document: { run: { font: FONT, size: 20 } } },
      paragraphStyles: [
        { id: "Title", name: "Title", basedOn: "Normal", run: { font: FONT, size: 36, bold: true, color: INK }, paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
        { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 28, bold: true, color: INK }, paragraph: { spacing: { before: 240, after: 80 }, keepNext: true, outlineLevel: 0 } },
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 24, bold: true, color: INK }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 1 } },
      ] },
    numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] }] },
    sections: [{
      properties: { page: { margin: { top: 1000, bottom: 900, left: 900, right: 900 } } },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [run(L.footer, { size: 15, color: MUTED }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 15, color: MUTED })] })] }) },
      children: body,
    }],
  });
}

const slug = (s) => s.replace(/,/g, "").replace(/\s+/g, "_").normalize("NFD").replace(/[\u0300-\u036f]/g, "");
(async () => {
  const tids = Object.keys(J.names);
  if (SPLIT) {
    fs.mkdirSync(OUT, { recursive: true });
    for (const t of tids) {
      const body = [...header(), h1(J.names[t]), p([run(L.driverLine(t, J.station), { color: MUTED, size: 18 })], { after: 160 }),
        h2(L.summary), ...summaryTable([t]), ...howTo(), pageBreak(), h2(L.detail), ...detailTable(t), pageBreak(), ...weeklyTable(t)];
      const file = path.join(OUT, `${J.station}_${slug(J.names[t])}_${J.generated}.docx`);
      fs.writeFileSync(file, await Packer.toBuffer(buildDoc(body))); console.log("written", file);
    }
  } else {
    const body = [...header(), h2(L.summary), ...summaryTable(tids), ...howTo(), pageBreak()];
    tids.forEach((t, i) => { body.push(h1(J.names[t]), p([run(L.driverLine(t, J.station), { color: MUTED, size: 18 })], { after: 160 }), ...detailTable(t), pageBreak(), ...weeklyTable(t)); if (i < tids.length - 1) body.push(pageBreak()); });
    fs.writeFileSync(OUT, await Packer.toBuffer(buildDoc(body))); console.log("written", OUT);
  }
})();
