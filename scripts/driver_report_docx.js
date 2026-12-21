// Informe por conductor (UIT4) — genera DOCX a partir de data.json (salida de scripts/driver_report.py)
const fs = require("fs");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, AlignmentType,
  HeadingLevel, ShadingType, BorderStyle, PageBreak, LevelFormat, Footer, PageNumber, TabStopType,
} = require("docx");

const J = JSON.parse(fs.readFileSync(process.argv[2] || "data.json", "utf8"));
const OUT = process.argv[3] || "report.docx";
const FONT = "Arial";
const GREY = "F2F2F2", HEAD = "D9E2EC", RED = "C0392B", INK = "1F2933", MUTED = "5B6770";

const fmtD = (iso) => { const [y, m, d] = iso.split("-"); return `${d}/${m}/${y}`; };
const pct = (num, den, dp = 1) => den ? `${(100 * num / den).toFixed(dp)}%` : "n/a";
const n1 = (x, dp = 1) => (x == null ? "—" : Number(x).toFixed(dp));
const n0 = (x) => (x == null ? "—" : String(x));

// ── helpers docx ─────────────────────────────────────────────────────────────
const run = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || 20, bold: !!o.bold, italics: !!o.italics, color: o.color || INK });
const p = (text, o = {}) => new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { before: o.before ?? 0, after: o.after ?? 120, line: 276 }, keepNext: !!o.keepNext,
  children: Array.isArray(text) ? text : [run(text, o)] });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t, { size: 28, bold: true })] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t, { size: 24, bold: true })] });
const bullet = (children) => new Paragraph({ numbering: { reference: "bul", level: 0 }, spacing: { after: 60, line: 276 }, children: Array.isArray(children) ? children : [run(children)] });
const border = { style: BorderStyle.SINGLE, size: 4, color: "BFC7D1" };
const borders = { top: border, bottom: border, left: border, right: border };
const cell = (content, w, o = {}) => new TableCell({
  width: { size: w, type: WidthType.DXA }, borders, verticalAlign: "center",
  shading: o.fill ? { type: ShadingType.CLEAR, fill: o.fill, color: "auto" } : undefined,
  margins: { top: 50, bottom: 50, left: 80, right: 80 },
  children: (Array.isArray(content) ? content : [content]).map((c) => typeof c === "string"
    ? new Paragraph({ alignment: o.align || AlignmentType.LEFT, spacing: { after: 0, line: 240 }, children: [run(c, { size: o.size || 18, bold: !!o.bold, color: o.color || INK, italics: !!o.italics })] })
    : c),
});
const table = (widths, rows) => new Table({ width: { size: widths.reduce((a, b) => a + b, 0), type: WidthType.DXA }, columnWidths: widths, rows });
const hdrRow = (labels, widths) => new TableRow({ tableHeader: true, children: labels.map((l, i) => cell(l, widths[i], { fill: HEAD, bold: true, align: i ? AlignmentType.CENTER : AlignmentType.LEFT })) });

// ── datos ────────────────────────────────────────────────────────────────────
const periods = J.periods; // W51, December to date, November
const FW = J.flow.weeks;
const flowTot = (t) => { const o = { active: 0 }; for (const w of FW) { const d = w.drivers[t] || {}; if ((d.defects || 0) > 0) o.active++; for (const [k, v] of Object.entries(d)) o[k] = (o[k] || 0) + v; } return o; };
const peersFlow = (() => { const o = { daWeeks: 0 }; for (const w of FW) { o.daWeeks += w.n_peers; for (const [k, v] of Object.entries(w.peers_total)) o[k] = (o[k] || 0) + v; } return o; })();
const pfAvg = (k) => peersFlow[k] / peersFlow.daWeeks;

const colLabel = (P) => P.label === "W51" ? `Week 51 (${fmtD(P.from)}–${fmtD(P.to)})` : P.label === "December to date" ? `December to date (${fmtD(P.from)}–${fmtD(P.to)})` : `November (${fmtD(P.from)}–${fmtD(P.to)})`;
const sixLabel = `Last 6 months (W27–W51, ${fmtD(J.flow.from)}–${fmtD(J.order_level_range[1])})`;

function driverSection(t) {
  const name = J.names[t];
  const out = [];
  out.push(h1(`${name}`));
  out.push(p([run(`Transporter ID ${t} · station ${J.station} · colleagues = all other ${J.station} drivers active in the same period`, { color: MUTED, size: 18 })], { after: 160 }));

  // ── tabla resumen (las tres líneas solicitadas + contexto) ──
  const W = [3000, 1700, 1700, 1700, 1800];
  const rows = [hdrRow(["Indicator", ...periods.map(colLabel), sixLabel], W)];
  const val = (driver, peer, o = {}) => cell([
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: [run(driver, { size: 18, bold: true, color: o.red ? RED : INK })] }),
    new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: [run(peer == null ? "" : `colleagues: ${peer}`, { size: 15, color: MUTED })] }),
  ], o.w);
  const lab = (t1, t2) => cell([
    new Paragraph({ spacing: { after: 0, line: 240 }, children: [run(t1, { size: 18, bold: true })] }),
    ...(t2 ? [new Paragraph({ spacing: { after: 0, line: 240 }, children: [run(t2, { size: 15, color: MUTED })] })] : []),
  ], W[0], { fill: GREY });

  const per = (P) => { const d = P.drivers[t]; const c = d.counts, da = d.da, pk = P.peers; return { c, da, pk, hasDen: !!P.denominator_from }; };
  const six = flowTot(t);

  // 1. Late deliveries >15 min — % of deliveries
  rows.push(new TableRow({ children: [lab("Late deliveries (>15 min after the customer's window)", "% of the driver's delivered orders — Amazon's 'Late' KPI"),
    ...periods.map((P, i) => { const { c, da, pk, hasDen } = per(P);
      if (!hasDen) return val("n/a ¹", null, { w: W[i + 1] });
      const dv = da.orders ? 100 * c.late15_in_denom / da.orders : null, pv = 100 * pk.counts_total.late15_in_denom / pk.da_total.orders;
      return val(dv == null ? "n/a" : pct(c.late15_in_denom, da.orders), pct(pk.counts_total.late15_in_denom, pk.da_total.orders), { w: W[i + 1], red: dv != null && dv > 2 * pv }); }),
    val("n/a ¹", null, { w: W[4] })] }));
  // 1b. Late >15 — orders
  rows.push(new TableRow({ children: [lab("Late deliveries (>15 min) — number of orders", "colleagues: average per driver"),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.late15 || 0), n1(pk.avg.late15 || 0), { w: W[i + 1], red: (c.late15 || 0) > 2 * (pk.avg.late15 || 0) }); }),
    val(`${n0(six.late15 || 0)} (${n1((six.late15 || 0) / six.active)}/week)`, `${n1(pfAvg("late15"))}/driver-week`, { w: W[4], red: (six.late15 || 0) / six.active > 2 * pfAvg("late15") })] }));
  // 1c. Late any — orders
  rows.push(new TableRow({ children: [lab("Late deliveries (any delay) — number of orders", "colleagues: average per driver"),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.late || 0), n1(pk.avg.late || 0), { w: W[i + 1], red: (c.late || 0) > 2 * (pk.avg.late || 0) }); }),
    val(`${n0(six.late || 0)} (${n1((six.late || 0) / six.active)}/week)`, `${n1(pfAvg("late"))}/driver-week`, { w: W[4], red: (six.late || 0) / six.active > 2 * pfAvg("late") })] }));
  // 1d. Days with >15 min lates
  rows.push(new TableRow({ children: [lab("Days with >15 min late deliveries", "a late route departure delays every order on the route, so days are the most robust measure"),
    ...periods.map((P, i) => { const { c, da, pk, hasDen } = per(P);
      const dd = hasDen ? `${c.late15_days_in_denom} of ${da.days} worked` : `${c.late15_days}`;
      const pp = hasDen ? `${n1(pk.avg.late15_days_in_denom)} of ${n1(pk.avg_da.days)}` : n1(pk.avg.late15_days);
      return val(dd, pp, { w: W[i + 1] }); }),
    val("—", null, { w: W[4] })] }));
  // 2. Missed deliveries (FTDC)
  rows.push(new TableRow({ children: [lab("Missed deliveries attributed to the DSP/driver (Amazon class FTDC)", "orders not delivered for DSP-controllable reasons; colleagues: average per driver"),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.ftdc || 0), n1(pk.avg.ftdc || 0, 2), { w: W[i + 1], red: (c.ftdc || 0) >= 3 && (c.ftdc || 0) > 2 * (pk.avg.ftdc || 0) }); }),
    val(`${n0(six.ftdc || 0)} (${n1((six.ftdc || 0) / six.active, 2)}/week)`, `${n1(pfAvg("ftdc"), 2)}/driver-week`, { w: W[4], red: (six.ftdc || 0) / six.active > 2 * pfAvg("ftdc") })] }));
  // 3. NCC
  rows.push(new TableRow({ children: [lab("Customer-contact procedure not followed (Amazon 'Not call compliant', NCC)", "orders marked undeliverable without the required customer / support contact; colleagues: average per driver"),
    ...periods.map((P, i) => { const { c, pk } = per(P); return val(n0(c.ncc || 0), n1(pk.avg.ncc || 0, 2), { w: W[i + 1], red: (c.ncc || 0) >= 3 && (c.ncc || 0) > 2 * (pk.avg.ncc || 0) }); }),
    val(`${n0(six.ncc || 0)} (${n1((six.ncc || 0) / six.active, 2)}/week)`, `${n1(pfAvg("ncc"), 2)}/driver-week`, { w: W[4], red: (six.ncc || 0) / six.active > 2 * pfAvg("ncc") })] }));
  // context: orders & days
  rows.push(new TableRow({ children: [lab("Delivered orders / days worked in the period ²", "from Amazon's DA-level summary; colleagues: average per driver"),
    ...periods.map((P, i) => { const { da, pk, hasDen } = per(P); return hasDen
      ? val(`${da.orders || 0} orders / ${da.days || 0} days`, `${n1(pk.avg_da.orders, 0)} / ${n1(pk.avg_da.days)}`, { w: W[i + 1] })
      : val("not in extract ¹", null, { w: W[i + 1] }); }),
    val("not in extract ¹", null, { w: W[4] })] }));
  rows.push(new TableRow({ children: [lab("Colleagues in the comparison", "other drivers active at the station in the period"),
    ...periods.map((P, i) => val(`${P.n_peers} drivers`, null, { w: W[i + 1] })),
    val(`${peersFlow.daWeeks} driver-weeks`, null, { w: W[4] })] }));
  out.push(table(W, rows));

  // FTDC attribution + pickup-delay note
  const notes = [];
  for (const P of periods) { const c = P.drivers[t].counts; const parts = Object.entries(c).filter(([k, v]) => k.startsWith("ftdc:") && v).map(([k, v]) => `${k.slice(5)} ${v}`); if (parts.length) notes.push(`${P.label}: ${parts.join(", ")}`); }
  out.push(p([run("Amazon's root cause for the missed deliveries (FTDC) — ", { size: 16, color: MUTED, bold: true }), run(notes.length ? notes.join(" · ") : "none in the periods above", { size: 16, color: MUTED })], { before: 100, after: 60 }));
  const pdl = periods.map((P) => { const c = P.drivers[t].counts; return `${P.label}: ${c.late15_pickup || 0} of ${c.late15 || 0}`; }).join(" · ");
  out.push(p([run("Of the >15 min late deliveries, Amazon attributes to 'Pickup Delay' (route left the station late) — ", { size: 16, color: MUTED, bold: true }), run(pdl, { size: 16, color: MUTED })], { after: 160 }));

  // ── tabla semanal 6 meses ──
  out.push(new Paragraph({ children: [new PageBreak()] }));
  out.push(h2(`${name} — weekly detail, last 6 months (Amazon weeks, Sunday to Saturday)`));
  const WW = [800, 1300, 800, 800, 700, 700, 1100, 1100, 1000, 1000, 800];
  const hc = (txt, w, fill, span) => new TableCell({ width: { size: w, type: WidthType.DXA }, borders, columnSpan: span, verticalAlign: "center",
    shading: { type: ShadingType.CLEAR, fill, color: "auto" }, margins: { top: 50, bottom: 50, left: 80, right: 80 },
    children: [new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 0, line: 240 }, children: [run(txt, { size: 18, bold: true })] })] });
  const wrows = [
    new TableRow({ tableHeader: true, children: [
      hc("Week", WW[0], HEAD), hc("Dates", WW[1], HEAD),
      hc(name.split(",")[0], WW[2] + WW[3] + WW[4] + WW[5], HEAD, 4),
      hc("Colleagues — average per active driver", WW[6] + WW[7] + WW[8] + WW[9], GREY, 4),
      hc("Active", WW[10], GREY),
    ] }),
    new TableRow({ tableHeader: true, children: [
      hc("", WW[0], HEAD), hc("", WW[1], HEAD),
      hc("Late any", WW[2], HEAD), hc("Late >15", WW[3], HEAD), hc("FTDC", WW[4], HEAD), hc("NCC", WW[5], HEAD),
      hc("Late any", WW[6], GREY), hc("Late >15", WW[7], GREY), hc("FTDC", WW[8], GREY), hc("NCC", WW[9], GREY),
      hc("drivers", WW[10], GREY),
    ] }),
  ];
  for (const w of FW) {
    const d = w.drivers[t] || {}; const np = Math.max(w.n_peers, 1); const pt = w.peers_total;
    const c = (v, w_, red) => cell(v, w_, { align: AlignmentType.CENTER, color: red ? RED : INK, bold: !!red });
    const lateAny = d.late || 0, l15 = d.late15 || 0;
    wrows.push(new TableRow({ children: [
      cell(w.week.replace("2026-", ""), WW[0]), cell(`${fmtD(w.from).slice(0, 5)}–${fmtD(w.to).slice(0, 5)}`, WW[1]),
      c(String(lateAny), WW[2], lateAny > 2 * (pt.late || 0) / np && lateAny >= 10), c(String(l15), WW[3], l15 > 2 * (pt.late15 || 0) / np && l15 >= 5),
      c(String(d.ftdc || 0), WW[4], (d.ftdc || 0) >= 3), c(String(d.ncc || 0), WW[5], (d.ncc || 0) >= 3),
      cell(n1((pt.late || 0) / np), WW[6], { align: AlignmentType.CENTER, color: MUTED }), cell(n1((pt.late15 || 0) / np), WW[7], { align: AlignmentType.CENTER, color: MUTED }),
      cell(n1((pt.ftdc || 0) / np, 2), WW[8], { align: AlignmentType.CENTER, color: MUTED }), cell(n1((pt.ncc || 0) / np, 2), WW[9], { align: AlignmentType.CENTER, color: MUTED }),
      cell(String(w.n_das), WW[10], { align: AlignmentType.CENTER, color: MUTED }),
    ] }));
  }
  wrows.push(new TableRow({ children: [
    cell("Total", WW[0], { fill: GREY, bold: true }), cell(`${six.active} active weeks`, WW[1], { fill: GREY, bold: true }),
    cell(String(six.late || 0), WW[2], { fill: GREY, bold: true, align: AlignmentType.CENTER }), cell(String(six.late15 || 0), WW[3], { fill: GREY, bold: true, align: AlignmentType.CENTER }),
    cell(String(six.ftdc || 0), WW[4], { fill: GREY, bold: true, align: AlignmentType.CENTER }), cell(String(six.ncc || 0), WW[5], { fill: GREY, bold: true, align: AlignmentType.CENTER }),
    cell(n1(pfAvg("late")), WW[6], { fill: GREY, align: AlignmentType.CENTER, color: MUTED }), cell(n1(pfAvg("late15")), WW[7], { fill: GREY, align: AlignmentType.CENTER, color: MUTED }),
    cell(n1(pfAvg("ftdc"), 2), WW[8], { fill: GREY, align: AlignmentType.CENTER, color: MUTED }), cell(n1(pfAvg("ncc"), 2), WW[9], { fill: GREY, align: AlignmentType.CENTER, color: MUTED }),
    cell("avg/week", WW[10], { fill: GREY, align: AlignmentType.CENTER, color: MUTED }),
  ] }));
  out.push(table(WW, wrows));
  out.push(p([run("Colleague columns = average per active driver in that week (drivers with at least one Amazon-recorded defect). Red = more than twice the colleagues' average (and at least 10 late / 5 late >15 / 3 FTDC / 3 NCC).", { size: 15, color: MUTED })], { before: 80 }));
  out.push(new Paragraph({ children: [new PageBreak()] }));
  return out;
}

// ── portada / resumen ────────────────────────────────────────────────────────
const cover = [];
cover.push(new Paragraph({ heading: HeadingLevel.TITLE, children: [run("Individual delivery performance vs. station colleagues", { size: 36, bold: true })] }));
cover.push(p([run(`Amazon Fresh last-mile deliveries · station ${J.station} (Rome) · LSRL — Last Mile Solutions S.r.l.`, { size: 22, color: MUTED })], { after: 60 }));
cover.push(p([run(`Prepared ${fmtD(J.generated)} from Amazon Lighthouse (QuickSight) extracts. Delivery data through ${fmtD(J.order_level_range[1])} (Amazon publishes with a 2–3 day lag; Saturday 19/12 is not yet available).`, { size: 18, color: MUTED })], { after: 200 }));

cover.push(h2("Summary — the three requested indicators"));
const SW = [2300, 1700, 1700, 1700, 1700, 1700];
const srows = [hdrRow(["Driver / period", "Late >15 min — % of deliveries (colleagues)", "Late >15 min — orders (colleagues avg)", "Late any — orders (colleagues avg)", "Missed deliveries FTDC (colleagues avg)", "NCC — contact procedure (colleagues avg)"], SW)];
for (const t of Object.keys(J.names)) {
  srows.push(new TableRow({ children: [cell(J.names[t], SW[0], { fill: GREY, bold: true }), ...SW.slice(1).map((w) => cell("", w, { fill: GREY }))] }));
  for (const P of periods) {
    const c = P.drivers[t].counts, da = P.drivers[t].da, pk = P.peers, hasDen = !!P.denominator_from;
    const pctCell = hasDen ? `${pct(c.late15_in_denom, da.orders)} (${pct(pk.counts_total.late15_in_denom, pk.da_total.orders)})` : "n/a ¹";
    const red = (a, b, min) => a >= min && a > 2 * b;
    const cc = (v, w, isRed) => cell(v, w, { align: AlignmentType.CENTER, color: isRed ? RED : INK, bold: !!isRed });
    srows.push(new TableRow({ children: [
      cell(P.label === "W51" ? "Week 51" : P.label, SW[0]),
      cc(pctCell, SW[1], hasDen && c.late15_in_denom / da.orders > 2 * pk.counts_total.late15_in_denom / pk.da_total.orders),
      cc(`${c.late15 || 0} (${n1(pk.avg.late15 || 0)})`, SW[2], red(c.late15 || 0, pk.avg.late15 || 0, 5)),
      cc(`${c.late || 0} (${n1(pk.avg.late || 0)})`, SW[3], red(c.late || 0, pk.avg.late || 0, 10)),
      cc(`${c.ftdc || 0} (${n1(pk.avg.ftdc || 0, 2)})`, SW[4], red(c.ftdc || 0, pk.avg.ftdc || 0, 3)),
      cc(`${c.ncc || 0} (${n1(pk.avg.ncc || 0, 2)})`, SW[5], red(c.ncc || 0, pk.avg.ncc || 0, 3)),
    ] }));
  }
  const six = flowTot(t);
  const cc = (v, w, isRed) => cell(v, w, { align: AlignmentType.CENTER, color: isRed ? RED : INK, bold: !!isRed });
  srows.push(new TableRow({ children: [
    cell("Last 6 months (W27–W51), per active week", SW[0]),
    cc("n/a ¹", SW[1], false),
    cc(`${n1((six.late15 || 0) / six.active)} (${n1(pfAvg("late15"))})`, SW[2], (six.late15 || 0) / six.active > 2 * pfAvg("late15")),
    cc(`${n1((six.late || 0) / six.active)} (${n1(pfAvg("late"))})`, SW[3], (six.late || 0) / six.active > 2 * pfAvg("late")),
    cc(`${n1((six.ftdc || 0) / six.active, 2)} (${n1(pfAvg("ftdc"), 2)})`, SW[4], (six.ftdc || 0) / six.active > 2 * pfAvg("ftdc")),
    cc(`${n1((six.ncc || 0) / six.active, 2)} (${n1(pfAvg("ncc"), 2)})`, SW[5], (six.ncc || 0) / six.active > 2 * pfAvg("ncc")),
  ] }));
}
cover.push(table(SW, srows));
cover.push(p([run("Red = more than twice the colleagues' figure. Colleagues = all other drivers active at the station in the same period (W51: " + periods[0].n_peers + "; December: " + periods[1].n_peers + "; November: " + periods[2].n_peers + "; 6 months: " + peersFlow.daWeeks + " driver-weeks).", { size: 15, color: MUTED })], { before: 80, after: 200 }));

cover.push(h2("How to read the figures"));
cover.push(bullet([run("Late deliveries. ", { bold: true }), run("Orders delivered after the end of the customer's chosen delivery window. Amazon's scorecard metric counts those more than 15 minutes late ('Late >15 min'); the 'any delay' line also includes shorter delays. The percentage is the driver's late orders divided by the orders he delivered in the same days (Amazon DA-level summary).")]));
cover.push(bullet([run("Missed deliveries (FTDC). ", { bold: true }), run("Amazon's defect class for orders not delivered for reasons Amazon attributes to the DSP or driver (root causes such as 'OTR SDS Non Compliant', 'Order Not Picked Up (DSP)', 'Open Order'). Orders not delivered for customer-side reasons (customer unavailable, no safe location, road closures) are a different class and are not counted here.")]));
cover.push(bullet([run("Customer-contact procedure (NCC). ", { bold: true }), run("Orders the driver marked undeliverable without following the required contact procedure (customer call / support), Amazon root cause 'Not call compliant'.")]));
cover.push(bullet([run("Colleagues' average. ", { bold: true }), run("Same indicator for every other driver active at the station in the same period, averaged per driver (per driver-week for the 6-month view). Averages for November and the 6-month view count drivers with at least one Amazon-recorded defect in the period.")]));
cover.push(bullet([run("¹ Per-driver delivered-order counts ", { bold: true }), run(`exist in the Amazon extract only from ${fmtD(J.da_level_range[0])}; percentages are therefore given for Week 51 and for December (${fmtD(periods[1].denominator_from)}–${fmtD(periods[1].denominator_to)}). Earlier periods show order counts against the colleagues' average count, which is the same comparison without a denominator.`)]));
cover.push(bullet([run("² December counts ", { bold: true }), run(`cover ${fmtD(periods[1].from)}–${fmtD(periods[1].to)}; delivered orders, days worked and the percentage cover ${fmtD(periods[1].denominator_from)}–${fmtD(periods[1].denominator_to)} (the days for which Amazon's DA-level summary is available).`)]));
cover.push(bullet([run("Pickup Delay. ", { bold: true }), run("For most late deliveries at the station Amazon records the root cause 'Pickup Delay' — the route left the station after its planned departure, which makes every order on that route late. Amazon holds the DSP accountable for it; whether the late departure was caused by the driver's arrival time or by dispatch is not recorded in Lighthouse and should be checked against the clock-in records (Deputy) before it is relied on.")]));
cover.push(bullet([run("Consistency check. ", { bold: true }), run(`The order-level and DA-level Amazon extracts agree: ${J.consistency_check.order_level_late15} late >15 min orders at the station in both for ${fmtD(J.consistency_check.from)}–${fmtD(J.consistency_check.to)}.`)]));
cover.push(bullet([run("Names ", { bold: true }), run("are matched to Amazon transporter IDs from the HR roster; Amazon's data identifies drivers only by transporter ID.")]));
cover.push(new Paragraph({ children: [new PageBreak()] }));

// ── documento ────────────────────────────────────────────────────────────────
const body = [...cover];
for (const t of Object.keys(J.names)) body.push(...driverSection(t));
body.pop(); // último salto de página

const doc = new Document({
  creator: "LSRL — Ops quality", title: "Individual delivery performance vs. station colleagues — UIT4",
  styles: { default: { document: { run: { font: FONT, size: 20 } } },
    paragraphStyles: [
      { id: "Title", name: "Title", basedOn: "Normal", run: { font: FONT, size: 36, bold: true, color: INK }, paragraph: { spacing: { before: 0, after: 120 }, keepNext: true } },
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 28, bold: true, color: INK }, paragraph: { spacing: { before: 240, after: 80 }, keepNext: true, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true, run: { font: FONT, size: 24, bold: true, color: INK }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 1 } },
    ] },
  numbering: { config: [{ reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 240 } } } }] }] },
  sections: [{
    properties: { page: { margin: { top: 1000, bottom: 900, left: 900, right: 900 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER, children: [run("LSRL · Amazon Lighthouse extract · confidential — internal use · page ", { size: 15, color: MUTED }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 15, color: MUTED })] })] }) },
    children: body,
  }],
});
Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("written", OUT, buf.length); });
