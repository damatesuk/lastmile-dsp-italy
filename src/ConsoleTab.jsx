// Pestañas «DSP Console» (DIT8 · AMZL): scorecard nativo semanal, métricas diarias, libro de facturas y horas planificadas.
// Fuente: Supabase (esquema dsp) con la sesión del usuario → RLS decide qué ve cada rol. Nada de esto vive en el bundle estático.
import React, { useEffect, useMemo, useState } from "react";
import { BarChart, Bar, LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts";
import { fetchScorecards, fetchDaWeek, fetchMetricsWeekly, fetchMetricsDaily, fetchQualityDays, fetchRtsPackages, fetchDaWeekRows, fetchDaDayRows, fetchReports, signedReportUrl, fetchRtsDays, fetchPerfRows, fetchStationWeeks, fetchStationDays, fetchInvoices, fetchInvoiceLines, fetchInvoiceDocument, fetchHours, fetchBillableBlocks, fetchWorksheetStatus, fetchLastRun, weekStartIso, weekEndIso, roleAllows } from "./supabase";

const CT = {
  en: { station: "Station", finance: "Finance", hours: "Hours", week: "Weekly", day: "Daily", source: "Amazon DSP Console · logistics.amazon.it", loading: "loading…", error: "could not load", none: "no rows in the selected range",
    scorecard: "Station scorecard", published: "published", missing: "not published by Amazon", pending: "pending", overall: "Overall", tier: "tier", dcr: "DCR", dnr: "DNR DPMO", pod: "POD", cc: "Contact compliance", cdf: "CDF DPMO", dsc: "DSC DPMO", dvic: "DVIC", vsa: "VSA", delivered: "Delivered", dispatched: "Dispatched", routes: "Routes", rts: "RTS", rtsPct: "RTS %", scheduled: "scheduled", completed: "completed",
    freshness: "Last import", retrieved: "retrieved", amazonUpdated: "Amazon last updated", noScorecard: "No scorecard published for this week yet — Amazon publishes the weekly scorecard a few days after the week closes.", dnrNote: "DIT8 DNR is Amazon's AMZL DNR DPMO (per million); it is not the Lighthouse DNR % used for the SSD stations and the two are not compared.",
    dailyTitle: "Delivered per day", dnrTitle: "DNR DPMO per day", date: "Date", weekCol: "Week", status: "Status", ledger: "Invoice ledger", invoiceWeek: "Inv. week", period: "Service period", invoiceDate: "Invoice date", amount: "Amount", paid: "Paid on", expected: "Expected", disputeDue: "Dispute by", total: "Total", byTab: "By status", lines: "lines", summaryLines: "Invoice lines (summary)", detailLines: "Daily detail", qty: "Qty", unit: "Unit", net: "Net", tax: "VAT", noLines: "no parsed lines (PDF not fetched or not parsable)", recon: "PDF check", pdfTotal: "PDF total", consoleAmount: "Console amount", diff: "Difference", noPdf: "PDF not fetched",
    hoursTitle: "Planned block hours (worksheets)", hoursNote: "Planned block hours = sum of planned route durations on the worksheets, by worksheet status. Not approved hours: Amazon's approval and payment exclusion are separate facts (see «Escluso?» in the weekly report); no hours are inferred from invoice values.", plannedH: "Planned h", notSuppH: "Planned h (not suppressed)", clockedH: "Clocked h", suppressed: "suppressed", wsStatus: "Worksheet status", submitted: "submitted", completedWs: "completed", disputed: "disputed", unverified: "unverified",
    billableTitle: "Billable blocks per day (worksheets)", billableNote: "Validated against the W49 invoice: the invoiced quantity per block type equals the number of SUBMITTED, non-suppressed work orders of that service type and duration on the day, and the fuel allowance quantity equals their reimbursable km. Amounts are never derived here.", svcType: "Service type", block: "Block", billable: "Billable", km: "Reimb. km", shipPlanned: "Planned shipm.", wsCheck: "Worksheets", wsMatch: "match", wsMismatch: "differs", wsNa: "n/a", routesHdr: "Routes (metrics)", wsDone: "Work summary done / open", rulesNote: "Worksheets column — validated against the W49/W50 invoices: block quantities = non-suppressed work orders of that type and duration; fuel = their reimbursable km; AMZL Late Cancel = the day's work-summary late cancels (Σ = day total); DSP Bonus Coverage = the day's completed routes (Σ). Anything else shows n/a.", overview: "Overview (Amazon)", ovTitle: "Performance summary", standing: "Overall standing", finalTier: "final tier", safetyCat: "Safety & compliance", qualityCat: "Quality", teamCat: "Team", score: "score", lor: "Lost on road (LoR) DPMO", dscLong: "Delivery success conditions (DSC) DPMO", podLong: "Photo on delivery (POD)", ccLong: "Contact compliance (CC)", cdfLong: "Customer delivery feedback (CDF)", cdfDpmoLong: "CDF DPMO", dcrLong: "Delivery completion rate (DCR)", dnrLong: "Delivered not received (DNR) DPMO", dvicLong: "DVIC compliance", vsaLong: "VSA compliance", wow: "Week by week", drivers: "Drivers", driver: "Driver", ce: "CE", prevWeek: "previous week", nextWeek: "next week", vsPrev: "vs previous week", driversRestricted: "Driver-level rows are visible to ops and admin roles only.", noWeeks: "no scorecard weeks in the selected range", quality: "Quality (Amazon)", qTitle: "Quality", qSummary: "Metric summary", qDeepDive: "Metric charts", ced: "Customer escalation defect (CED) DPMO", qOverview: "Overview", qDcr: "Delivery completion rate", qDnr: "Delivered not received", qPod: "Photo on delivery", qCc: "Contact compliance", dailyOf: "daily, week", rtsReasons: "Return-to-station reasons", reason: "Reason", rtsAll: "RTS (all)", rtsCtrl: "RTS controllable", rtsExempt: "RTS exempted", rescued: "Rescued", transferredOut: "Transferred out", bc: "Business closed", cu: "Customer unavailable", anf: "Address not found", nsl: "No secure location", inacc: "Inaccessible location", oodt: "Out of drive time", damaged: "Damaged", otp: "OTP not available", dog: "Unsafe (dog)", locker: "Locker issue", weather: "Bad weather", resched: "Rescheduled by customer", objMissing: "Object missing", otherR: "Other", contacts: "Contacts", contactOpp: "Contact opportunities", contactMiss: "Contact misses", podSuccess: "POD success", podOpp: "POD opportunities", podBypass: "POD bypass", podRate: "POD rate", dcDpmo: "DC DPMO", delSuccess: "Delivery success", noData: "no rows for this week yet (collected daily after the week's first sync)", delivery: "Delivery (Amazon)", dTitle: "Delivery overview", metric: "Metric", gRoutes: "Routes", gPackages: "Packages", gDnr: "DNR", gRts: "Return to station", gPod: "Photo on delivery", mCompleted: "Completed routes", mNextDay: "Next-day routes", mDispatched: "Dispatched packages", mDelivered: "Delivered packages", mDelSuccess: "Delivery success %", mDelSuccessDsp: "Delivery success % (DSP)", mFirstDay: "First-day delivery success %", mAttempt: "Delivery attempts", mAttemptPct: "Delivery attempt %", mDnrDpmo: "DNR DPMO", mDnr: "DNR packages", mSph: "Shipments per on-zone hour", mRtsDpmo: "RTS DPMO", mRtsAll: "RTS packages", mRtsAllPct: "RTS %", mRescued: "Rescued packages", mUta: "RTS unable to access", mCu: "RTS customer unavailable", mUtl: "RTS unable to locate", mNsl: "RTS no secure location", mOodt: "RTS out of drive time", mBc: "RTS business closed", mOther: "RTS other", mNotOnVan: "Packages not on van", mPodOpp: "POD opportunities", mPodSuccess: "POD success", mPodRate: "POD success rate", weekTotal: "Week", merchant: "Merchant unavailable", accessCode: "Missing/incorrect access code", noLocker: "No locker available", lockerInelig: "Locker ineligible", lockerSpace: "Locker space insufficient", ageVerif: "Age verification failed", noCode: "No RTS code selected", pkgs: "RTS packages", impacting: "Impacting DCR", exempted: "Exempted", coaching: "Coaching", rtsPkgsNote: "One row per returned package (Amazon deep-dive); grouped by driver, reasons sorted by volume.", scopeStation: "Station", scopeCompany: "Company (all stations)", companyNote: "Company totals are Amazon's station=ALL view of LSRL: every station of the DSP, not only the monitored ones.", daPage: "Drivers (Amazon)", daTitle: "Delivery associates", search: "Search driver", reportsPage: "Reports (Amazon)", rTitle: "Supplementary reports", rName: "Report", rCreated: "Created", rSize: "Size", rDownload: "Download", rNotStored: "not stored", rSource: "Source", rNone: "no reports in the selected range (collected weekly by the daily job)", rtsDpmo: "RTS DPMO", delSuccessNote: "Amazon's daily driver table shows DCR; the daily dataset carries delivery success, shown here as such (weekly DCR comes from the quality table).", tabs: { AZ: "Pending DSP action", REV: "Under review", PR: "Ready for payment", CO: "Completed" }, noAccess: "Your role does not have access to this view." },
  it: { station: "Stazione", finance: "Finanza", hours: "Ore", week: "Settimanale", day: "Giornaliero", source: "Amazon DSP Console · logistics.amazon.it", loading: "caricamento…", error: "impossibile caricare", none: "nessuna riga nell'intervallo selezionato",
    scorecard: "Scorecard di stazione", published: "pubblicato", missing: "non pubblicato da Amazon", pending: "in attesa", overall: "Complessivo", tier: "livello", dcr: "DCR", dnr: "DNR DPMO", pod: "POD", cc: "Contact compliance", cdf: "CDF DPMO", dsc: "DSC DPMO", dvic: "DVIC", vsa: "VSA", delivered: "Consegnati", dispatched: "Spediti", routes: "Percorsi", rts: "RTS", rtsPct: "RTS %", scheduled: "pianificati", completed: "completati",
    freshness: "Ultimo import", retrieved: "scaricato", amazonUpdated: "Ultimo aggiornamento Amazon", noScorecard: "Scorecard non ancora pubblicata per questa settimana — Amazon la pubblica alcuni giorni dopo la chiusura della settimana.", dnrNote: "Il DNR di DIT8 è il DNR DPMO AMZL di Amazon (per milione); non è il DNR % Lighthouse delle stazioni SSD e i due non vengono confrontati.",
    dailyTitle: "Consegnati per giorno", dnrTitle: "DNR DPMO per giorno", date: "Data", weekCol: "Settimana", status: "Stato", ledger: "Registro fatture", invoiceWeek: "Sett. fatt.", period: "Periodo di servizio", invoiceDate: "Data fattura", amount: "Importo", paid: "Pagata il", expected: "Prevista", disputeDue: "Contestare entro", total: "Totale", byTab: "Per stato", lines: "righe", summaryLines: "Righe fattura (riepilogo)", detailLines: "Dettaglio giornaliero", qty: "Q.tà", unit: "Unitario", net: "Netto", tax: "IVA", noLines: "nessuna riga estratta (PDF non scaricato o non leggibile)", recon: "Controllo PDF", pdfTotal: "Totale PDF", consoleAmount: "Importo console", diff: "Differenza", noPdf: "PDF non scaricato",
    hoursTitle: "Ore di blocco pianificate (fogli di lavoro)", hoursNote: "Ore pianificate = somma delle durate pianificate dei percorsi nei fogli di lavoro, per stato del foglio. Non sono ore approvate: approvazione ed esclusione dal pagamento sono fatti separati (vedi «Escluso?» nel report settimanale); nessuna ora viene dedotta dagli importi fatturati.", plannedH: "Ore pian.", notSuppH: "Ore pian. (non soppresse)", clockedH: "Ore timbrate", suppressed: "soppressi", wsStatus: "Stato fogli di lavoro", submitted: "inviati", completedWs: "completati", disputed: "contestati", unverified: "non verificati",
    billableTitle: "Blocchi fatturabili per giorno (fogli di lavoro)", billableNote: "Validato con la fattura W49: la quantità fatturata per tipo di blocco è il numero di ordini di lavoro SUBMITTED non soppressi di quel tipo di servizio e durata nel giorno; la quantità del carburante è la somma dei km rimborsabili. Nessun importo viene calcolato qui.", svcType: "Tipo di servizio", block: "Blocco", billable: "Fatturabili", km: "Km rimb.", shipPlanned: "Spediz. pianif.", wsCheck: "Fogli di lavoro", wsMatch: "coincide", wsMismatch: "differisce", wsNa: "n/d", routesHdr: "Percorsi (metriche)", wsDone: "Riepilogo lavoro completati / aperti", rulesNote: "Colonna Fogli di lavoro — validata con le fatture W49/W50: quantità dei blocchi = ordini di lavoro non soppressi di quel tipo e durata; carburante = i loro km rimborsabili; AMZL Late Cancel = late cancel del riepilogo giornaliero (Σ = totale del giorno); DSP Bonus Coverage = percorsi completati del giorno (Σ). Il resto mostra n/d.", overview: "Riepilogo (Amazon)", ovTitle: "Riepilogo delle performance", standing: "Posizionamento complessivo", finalTier: "livello finale", safetyCat: "Sicurezza e conformità", qualityCat: "Qualità", teamCat: "Team", score: "punteggio", lor: "Smarriti su strada (LoR) DPMO", dscLong: "Condizioni di consegna riuscita (DSC) DPMO", podLong: "Foto alla consegna (POD)", ccLong: "Conformità dei contatti (CC)", cdfLong: "Feedback del cliente sulla consegna (CDF)", cdfDpmoLong: "CDF DPMO", dcrLong: "Tasso di completamento delle consegne (DCR)", dnrLong: "Consegnato non ricevuto (DNR) DPMO", dvicLong: "Conformità DVIC", vsaLong: "Conformità VSA", wow: "Settimana per settimana", drivers: "Autisti", driver: "Autista", ce: "CE", prevWeek: "settimana precedente", nextWeek: "settimana successiva", vsPrev: "vs settimana precedente", driversRestricted: "Le righe per autista sono visibili solo ai ruoli ops e admin.", noWeeks: "nessuna settimana con scorecard nell'intervallo selezionato", quality: "Qualità (Amazon)", qTitle: "Qualità", qSummary: "Riepilogo delle metriche", qDeepDive: "Grafici delle metriche", ced: "Difetto di escalation del cliente (CED) DPMO", qOverview: "Panoramica", qDcr: "Tasso di completamento delle consegne", qDnr: "Consegnato non ricevuto", qPod: "Foto alla consegna", qCc: "Conformità dei contatti", dailyOf: "giornaliero, settimana", rtsReasons: "Motivi di rientro in stazione", reason: "Motivo", rtsAll: "RTS (tutti)", rtsCtrl: "RTS controllabili", rtsExempt: "RTS esenti", rescued: "Recuperati", transferredOut: "Trasferiti", bc: "Attività chiusa", cu: "Cliente non disponibile", anf: "Indirizzo non trovato", nsl: "Nessun luogo sicuro", inacc: "Luogo inaccessibile", oodt: "Fuori tempo di guida", damaged: "Danneggiato", otp: "OTP non disponibile", dog: "Non sicuro (cane)", locker: "Problema locker", weather: "Maltempo", resched: "Riprogrammato dal cliente", objMissing: "Oggetto mancante", otherR: "Altro", contacts: "Contatti", contactOpp: "Opportunità di contatto", contactMiss: "Contatti mancati", podSuccess: "POD riuscite", podOpp: "Opportunità POD", podBypass: "POD bypass", podRate: "Tasso POD", dcDpmo: "DC DPMO", delSuccess: "Consegne riuscite", noData: "nessuna riga per questa settimana (si raccoglie ogni giorno dopo il primo sync della settimana)", delivery: "Consegne (Amazon)", dTitle: "Panoramica delle consegne", metric: "Metrica", gRoutes: "Percorsi", gPackages: "Pacchi", gDnr: "DNR", gRts: "Rientro in stazione", gPod: "Foto alla consegna", mCompleted: "Percorsi completati", mNextDay: "Percorsi del giorno dopo", mDispatched: "Pacchi spediti", mDelivered: "Pacchi consegnati", mDelSuccess: "Consegne riuscite %", mDelSuccessDsp: "Consegne riuscite % (DSP)", mFirstDay: "Consegne riuscite al primo giorno %", mAttempt: "Tentativi di consegna", mAttemptPct: "Tentativi di consegna %", mDnrDpmo: "DNR DPMO", mDnr: "Pacchi DNR", mSph: "Spedizioni per ora in zona", mRtsDpmo: "RTS DPMO", mRtsAll: "Pacchi RTS", mRtsAllPct: "RTS %", mRescued: "Pacchi recuperati", mUta: "RTS accesso impossibile", mCu: "RTS cliente non disponibile", mUtl: "RTS impossibile localizzare", mNsl: "RTS nessun luogo sicuro", mOodt: "RTS fuori tempo di guida", mBc: "RTS attività chiusa", mOther: "RTS altro", mNotOnVan: "Pacchi non sul furgone", mPodOpp: "Opportunità POD", mPodSuccess: "POD riuscite", mPodRate: "Tasso POD", weekTotal: "Settimana", merchant: "Esercente non disponibile", accessCode: "Codice di accesso mancante/errato", noLocker: "Nessun locker disponibile", lockerInelig: "Locker non idoneo", lockerSpace: "Spazio locker insufficiente", ageVerif: "Verifica età fallita", noCode: "Nessun codice RTS selezionato", pkgs: "Pacchi RTS", impacting: "Impatto su DCR", exempted: "Esenti", coaching: "Coaching", rtsPkgsNote: "Una riga per pacco rientrato (deep-dive Amazon); raggruppato per autista, motivi ordinati per volume.", scopeStation: "Stazione", scopeCompany: "Azienda (tutte le stazioni)", companyNote: "I totali aziendali sono la vista station=ALL di Amazon per LSRL: tutte le stazioni del DSP, non solo quelle monitorate.", daPage: "Autisti (Amazon)", daTitle: "Addetti alla consegna", search: "Cerca autista", reportsPage: "Report (Amazon)", rTitle: "Report supplementari", rName: "Report", rCreated: "Creato", rSize: "Dimensione", rDownload: "Scarica", rNotStored: "non archiviato", rSource: "Origine", rNone: "nessun report nell'intervallo selezionato (raccolti ogni settimana dal job giornaliero)", rtsDpmo: "RTS DPMO", delSuccessNote: "La tabella giornaliera di Amazon mostra il DCR; il dataset giornaliero contiene il tasso di consegne riuscite, mostrato come tale (il DCR settimanale viene dalla tabella qualità).", tabs: { AZ: "Azione in sospeso", REV: "In fase di revisione", PR: "Pronto per il pagamento", CO: "Completato" }, noAccess: "Il tuo ruolo non ha accesso a questa vista." },
  es: { station: "Estación", finance: "Finanzas", hours: "Horas", week: "Semanal", day: "Diario", source: "Amazon DSP Console · logistics.amazon.it", loading: "cargando…", error: "no se pudo cargar", none: "sin filas en el rango seleccionado",
    scorecard: "Scorecard de estación", published: "publicado", missing: "no publicado por Amazon", pending: "pendiente", overall: "Global", tier: "nivel", dcr: "DCR", dnr: "DNR DPMO", pod: "POD", cc: "Contact compliance", cdf: "CDF DPMO", dsc: "DSC DPMO", dvic: "DVIC", vsa: "VSA", delivered: "Entregados", dispatched: "Despachados", routes: "Rutas", rts: "RTS", rtsPct: "RTS %", scheduled: "planificadas", completed: "completadas",
    freshness: "Última importación", retrieved: "descargado", amazonUpdated: "Última actualización Amazon", noScorecard: "Scorecard aún no publicado para esta semana — Amazon lo publica unos días después del cierre de la semana.", dnrNote: "El DNR de DIT8 es el DNR DPMO AMZL de Amazon (por millón); no es el DNR % de Lighthouse de las estaciones SSD y no se comparan.",
    dailyTitle: "Entregados por día", dnrTitle: "DNR DPMO por día", date: "Fecha", weekCol: "Semana", status: "Estado", ledger: "Libro de facturas", invoiceWeek: "Sem. fact.", period: "Periodo de servicio", invoiceDate: "Fecha factura", amount: "Importe", paid: "Pagada el", expected: "Prevista", disputeDue: "Disputar antes de", total: "Total", byTab: "Por estado", lines: "líneas", summaryLines: "Líneas de factura (resumen)", detailLines: "Detalle diario", qty: "Cant.", unit: "Unitario", net: "Neto", tax: "IVA", noLines: "sin líneas extraídas (PDF no descargado o no legible)", recon: "Comprobación PDF", pdfTotal: "Total PDF", consoleAmount: "Importe consola", diff: "Diferencia", noPdf: "PDF no descargado",
    hoursTitle: "Horas de bloque planificadas (hojas de trabajo)", hoursNote: "Horas planificadas = suma de las duraciones planificadas de las rutas en las hojas de trabajo, por estado de la hoja. No son horas aprobadas: la aprobación y la exclusión del pago son hechos separados (ver «Escluso?» en el informe semanal); no se deducen horas de los importes facturados.", plannedH: "H plan.", notSuppH: "H plan. (no suprimidas)", clockedH: "H fichadas", suppressed: "suprimidas", wsStatus: "Estado de hojas de trabajo", submitted: "enviadas", completedWs: "completadas", disputed: "disputadas", unverified: "sin verificar",
    billableTitle: "Bloques facturables por día (hojas de trabajo)", billableNote: "Validado con la factura W49: la cantidad facturada por tipo de bloque es el nº de órdenes de trabajo SUBMITTED no suprimidas de ese tipo de servicio y duración en el día; la cantidad de combustible es la suma de km reembolsables. Aquí no se calcula ningún importe.", svcType: "Tipo de servicio", block: "Bloque", billable: "Facturables", km: "Km reemb.", shipPlanned: "Envíos planif.", wsCheck: "Hojas de trabajo", wsMatch: "coincide", wsMismatch: "difiere", wsNa: "n/d", routesHdr: "Rutas (métricas)", wsDone: "Resumen de trabajo hechas / abiertas", rulesNote: "Columna Hojas de trabajo — validada con las facturas W49/W50: cantidad de bloques = órdenes de trabajo no suprimidas de ese tipo y duración; combustible = sus km reembolsables; AMZL Late Cancel = cancelaciones tardías del resumen diario (Σ = total del día); DSP Bonus Coverage = rutas completadas del día (Σ). El resto muestra n/d.", overview: "Resumen (Amazon)", ovTitle: "Resumen de rendimiento", standing: "Posición global", finalTier: "nivel final", safetyCat: "Seguridad y cumplimiento", qualityCat: "Calidad", teamCat: "Equipo", score: "puntuación", lor: "Perdidos en ruta (LoR) DPMO", dscLong: "Condiciones de entrega correcta (DSC) DPMO", podLong: "Foto en la entrega (POD)", ccLong: "Cumplimiento de contacto (CC)", cdfLong: "Feedback del cliente sobre la entrega (CDF)", cdfDpmoLong: "CDF DPMO", dcrLong: "Tasa de finalización de entregas (DCR)", dnrLong: "Entregado no recibido (DNR) DPMO", dvicLong: "Cumplimiento DVIC", vsaLong: "Cumplimiento VSA", wow: "Semana a semana", drivers: "Conductores", driver: "Conductor", ce: "CE", prevWeek: "semana anterior", nextWeek: "semana siguiente", vsPrev: "vs semana anterior", driversRestricted: "Las filas por conductor sólo las ven los roles ops y admin.", noWeeks: "sin semanas con scorecard en el rango seleccionado", quality: "Calidad (Amazon)", qTitle: "Calidad", qSummary: "Resumen de métricas", qDeepDive: "Gráficos de métricas", ced: "Defecto de escalación del cliente (CED) DPMO", qOverview: "Panorámica", qDcr: "Tasa de finalización de entregas", qDnr: "Entregado no recibido", qPod: "Foto en la entrega", qCc: "Cumplimiento de contacto", dailyOf: "diario, semana", rtsReasons: "Motivos de devolución a estación", reason: "Motivo", rtsAll: "RTS (todos)", rtsCtrl: "RTS controlables", rtsExempt: "RTS exentos", rescued: "Rescatados", transferredOut: "Transferidos", bc: "Negocio cerrado", cu: "Cliente no disponible", anf: "Dirección no encontrada", nsl: "Sin lugar seguro", inacc: "Lugar inaccesible", oodt: "Fuera de tiempo de conducción", damaged: "Dañado", otp: "OTP no disponible", dog: "Inseguro (perro)", locker: "Problema de taquilla", weather: "Mal tiempo", resched: "Reprogramado por el cliente", objMissing: "Objeto ausente", otherR: "Otros", contacts: "Contactos", contactOpp: "Oportunidades de contacto", contactMiss: "Contactos fallidos", podSuccess: "POD correctas", podOpp: "Oportunidades POD", podBypass: "POD omitidas", podRate: "Tasa POD", dcDpmo: "DC DPMO", delSuccess: "Entregas correctas", noData: "sin filas para esta semana (se recogen a diario tras el primer sync de la semana)", delivery: "Entregas (Amazon)", dTitle: "Panorámica de entregas", metric: "Métrica", gRoutes: "Rutas", gPackages: "Paquetes", gDnr: "DNR", gRts: "Devolución a estación", gPod: "Foto en la entrega", mCompleted: "Rutas completadas", mNextDay: "Rutas del día siguiente", mDispatched: "Paquetes despachados", mDelivered: "Paquetes entregados", mDelSuccess: "Entregas correctas %", mDelSuccessDsp: "Entregas correctas % (DSP)", mFirstDay: "Entregas correctas el primer día %", mAttempt: "Intentos de entrega", mAttemptPct: "Intentos de entrega %", mDnrDpmo: "DNR DPMO", mDnr: "Paquetes DNR", mSph: "Envíos por hora en zona", mRtsDpmo: "RTS DPMO", mRtsAll: "Paquetes RTS", mRtsAllPct: "RTS %", mRescued: "Paquetes rescatados", mUta: "RTS sin acceso", mCu: "RTS cliente no disponible", mUtl: "RTS no localizable", mNsl: "RTS sin lugar seguro", mOodt: "RTS fuera de tiempo de conducción", mBc: "RTS negocio cerrado", mOther: "RTS otros", mNotOnVan: "Paquetes no en furgoneta", mPodOpp: "Oportunidades POD", mPodSuccess: "POD correctas", mPodRate: "Tasa POD", weekTotal: "Semana", merchant: "Comercio no disponible", accessCode: "Código de acceso ausente/incorrecto", noLocker: "Sin taquilla disponible", lockerInelig: "Taquilla no elegible", lockerSpace: "Espacio de taquilla insuficiente", ageVerif: "Verificación de edad fallida", noCode: "Sin código RTS seleccionado", pkgs: "Paquetes RTS", impacting: "Impacta el DCR", exempted: "Exentos", coaching: "Coaching", rtsPkgsNote: "Una fila por paquete devuelto (deep-dive de Amazon); agrupado por conductor, motivos ordenados por volumen.", scopeStation: "Estación", scopeCompany: "Empresa (todas las estaciones)", companyNote: "Los totales de empresa son la vista station=ALL de Amazon para LSRL: todas las estaciones del DSP, no sólo las monitorizadas.", daPage: "Conductores (Amazon)", daTitle: "Repartidores", search: "Buscar conductor", reportsPage: "Informes (Amazon)", rTitle: "Informes suplementarios", rName: "Informe", rCreated: "Creado", rSize: "Tamaño", rDownload: "Descargar", rNotStored: "no archivado", rSource: "Origen", rNone: "sin informes en el rango seleccionado (se recogen cada semana con el trabajo diario)", rtsDpmo: "RTS DPMO", delSuccessNote: "La tabla diaria de Amazon muestra el DCR; el conjunto diario trae el éxito de entrega, que se muestra como tal (el DCR semanal viene de la tabla de calidad).", tabs: { AZ: "Acción pendiente", REV: "En revisión", PR: "Lista para pago", CO: "Completada" }, noAccess: "Tu rol no tiene acceso a esta vista." },
};
const TAB_CODE = { "AZIONE IN SOSPESO": "AZ", "IN FASE DI REVISIONE": "REV", "PRONTO PER IL PAGAMENTO": "PR", "COMPLETATO": "CO" };
const TIER = { FANTASTIC: ["#1d4ed8", "#dbeafe"], GREAT: ["#15803d", "#dcfce7"], FAIR: ["#b45309", "#fef3c7"], POOR: ["#b91c1c", "#fee2e2"] };
const tierKey = t => (t || "").toString().toUpperCase();
const F = "Arial, Helvetica, sans-serif";
const LOC = { en: "en-GB", it: "it-IT", es: "es-ES" };

const dmy = iso => iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "—";
const num = (v, lang, d = 0) => v == null ? "—" : Number(v).toLocaleString(LOC[lang] || "en-GB", { minimumFractionDigits: d, maximumFractionDigits: d });
const pct = (v, lang, d = 2) => v == null ? "—" : `${(Number(v) * 100).toLocaleString(LOC[lang] || "en-GB", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const eur = (v, lang, cur = "EUR") => v == null ? "—" : `${cur === "EUR" ? "€" : cur + " "}${Number(v).toLocaleString(LOC[lang] || "en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const when = (iso, lang) => iso ? new Date(iso).toLocaleString(LOC[lang] || "en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Europe/Rome" }) + " (Rome)" : "—";

const card = { background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 10, padding: 16 };
const h3 = { fontSize: 11, fontWeight: 700, color: "#111827", letterSpacing: 1, textTransform: "uppercase", margin: "0 0 10px", fontFamily: F };
const note = { fontSize: 10, color: "#6b7280", fontFamily: F, lineHeight: 1.5 };
const th = { textAlign: "right", fontSize: 9, color: "#6b7280", letterSpacing: 1, textTransform: "uppercase", padding: "6px 8px", borderBottom: "1px solid #e5e7eb", whiteSpace: "nowrap", fontFamily: F };
const td = { textAlign: "right", fontSize: 11, color: "#111827", padding: "6px 8px", borderBottom: "1px solid #f3f4f6", fontFamily: F, whiteSpace: "nowrap", fontVariantNumeric: "tabular-nums" };
const left = { textAlign: "left" };

function Badge({ tier, label }) {
  const [fg, bg] = TIER[tierKey(tier)] || ["#4b5563", "#f3f4f6"];
  return <span style={{ display: "inline-block", fontSize: 9, fontWeight: 700, color: fg, background: bg, borderRadius: 4, padding: "2px 6px", letterSpacing: 0.5, fontFamily: F }}>{label || tier || "—"}</span>;
}
function Avail({ a, c }) {
  const m = { published: ["#15803d", "#dcfce7", c.published], missing: ["#b45309", "#fef3c7", c.missing], pending: ["#4b5563", "#f3f4f6", c.pending] }[a] || ["#4b5563", "#f3f4f6", a];
  return <span style={{ fontSize: 9, fontWeight: 700, color: m[0], background: m[1], borderRadius: 4, padding: "2px 6px", fontFamily: F }}>{m[2]}</span>;
}
function Tile({ label, value, sub, tier, kpi }) {
  const fg = TIER[tierKey(tier)]?.[0] || "#111827";
  return (
    <div data-kpi={kpi} style={{ ...card, padding: "12px 14px", minWidth: 0 }}>
      <div style={{ fontSize: 8, color: "#6b7280", letterSpacing: 1.5, textTransform: "uppercase", fontFamily: F, marginBottom: 4 }}>{label}</div>
      <div style={{ fontSize: 20, fontWeight: 800, color: fg, fontFamily: F, lineHeight: 1.1 }}>{value}</div>
      <div style={{ marginTop: 4, display: "flex", gap: 6, alignItems: "center", fontSize: 9, color: "#6b7280", fontFamily: F }}>{tier && <Badge tier={tier} />}{sub}</div>
    </div>
  );
}
function useLoad(fn, deps) {
  const [st, setSt] = useState({ state: "loading", data: null, error: null });
  useEffect(() => {
    let alive = true;
    setSt(s => ({ ...s, state: "loading" }));
    Promise.resolve().then(fn).then(d => alive && setSt({ state: "ready", data: d, error: null })).catch(e => alive && setSt({ state: "error", data: null, error: e.message }));
    return () => { alive = false; };
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps
  return st;
}
const Status = ({ st, c }) => st.state === "loading" ? <div style={note}>{c.loading}</div> : st.state === "error" ? <div style={{ ...note, color: "#b91c1c" }}>{c.error}: {st.error}</div> : null;

// ── Estación: scorecard semanal + diario ──
function StationView({ station, rangeFrom, rangeTo, lang, c, isMobile }) {
  const [grain, setGrain] = useState("week");
  const fromIso = weekStartIso(rangeFrom), toIso = weekEndIso(rangeTo);
  const weeks = useLoad(() => fetchStationWeeks(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const days = useLoad(() => fetchStationDays(station, fromIso, toIso), [station, fromIso, toIso]);
  const run = useLoad(fetchLastRun, [station]);
  const [focus, setFocus] = useState(null);
  const wk = useMemo(() => {
    const rows = weeks.data || [];
    const pub = rows.filter(r => r.scorecard_availability === "published");
    return rows.find(r => r.year_week === focus) || pub[pub.length - 1] || rows[rows.length - 1] || null;
  }, [weeks.data, focus]);
  const retrieved = useMemo(() => [...(weeks.data || []), ...(days.data || [])].map(r => r.retrieved_at).filter(Boolean).sort().pop(), [weeks.data, days.data]);
  const dayRows = (days.data || []).map(d => ({ ...d, label: d.service_date.slice(8, 10) + "/" + d.service_date.slice(5, 7) }));
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <div role="group" style={{ display: "flex", gap: 2, background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
          {["week", "day"].map(g => <button key={g} className="dsp-pill" data-grain={g} aria-pressed={grain === g} onClick={() => setGrain(g)} style={{ background: grain === g ? "#e5e7eb" : "transparent", border: "none", color: "#111827", borderRadius: 4, padding: "4px 10px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F }}>{c[g]}</button>)}
        </div>
        <div data-kpi="console-freshness" style={{ ...note, marginLeft: "auto" }}>
          {c.freshness}: <b>{run.data ? `${when(run.data.finished_at || run.data.started_at, lang)} · ${run.data.command} · ${run.data.status}` : "—"}</b>{retrieved ? ` · ${c.retrieved} ${when(retrieved, lang)}` : ""}
        </div>
      </div>
      <Status st={weeks} c={c} />
      {grain === "week" && weeks.state === "ready" && (
        <>
          {wk && (
            <div style={{ ...card, marginBottom: 12 }}>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "baseline", marginBottom: 10 }}>
                <h3 style={{ ...h3, margin: 0 }}>{c.scorecard} · {station} · {wk.year_week}</h3>
                <span style={note}>{dmy(wk.starts_on)} – {dmy(wk.ends_on)}</span>
                <Avail a={wk.scorecard_availability} c={c} />
                {wk.scorecard_updated && <span style={note}>{c.amazonUpdated}: {when(wk.scorecard_updated, lang)}</span>}
              </div>
              {wk.scorecard_availability !== "published" ? <div style={note}>{c.noScorecard}</div> : (
                <div style={{ display: "grid", gridTemplateColumns: isMobile ? "repeat(2,1fr)" : "repeat(5,1fr)", gap: 8 }}>
                  <Tile kpi="sc-overall" label={c.overall} value={num(wk.overall_score, lang, 2)} tier={wk.overall_tier} />
                  <Tile kpi="sc-dcr" label={c.dcr} value={pct(wk.dcr, lang)} tier={wk.dcr_tier} />
                  <Tile kpi="sc-dnr" label={c.dnr} value={num(wk.sc_dnr_dpmo, lang)} tier={wk.dnr_dpmo_tier} />
                  <Tile kpi="sc-pod" label={c.pod} value={pct(wk.pod, lang)} tier={wk.pod_tier} />
                  <Tile kpi="sc-cc" label={c.cc} value={pct(wk.cc, lang)} tier={wk.cc_tier} />
                  <Tile kpi="sc-cdf" label={c.cdf} value={num(wk.cdf_dpmo, lang)} />
                  <Tile kpi="sc-dsc" label={c.dsc} value={num(wk.dsc_dpmo, lang)} />
                  <Tile kpi="sc-dvic" label={c.dvic} value={wk.dvic_compliance == null ? "—" : `${num(wk.dvic_compliance, lang, 2)}%`} />
                  <Tile kpi="sc-vsa" label={c.vsa} value={num(wk.vsa_score, lang)} />
                  <Tile kpi="sc-volume" label={`${c.delivered} / ${c.dispatched}`} value={`${num(wk.sc_delivered, lang)} / ${num(wk.sc_dispatched, lang)}`} />
                </div>
              )}
              <div style={{ ...note, marginTop: 10 }}>{c.dnrNote}</div>
            </div>
          )}
          <div style={{ ...card, overflowX: "auto" }}>
            <h3 style={h3}>{c.week} · {rangeFrom} → {rangeTo}</h3>
            {!weeks.data.length ? <div style={note}>{c.none}</div> : (
              <table data-kpi="console-weeks" style={{ borderCollapse: "collapse", width: "100%" }}>
                <thead><tr><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={{ ...th, ...left }}>{c.status}</th><th style={th}>{c.overall}</th><th style={th}>{c.dcr}</th><th style={th}>{c.dnr}</th><th style={th}>{c.pod}</th><th style={th}>{c.cc}</th><th style={th}>{c.cdf}</th><th style={th}>{c.dvic}</th><th style={th}>{c.delivered}</th><th style={th}>{c.dispatched}</th><th style={th}>{c.routes}</th><th style={th}>{c.rtsPct}</th></tr></thead>
                <tbody>{weeks.data.map(r => (
                  <tr key={r.year_week} data-week={r.year_week} onClick={() => setFocus(r.year_week)} style={{ cursor: "pointer", background: wk && wk.year_week === r.year_week ? "#fffbeb" : "transparent" }}>
                    <td style={{ ...td, ...left }}><b>{r.year_week}</b> <span style={note}>{dmy(r.starts_on)}</span></td>
                    <td style={{ ...td, ...left }}><Avail a={r.scorecard_availability} c={c} /></td>
                    <td style={td}>{r.overall_score == null ? "—" : <>{num(r.overall_score, lang, 2)} <Badge tier={r.overall_tier} /></>}</td>
                    <td style={td}>{pct(r.dcr, lang)}</td><td style={td}>{num(r.sc_dnr_dpmo, lang)}</td><td style={td}>{pct(r.pod, lang)}</td><td style={td}>{pct(r.cc, lang)}</td><td style={td}>{num(r.cdf_dpmo, lang)}</td>
                    <td style={td}>{r.dvic_compliance == null ? "—" : `${num(r.dvic_compliance, lang, 2)}%`}</td>
                    <td style={td}>{num(r.sc_delivered ?? r.delivered, lang)}</td><td style={td}>{num(r.sc_dispatched ?? r.dispatched, lang)}</td><td style={td}>{num(r.completed_routes, lang)}</td><td style={td}>{pct(r.rts_all_pct, lang)}</td>
                  </tr>))}</tbody>
              </table>
            )}
          </div>
        </>
      )}
      {grain === "day" && (
        <>
          <Status st={days} c={c} />
          {days.state === "ready" && (!dayRows.length ? <div style={{ ...card, ...note }}>{c.none}</div> : (
            <>
              <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "1fr 1fr", gap: 12, marginBottom: 12 }}>
                <div style={card}><h3 style={h3}>{c.dailyTitle}</h3>
                  <ResponsiveContainer width="100%" height={180}><BarChart data={dayRows} margin={{ top: 4, right: 8, left: -16, bottom: 0 }} barCategoryGap={2}>
                    <CartesianGrid vertical={false} stroke="#f3f4f6" /><XAxis dataKey="label" tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} /><YAxis tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} />
                    <Tooltip cursor={{ fill: "#f3f4f6" }} contentStyle={{ fontSize: 10, fontFamily: F }} formatter={(v, n) => [num(v, lang), n === "delivered" ? c.delivered : n]} labelFormatter={l => l} /><Bar dataKey="delivered" fill="#2563eb" radius={[4, 4, 0, 0]} maxBarSize={28} />
                  </BarChart></ResponsiveContainer></div>
                <div style={card}><h3 style={h3}>{c.dnrTitle}</h3>
                  <ResponsiveContainer width="100%" height={180}><LineChart data={dayRows} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                    <CartesianGrid vertical={false} stroke="#f3f4f6" /><XAxis dataKey="label" tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} /><YAxis tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ fontSize: 10, fontFamily: F }} formatter={v => [num(v, lang), c.dnr]} /><Line type="monotone" dataKey="dnr_dpmo" stroke="#d97706" strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} connectNulls={false} />
                  </LineChart></ResponsiveContainer></div>
              </div>
              <div style={{ ...card, overflowX: "auto" }}>
                <table data-kpi="console-days" style={{ borderCollapse: "collapse", width: "100%" }}>
                  <thead><tr><th style={{ ...th, ...left }}>{c.date}</th><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={th}>{c.dispatched}</th><th style={th}>{c.delivered}</th><th style={th}>DNR</th><th style={th}>{c.dnr}</th><th style={th}>{c.rts}</th><th style={th}>{c.rtsPct}</th><th style={th}>RTS DPMO</th><th style={th}>{c.routesHdr}</th><th style={th}>{c.wsDone}</th><th style={th}>{c.amazonUpdated}</th></tr></thead>
                  <tbody>{dayRows.map(d => (
                    <tr key={d.service_date} data-day={d.service_date}><td style={{ ...td, ...left }}>{dmy(d.service_date)}</td><td style={{ ...td, ...left }}>{d.year_week}</td>
                      <td style={td}>{num(d.dispatched, lang)}</td><td style={td}>{num(d.delivered, lang)}</td><td style={td}>{num(d.dnr, lang)}</td><td style={td}>{num(d.dnr_dpmo, lang)}</td><td style={td}>{num(d.rts_all, lang)}</td><td style={td}>{pct(d.rts_all_pct, lang)}</td><td style={td}>{num(d.rts_dpmo, lang)}</td>
                      <td style={td}>{num(d.completed_routes, lang)}</td><td style={td}>{d.routes_completed == null && d.routes_scheduled == null ? "—" : `${num(d.routes_completed, lang)} / ${num(d.routes_scheduled, lang)}`}</td><td style={td}>{when(d.metrics_updated, lang)}</td></tr>))}</tbody>
                </table>
              </div>
            </>
          ))}
        </>
      )}
    </>
  );
}

// ── Finanzas: libro de facturas (sólo finance/admin por RLS) ──
// Descripción de línea → tipo de servicio + duración del bloque («Sameday Parcel - Block of 3 Hours 30 Minutes» → Sameday Parcel, 210); el detalle trunca la descripción, se resuelve por precio unitario
function blockOf(desc) {
  if (!desc) return null;
  const m = /^(.*?)\s+-\s+Block(?:\s+of\s+(\d+)\s*Hours?(?:\s+(\d+)\s*Min)?)?/i.exec(desc);
  if (!m) return null;
  const mins = m[2] ? Number(m[2]) * 60 + (m[3] ? Number(m[3]) : 0) : null;
  return { type: m[1].trim(), minutes: mins };
}
function FinanceView({ station, lang, c }) {
  const inv = useLoad(() => fetchInvoices(station), [station]);
  const [open, setOpen] = useState(null);
  const openInv = (inv.data || []).find(r => r.batch_id === open);
  const pStart = openInv ? (openInv.service_period_start_v2 || openInv.service_period_start) : null, pEnd = openInv ? (openInv.service_period_end || openInv.service_period_end_v2) : null;
  const bb = useLoad(() => pStart ? fetchBillableBlocks(station, pStart, pEnd) : [], [open]);
  const days = useLoad(() => pStart ? fetchStationDays(station, pStart, pEnd) : [], [open]);
  // Cantidad según las fuentes operativas para una línea de detalle (reglas validadas con las facturas W49/W50 de DIT8):
  //   bloques  → nº de órdenes de trabajo no suprimidas del tipo de servicio + duración (el detalle trunca la descripción: se resuelve por precio unitario)
  //   FuelAllowance → Σ km reembolsables de esas órdenes
  //   AMZL Late Cancel → work summary amzl_late_cancel del día (total del día, puede venir en varias líneas de precio)
  //   DSP Bonus Coverage → rutas completadas del día (total del día, repartido por tipo de bloque)
  const wsQty = (line, allLines) => {
    const rows = (bb.data || []).filter(r => r.service_date === line.service_date);
    const day = (days.data || []).find(d => d.service_date === line.service_date);
    const desc = line.description || "";
    const sameKind = re => allLines.filter(l => l.section === "detail" && l.service_date === line.service_date && re.test(l.description || "")).reduce((s, l) => s + Number(l.quantity || 0), 0);
    if (/late cancel/i.test(desc)) return day && day.amzl_late_cancel != null ? { q: day.amzl_late_cancel, ok: Number(day.amzl_late_cancel) === sameKind(/late cancel/i), dayTotal: true } : null;
    if (/bonus coverage/i.test(desc)) return day && day.routes_completed != null ? { q: day.routes_completed, ok: Number(day.routes_completed) === sameKind(/bonus coverage/i), dayTotal: true } : null;
    if (!rows.length) return null;
    if (/fuel/i.test(desc)) { const q = rows.reduce((s, r) => s + Number(r.reimbursable_km_billable || 0), 0); return { q, ok: Number(line.quantity) === q }; }
    let b = blockOf(desc);
    if (!b || b.minutes == null) { const full = allLines.find(l => l.section === "summary" && Number(l.unit_price) === Number(line.unit_price) && blockOf(l.description)?.minutes != null); b = full ? blockOf(full.description) : b; }
    if (!b || b.minutes == null) return null;
    const hit = rows.filter(r => r.service_type_name === b.type && Number(r.planned_minutes) === b.minutes);
    if (!hit.length) return null;
    const q = hit.reduce((s, r) => s + Number(r.routes_billable || 0), 0);
    return { q, ok: Number(line.quantity) === q };
  };
  const lines = useLoad(() => open ? fetchInvoiceLines(open) : [], [open]);
  const doc = useLoad(() => open ? fetchInvoiceDocument(open) : null, [open]);
  const recon = useMemo(() => { try { return doc.data && doc.data.parse_note ? JSON.parse(doc.data.parse_note).reconciliation : null; } catch { return null; } }, [doc.data]);
  const rows = inv.data || [];
  const byTab = useMemo(() => { const m = {}; rows.forEach(r => { const k = TAB_CODE[r.workflow_tab] || r.workflow_tab; m[k] = (m[k] || 0) + Number(r.amount || 0); }); return m; }, [rows]);
  return (
    <>
      <Status st={inv} c={c} />
      {inv.state === "ready" && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 8, marginBottom: 12 }}>
            {["AZ", "REV", "PR", "CO"].map(k => <Tile key={k} kpi={`fin-${k}`} label={c.tabs[k]} value={eur(byTab[k] ?? 0, lang)} sub={`${rows.filter(r => (TAB_CODE[r.workflow_tab] || r.workflow_tab) === k).length} ${c.lines}`} />)}
            <Tile kpi="fin-total" label={c.total} value={eur(rows.reduce((s, r) => s + Number(r.amount || 0), 0), lang)} sub={`${rows.length} ${c.lines}`} />
          </div>
          <div style={{ ...card, overflowX: "auto" }}>
            <h3 style={h3}>{c.ledger} · {station}</h3>
            {!rows.length ? <div style={note}>{c.none}</div> : (
              <table data-kpi="console-invoices" style={{ borderCollapse: "collapse", width: "100%" }}>
                <thead><tr><th style={{ ...th, ...left }}>{c.invoiceWeek}</th><th style={{ ...th, ...left }}>{c.period}</th><th style={{ ...th, ...left }}>{c.invoiceDate}</th><th style={th}>{c.amount}</th><th style={{ ...th, ...left }}>{c.status}</th><th style={{ ...th, ...left }}>{c.paid}</th><th style={{ ...th, ...left }}>{c.expected}</th><th style={{ ...th, ...left }}>{c.disputeDue}</th><th style={{ ...th, ...left }}>{c.retrieved}</th></tr></thead>
                <tbody>{rows.map(r => (
                  <React.Fragment key={r.batch_id}>
                    <tr data-batch={r.batch_id} onClick={() => setOpen(open === r.batch_id ? null : r.batch_id)} style={{ cursor: "pointer", background: open === r.batch_id ? "#fffbeb" : "transparent" }}>
                      <td style={{ ...td, ...left }}><b>{r.invoice_week ? `W${r.invoice_week}` : "—"}</b></td>
                      <td style={{ ...td, ...left }}>{dmy(r.service_period_start_v2 || r.service_period_start)} – {dmy(r.service_period_end)}</td>
                      <td style={{ ...td, ...left }}>{dmy(r.invoice_date)}</td>
                      <td style={{ ...td, fontWeight: 700 }}>{eur(r.amount, lang, r.currency)}</td>
                      <td style={{ ...td, ...left }}><Badge tier={r.status === "PAID_V2" ? "GREAT" : r.status?.startsWith("PENDING") ? "FAIR" : undefined} label={c.tabs[TAB_CODE[r.workflow_tab]] || r.workflow_tab} /> <span style={note}>{r.status}</span></td>
                      <td style={{ ...td, ...left }}>{dmy(r.payment_date)}</td><td style={{ ...td, ...left }}>{dmy(r.expected_payment_date)}</td><td style={{ ...td, ...left }}>{dmy(r.dispute_due_date)}{r.dispute_window_status ? ` (${r.dispute_window_status})` : ""}</td>
                      <td style={{ ...td, ...left }}>{when(r.retrieved_at, lang)}</td>
                    </tr>
                    {open === r.batch_id && (
                      <tr><td colSpan={9} style={{ padding: "8px 12px 14px", background: "#fafafa", borderBottom: "1px solid #e5e7eb" }}>
                        <Status st={lines} c={c} />
                        {doc.state === "ready" && (recon ? (
                          <div data-kpi="invoice-recon" style={{ ...note, marginBottom: 8 }}><b>{c.recon}:</b> {c.pdfTotal} {eur(recon.pdf_importo_totale, lang)} · {c.consoleAmount} {eur(recon.console_amount, lang)} · {c.diff} <b style={{ color: recon.diff_console_vs_pdf_total ? "#b45309" : "#15803d" }}>{eur(recon.diff_console_vs_pdf_total, lang)}</b> · Σ {c.summaryLines.toLowerCase()} {eur(recon.sum_summary_totals, lang)}</div>
                        ) : (doc.data ? null : <div style={{ ...note, marginBottom: 8 }}>{c.noPdf}</div>))}
                        {lines.state === "ready" && lines.data.some(l => l.section === "detail") && <div style={{ ...note, marginBottom: 8 }}>{c.rulesNote}</div>}
                        {lines.state === "ready" && (!lines.data.length ? <div style={note}>{c.noLines}</div> : ["summary", "detail"].map(sec => {
                          const ls = lines.data.filter(l => l.section === sec); if (!ls.length) return null;
                          return (<div key={sec} style={{ marginBottom: 8 }}><div style={{ ...note, fontWeight: 700, marginBottom: 4 }}>{sec === "summary" ? c.summaryLines : c.detailLines}</div>
                            <table style={{ borderCollapse: "collapse" }}><thead><tr>{sec === "detail" && <th style={{ ...th, ...left }}>{c.date}</th>}<th style={{ ...th, ...left }}>{c.lines}</th><th style={th}>{c.qty}</th>{sec === "detail" && <th style={th}>{c.wsCheck}</th>}<th style={th}>{c.unit}</th><th style={th}>{c.net}</th><th style={th}>{c.tax}</th><th style={th}>{c.total}</th></tr></thead>
                              <tbody>{ls.map(l => { const w = sec === "detail" ? wsQty(l, lines.data) : null; const q = w ? w.q : null; const ok = !!(w && w.ok); return (
                                <tr key={l.line_no} data-line={`${sec}-${l.line_no}`}>{sec === "detail" && <td style={{ ...td, ...left }}>{dmy(l.service_date)}</td>}<td style={{ ...td, ...left }}>{l.description}</td><td style={td}>{num(l.quantity, lang)}</td>
                                  {sec === "detail" && <td style={{ ...td, color: q == null ? "#9ca3af" : ok ? "#15803d" : "#b45309" }} data-ws={q == null ? "na" : ok ? "match" : "mismatch"}>{q == null ? c.wsNa : `${num(q, lang)}${w.dayTotal ? " Σ" : ""} · ${ok ? c.wsMatch : c.wsMismatch}`}</td>}
                                  <td style={td}>{eur(l.unit_price, lang)}</td><td style={td}>{eur(l.net_amount, lang)}</td><td style={td}>{eur(l.tax_amount, lang)}{l.tax_rate == null ? "" : ` (${num(l.tax_rate, lang)}%)`}</td><td style={td}>{eur(l.total_amount, lang)}</td></tr>); })}
                                <tr><td colSpan={sec === "detail" ? 5 : 3} style={{ ...td, ...left, fontWeight: 700 }}>{c.total}</td><td style={{ ...td, fontWeight: 700 }}>{eur(ls.reduce((s, l) => s + Number(l.net_amount || 0), 0), lang)}</td><td style={{ ...td, fontWeight: 700 }}>{eur(ls.reduce((s, l) => s + Number(l.tax_amount || 0), 0), lang)}</td><td style={{ ...td, fontWeight: 700 }}>{eur(ls.reduce((s, l) => s + Number(l.total_amount || 0), 0), lang)}</td></tr></tbody></table></div>);
                        }))}
                      </td></tr>
                    )}
                  </React.Fragment>))}</tbody>
              </table>
            )}
          </div>
        </>
      )}
    </>
  );
}

// ── Horas: bloques planificados por hoja de trabajo (ops/finance/admin) ──
function HoursView({ station, rangeFrom, rangeTo, lang, c }) {
  const fromIso = weekStartIso(rangeFrom), toIso = weekEndIso(rangeTo);
  const hrs = useLoad(() => fetchHours(station, fromIso, toIso), [station, fromIso, toIso]);
  const ws = useLoad(() => fetchWorksheetStatus(station, fromIso, toIso), [station, fromIso, toIso]);
  const bb = useLoad(() => fetchBillableBlocks(station, fromIso, toIso), [station, fromIso, toIso]);
  const bbRows = bb.data || [];
  const bbWeek = useMemo(() => { const m = {}; bbRows.forEach(r => { const k = `${r.year_week}|${r.service_type_name}|${r.planned_minutes}`; m[k] = m[k] || { year_week: r.year_week, service_type_name: r.service_type_name, planned_minutes: r.planned_minutes, routes_billable: 0, routes_suppressed: 0, km: 0 }; m[k].routes_billable += Number(r.routes_billable || 0); m[k].routes_suppressed += Number(r.routes_suppressed || 0); m[k].km += Number(r.reimbursable_km_billable || 0); }); return Object.values(m); }, [bbRows]);
  const rows = hrs.data || [];
  const tot = rows.reduce((a, r) => ({ routes: a.routes + Number(r.routes || 0), sup: a.sup + Number(r.suppressed_routes || 0), p: a.p + Number(r.planned_block_hours || 0), pn: a.pn + Number(r.planned_block_hours_not_suppressed || 0), ck: a.ck + Number(r.clocked_hours || 0) }), { routes: 0, sup: 0, p: 0, pn: 0, ck: 0 });
  const wsByDay = useMemo(() => { const m = {}; (ws.data || []).forEach(r => { const k = r.service_date; m[k] = m[k] || { submitted: 0, completed: 0, disputed: 0, unverified: 0 }; ["submitted", "completed", "disputed", "unverified"].forEach(f => { m[k][f] += Number(r[f] || 0); }); }); return m; }, [ws.data]);
  return (
    <>
      <Status st={hrs} c={c} />
      {hrs.state === "ready" && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(150px,1fr))", gap: 8, marginBottom: 12 }}>
            <Tile kpi="hrs-routes" label={c.routes} value={num(tot.routes, lang)} sub={`${num(tot.sup, lang)} ${c.suppressed}`} />
            <Tile kpi="hrs-planned" label={c.plannedH} value={num(tot.p, lang, 1)} />
            <Tile kpi="hrs-planned-ns" label={c.notSuppH} value={num(tot.pn, lang, 1)} />
            <Tile kpi="hrs-clocked" label={c.clockedH} value={num(tot.ck, lang, 1)} />
          </div>
          <div style={{ ...card, overflowX: "auto" }}>
            <h3 style={h3}>{c.hoursTitle} · {station} · {rangeFrom} → {rangeTo}</h3>
            {!rows.length ? <div style={note}>{c.none}</div> : (
              <table data-kpi="console-hours" style={{ borderCollapse: "collapse", width: "100%" }}>
                <thead><tr><th style={{ ...th, ...left }}>{c.date}</th><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={{ ...th, ...left }}>{c.status}</th><th style={th}>{c.routes}</th><th style={th}>{c.suppressed}</th><th style={th}>{c.plannedH}</th><th style={th}>{c.notSuppH}</th><th style={th}>{c.clockedH}</th><th style={{ ...th, ...left }}>{c.wsStatus}</th></tr></thead>
                <tbody>{rows.map((r, i) => { const w = wsByDay[r.service_date]; return (
                  <tr key={i} data-day={r.service_date}><td style={{ ...td, ...left }}>{dmy(r.service_date)}</td><td style={{ ...td, ...left }}>{r.year_week}</td><td style={{ ...td, ...left }}>{r.status}</td>
                    <td style={td}>{num(r.routes, lang)}</td><td style={td}>{num(r.suppressed_routes, lang)}</td><td style={td}>{num(r.planned_block_hours, lang, 2)}</td><td style={td}>{num(r.planned_block_hours_not_suppressed, lang, 2)}</td><td style={td}>{num(r.clocked_hours, lang, 2)}</td>
                    <td style={{ ...td, ...left, color: "#6b7280" }}>{w ? `${w.submitted} ${c.submitted} · ${w.completed} ${c.completedWs} · ${w.disputed} ${c.disputed} · ${w.unverified} ${c.unverified}` : "—"}</td></tr>); })}</tbody>
              </table>
            )}
            <div style={{ ...note, marginTop: 10 }}>{c.hoursNote}</div>
          </div>
          <div style={{ ...card, overflowX: "auto", marginTop: 12 }}>
            <h3 style={h3}>{c.billableTitle}</h3>
            <Status st={bb} c={c} />
            {bb.state === "ready" && (!bbRows.length ? <div style={note}>{c.none}</div> : (
              <>
                <table data-kpi="console-billable-week" style={{ borderCollapse: "collapse", marginBottom: 12 }}>
                  <thead><tr><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={{ ...th, ...left }}>{c.svcType}</th><th style={th}>{c.block}</th><th style={th}>{c.billable}</th><th style={th}>{c.suppressed}</th><th style={th}>{c.km}</th></tr></thead>
                  <tbody>{bbWeek.map((r, i) => <tr key={i} data-week={r.year_week}><td style={{ ...td, ...left }}><b>{r.year_week}</b></td><td style={{ ...td, ...left }}>{r.service_type_name}</td><td style={td}>{r.planned_minutes == null ? "—" : `${Math.floor(r.planned_minutes / 60)}h${r.planned_minutes % 60 ? (r.planned_minutes % 60) + "m" : ""}`}</td><td style={{ ...td, fontWeight: 700 }}>{num(r.routes_billable, lang)}</td><td style={td}>{num(r.routes_suppressed, lang)}</td><td style={td}>{num(r.km, lang)}</td></tr>)}</tbody>
                </table>
                <table data-kpi="console-billable-day" style={{ borderCollapse: "collapse", width: "100%" }}>
                  <thead><tr><th style={{ ...th, ...left }}>{c.date}</th><th style={{ ...th, ...left }}>{c.svcType}</th><th style={th}>{c.block}</th><th style={{ ...th, ...left }}>{c.status}</th><th style={th}>{c.routes}</th><th style={th}>{c.suppressed}</th><th style={th}>{c.billable}</th><th style={th}>{c.km}</th><th style={th}>{c.shipPlanned}</th></tr></thead>
                  <tbody>{bbRows.map((r, i) => <tr key={i} data-day={r.service_date}><td style={{ ...td, ...left }}>{dmy(r.service_date)}</td><td style={{ ...td, ...left }}>{r.service_type_name}</td><td style={td}>{r.planned_minutes == null ? "—" : `${Math.floor(r.planned_minutes / 60)}h${r.planned_minutes % 60 ? (r.planned_minutes % 60) + "m" : ""}`}</td><td style={{ ...td, ...left }}>{r.status}</td><td style={td}>{num(r.routes_total, lang)}</td><td style={td}>{num(r.routes_suppressed, lang)}</td><td style={{ ...td, fontWeight: 700 }}>{num(r.routes_billable, lang)}</td><td style={td}>{num(r.reimbursable_km_billable, lang)}</td><td style={td}>{num(r.shipments_planned_billable, lang)}</td></tr>)}</tbody>
                </table>
                <div style={{ ...note, marginTop: 10 }}>{c.billableNote}</div>
              </>
            ))}
          </div>
        </>
      )}
    </>
  );
}

// ── Riepilogo delle performance (réplica de la página «dsp_dashboard_overview» de la consola, semana a semana) ──
const sign = v => (v > 0 ? "+" : "");
function Delta({ cur, prev, pct, lowerBetter, lang }) {
  if (cur == null || prev == null) return null;
  const d = Number(cur) - Number(prev);
  if (!d) return <span style={{ color: "#9ca3af" }}>=</span>;
  const good = lowerBetter ? d < 0 : d > 0;
  return <span style={{ color: good ? "#15803d" : "#b91c1c", fontWeight: 700 }}>{pct ? `${sign(d)}${(d * 100).toLocaleString(LOC[lang] || "en-GB", { maximumFractionDigits: 2 })} pt` : `${sign(d)}${num(d, lang, Number.isInteger(d) ? 0 : 2)}`}</span>;
}
function Metric({ label, value, tier, delta, kpi }) {
  return (
    <div data-kpi={kpi} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, padding: "7px 0", borderBottom: "1px solid #f3f4f6" }}>
      <span style={{ fontSize: 11, color: "#374151", fontFamily: F }}>{label}</span>
      <span style={{ display: "flex", alignItems: "center", gap: 8, fontFamily: F, fontSize: 12, fontVariantNumeric: "tabular-nums" }}><span style={{ fontSize: 10, color: "#6b7280" }}>{delta}</span><b style={{ color: TIER[tierKey(tier)]?.[0] || "#111827" }}>{value}</b>{tier && <Badge tier={tier} />}</span>
    </div>
  );
}
function OverviewView({ station, rangeFrom, rangeTo, lang, c, isMobile, canDrivers }) {
  const sc = useLoad(() => fetchScorecards(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const weeks = useMemo(() => (sc.data || []).filter(r => r.availability === "published"), [sc.data]);
  const [sel, setSel] = useState(null);
  const idx = Math.max(0, weeks.findIndex(w => w.year_week === sel));
  const wk = weeks.length ? (weeks.find(w => w.year_week === sel) || weeks[weeks.length - 1]) : null;
  const i = wk ? weeks.indexOf(wk) : -1;
  const prev = i > 0 ? weeks[i - 1] : null;
  const da = useLoad(() => wk && canDrivers ? fetchDaWeek(station, wk.year_week) : [], [station, wk && wk.year_week, canDrivers]);
  const p = wk ? wk.payload || {} : {};
  const pctv = v => pct(v, lang);
  return (
    <>
      <Status st={sc} c={c} />
      {sc.state === "ready" && !wk && <div style={{ ...card, ...note }}>{c.noWeeks}</div>}
      {wk && (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
            <h3 style={{ ...h3, margin: 0, marginRight: 8 }}>{c.ovTitle} · {station}</h3>
            <button className="dsp-pill" data-kpi="ov-prev" disabled={i <= 0} onClick={() => setSel(weeks[i - 1].year_week)} title={c.prevWeek} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i <= 0 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i <= 0 ? "#9ca3af" : "#111827" }}>◀</button>
            <select data-kpi="ov-week" value={wk.year_week} onChange={e => setSel(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff" }}>
              {weeks.map(w => <option key={w.year_week} value={w.year_week}>{w.year_week} · {dmy(weekStartIso(w.year_week))} – {dmy(weekEndIso(w.year_week))}</option>)}
            </select>
            <button className="dsp-pill" data-kpi="ov-next" disabled={i >= weeks.length - 1} onClick={() => setSel(weeks[i + 1].year_week)} title={c.nextWeek} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i >= weeks.length - 1 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i >= weeks.length - 1 ? "#9ca3af" : "#111827" }}>▶</button>
            <span style={{ ...note, marginLeft: "auto" }}>{c.amazonUpdated}: {when(wk.source_last_updated, lang)}{prev ? ` · ${c.vsPrev}: ${prev.year_week}` : ""}</span>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "1.1fr 1fr 1fr 1fr", gap: 12, marginBottom: 12 }}>
            <div data-kpi="ov-standing" style={{ ...card, background: "linear-gradient(135deg,#ffffff 0%,#f3f4f6 100%)" }}>
              <div style={{ fontSize: 8, color: "#6b7280", letterSpacing: 1.5, textTransform: "uppercase", fontFamily: F }}>{c.standing} · {wk.year_week}</div>
              <div style={{ display: "flex", alignItems: "baseline", gap: 10, marginTop: 6 }}><span style={{ fontSize: 40, fontWeight: 800, color: TIER[tierKey(wk.overall_tier)]?.[0] || "#111827", fontFamily: F, lineHeight: 1 }}>{num(wk.overall_score, lang, 2)}</span><Badge tier={wk.overall_tier} /></div>
              <div style={{ ...note, marginTop: 8 }}>{c.finalTier}: <b>{wk.final_tier || "—"}</b> · <Delta cur={wk.overall_score} prev={prev && prev.overall_score} lang={lang} /> {prev ? c.vsPrev : ""}</div>
              <div style={{ ...note, marginTop: 6 }}>{c.delivered} <b>{num(wk.delivered, lang)}</b> / {c.dispatched} <b>{num(wk.dispatched, lang)}</b></div>
            </div>
            <div data-kpi="ov-safety" style={card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><h3 style={{ ...h3, margin: 0 }}>{c.safetyCat}</h3><Badge tier={wk.safety_tier} /></div>
              <div style={{ fontSize: 22, fontWeight: 800, fontFamily: F, margin: "6px 0 4px" }}>{wk.safety_score == null ? "—" : num(wk.safety_score, lang, 2)} <span style={note}>{c.score}</span></div>
              <Metric kpi="ov-dvic" label={c.dvicLong} value={wk.dvic_compliance == null ? "—" : `${num(wk.dvic_compliance, lang, 2)}%`} tier={wk.dvic_tier} delta={<Delta cur={wk.dvic_compliance} prev={prev && prev.dvic_compliance} lang={lang} />} />
              <Metric kpi="ov-vsa" label={c.vsaLong} value={wk.vsa_score == null ? "—" : num(wk.vsa_score, lang)} delta={<Delta cur={wk.vsa_score} prev={prev && prev.vsa_score} lang={lang} />} />
            </div>
            <div data-kpi="ov-quality" style={card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><h3 style={{ ...h3, margin: 0 }}>{c.qualityCat}</h3><Badge tier={wk.quality_tier} /></div>
              <div style={{ fontSize: 22, fontWeight: 800, fontFamily: F, margin: "6px 0 4px" }}>{wk.quality_score == null ? "—" : num(wk.quality_score, lang, 2)} <span style={note}>{c.score}{wk.quality_metric != null ? ` · ${num(wk.quality_metric, lang, 2)}` : ""}</span></div>
              <Metric kpi="ov-dcr" label={c.dcrLong} value={pctv(wk.dcr)} tier={wk.dcr_tier} delta={<Delta cur={wk.dcr} prev={prev && prev.dcr} pct lang={lang} />} />
              <Metric kpi="ov-dnr" label={c.dnrLong} value={num(wk.dnr_dpmo, lang)} tier={wk.dnr_dpmo_tier} delta={<Delta cur={wk.dnr_dpmo} prev={prev && prev.dnr_dpmo} lowerBetter lang={lang} />} />
              <Metric kpi="ov-lor" label={c.lor} value={num(wk.ndnr_dpmo, lang)} tier={wk.ndnr_dpmo_tier} delta={<Delta cur={wk.ndnr_dpmo} prev={prev && prev.ndnr_dpmo} lowerBetter lang={lang} />} />
              <Metric kpi="ov-dsc" label={c.dscLong} value={num(wk.dsc_dpmo, lang)} tier={wk.dsc_dpmo_tier} delta={<Delta cur={wk.dsc_dpmo} prev={prev && prev.dsc_dpmo} lowerBetter lang={lang} />} />
              <Metric kpi="ov-pod" label={c.podLong} value={pctv(wk.pod)} tier={wk.pod_tier} delta={<Delta cur={wk.pod} prev={prev && prev.pod} pct lang={lang} />} />
              <Metric kpi="ov-cc" label={c.ccLong} value={pctv(wk.cc)} tier={wk.cc_tier} delta={<Delta cur={wk.cc} prev={prev && prev.cc} pct lang={lang} />} />
              <Metric kpi="ov-cdf" label={c.cdfLong} value={pctv(wk.customer_delivery_feedback)} tier={wk.customer_delivery_feedback_tier} delta={<Delta cur={wk.customer_delivery_feedback} prev={prev && prev.customer_delivery_feedback} pct lang={lang} />} />
              <Metric kpi="ov-cdfdpmo" label={c.cdfDpmoLong} value={num(wk.cdf_dpmo, lang)} tier={wk.cdf_dpmo_tier} delta={<Delta cur={wk.cdf_dpmo} prev={prev && prev.cdf_dpmo} lowerBetter lang={lang} />} />
            </div>
            <div data-kpi="ov-team" style={card}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}><h3 style={{ ...h3, margin: 0 }}>{c.teamCat}</h3><Badge tier={wk.team_tier} /></div>
              <div style={{ ...note, marginTop: 8 }}>{p.cf_team_category_tier ? `cf_team_category_tier: ${p.cf_team_category_tier}` : "—"}</div>
            </div>
          </div>
          <div style={{ ...card, overflowX: "auto", marginBottom: 12 }}>
            <h3 style={h3}>{c.wow} · {station}</h3>
            <table data-kpi="ov-wow" style={{ borderCollapse: "collapse", width: "100%" }}>
              <thead><tr><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={th}>{c.overall}</th><th style={th}>{c.safetyCat}</th><th style={th}>{c.qualityCat}</th><th style={th}>DCR</th><th style={th}>DNR DPMO</th><th style={th}>LoR</th><th style={th}>DSC</th><th style={th}>POD</th><th style={th}>CC</th><th style={th}>CDF</th><th style={th}>CDF DPMO</th><th style={th}>DVIC</th><th style={th}>VSA</th><th style={th}>{c.delivered}</th><th style={th}>{c.dispatched}</th></tr></thead>
              <tbody>{weeks.map(w => (
                <tr key={w.year_week} data-week={w.year_week} onClick={() => setSel(w.year_week)} style={{ cursor: "pointer", background: w.year_week === wk.year_week ? "#fffbeb" : "transparent" }}>
                  <td style={{ ...td, ...left }}><b>{w.year_week}</b></td>
                  <td style={td}>{num(w.overall_score, lang, 2)} <Badge tier={w.overall_tier} /></td>
                  <td style={td}>{w.safety_score == null ? "—" : num(w.safety_score, lang)} <Badge tier={w.safety_tier} /></td>
                  <td style={td}>{w.quality_score == null ? "—" : num(w.quality_score, lang, 2)} <Badge tier={w.quality_tier} /></td>
                  <td style={td}>{pctv(w.dcr)} <Badge tier={w.dcr_tier} /></td><td style={td}>{num(w.dnr_dpmo, lang)} <Badge tier={w.dnr_dpmo_tier} /></td><td style={td}>{num(w.ndnr_dpmo, lang)} <Badge tier={w.ndnr_dpmo_tier} /></td><td style={td}>{num(w.dsc_dpmo, lang)} <Badge tier={w.dsc_dpmo_tier} /></td>
                  <td style={td}>{pctv(w.pod)} <Badge tier={w.pod_tier} /></td><td style={td}>{pctv(w.cc)} <Badge tier={w.cc_tier} /></td><td style={td}>{pctv(w.customer_delivery_feedback)} <Badge tier={w.customer_delivery_feedback_tier} /></td><td style={td}>{num(w.cdf_dpmo, lang)} <Badge tier={w.cdf_dpmo_tier} /></td>
                  <td style={td}>{w.dvic_compliance == null ? "—" : `${num(w.dvic_compliance, lang, 2)}%`} <Badge tier={w.dvic_tier} /></td><td style={td}>{num(w.vsa_score, lang)}</td><td style={td}>{num(w.delivered, lang)}</td><td style={td}>{num(w.dispatched, lang)}</td>
                </tr>))}</tbody>
            </table>
          </div>
          <div style={{ ...card, overflowX: "auto" }}>
            <h3 style={h3}>{c.drivers} · {wk.year_week}</h3>
            {!canDrivers ? <div style={note}>{c.driversRestricted}</div> : (
              <>
                <Status st={da} c={c} />
                {da.state === "ready" && (!da.data.length ? <div style={note}>{c.none}</div> : (
                  <table data-kpi="ov-drivers" style={{ borderCollapse: "collapse", width: "100%" }}>
                    <thead><tr><th style={{ ...th, ...left }}>{c.driver}</th><th style={th}>{c.delivered}</th><th style={th}>{c.dispatched}</th><th style={th}>DCR</th><th style={th}>DNR</th><th style={th}>DNR DPMO</th><th style={th}>LoR</th><th style={th}>DSC</th><th style={th}>POD</th><th style={th}>CC</th><th style={th}>{c.ce}</th><th style={th}>CDF</th><th style={th}>CDF DPMO</th></tr></thead>
                    <tbody>{da.data.map(r => (
                      <tr key={r.transporter_id}><td style={{ ...td, ...left }}>{r.da_name || r.transporter_id}</td><td style={td}>{num(r.delivered, lang)}</td><td style={td}>{num(r.dispatched, lang)}</td><td style={td}>{pctv(r.dcr)}</td><td style={td}>{num(r.dnr, lang)}</td><td style={td}>{num(r.dnr_dpmo, lang)}</td><td style={td}>{num(r.ndnr_dpmo, lang)}</td><td style={td}>{num(r.dsc_dpmo, lang)}</td><td style={td}>{pctv(r.pod)}</td><td style={td}>{pctv(r.cc)}</td><td style={td}>{num(r.escalations_count, lang)}</td><td style={td}>{pctv(r.customer_delivery_feedback)}</td><td style={td}>{num(r.cdf_dpmo, lang)}</td></tr>))}</tbody>
                  </table>
                ))}
              </>
            )}
          </div>
        </>
      )}
    </>
  );
}

// ── Qualità (réplica de la página «dsp_quality», pestaña semanal): tiles + deep-dive Panoramica / DCR / DNR / POD / CC ──
const RTS_FIELDS = [["rts_business_closed", "bc"], ["rts_customer_unavailable", "cu"], ["rts_address_not_found", "anf"], ["rts_no_secure_location", "nsl"], ["rts_inaccessible_delivery_location", "inacc"], ["rts_oodt", "oodt"], ["rts_damaged", "damaged"], ["rts_otp_not_available", "otp"], ["rts_unsafe_due_to_dog", "dog"], ["rts_locker_issue", "locker"], ["rts_no_locker_available", "noLocker"], ["rts_locker_ineligible", "lockerInelig"], ["rts_locker_space_insufficient", "lockerSpace"], ["rts_missing_or_incorrect_access_code", "accessCode"], ["rts_merchant_unavailable", "merchant"], ["rts_age_verification_failed", "ageVerif"], ["rts_bad_weather", "weather"], ["rts_rescheduled_by_customer", "resched"], ["rts_object_missing", "objMissing"], ["rts_other_category", "otherR"]];
// códigos rts_reason_code del deep-dive por paquete → clave de texto
const RTS_CODE = { "BUSINESS CLOSED": "bc", "CUSTOMER UNAVAILABLE": "cu", "ADDRESS NOT FOUND": "anf", "NO SECURE LOCATION": "nsl", "INACCESSIBLE DELIVERY LOCATION": "inacc", "OUT OF DRIVE TIME": "oodt", "OODT": "oodt", "DAMAGED": "damaged", "OTP NOT AVAILABLE": "otp", "UNSAFE DUE TO DOG": "dog", "LOCKER ISSUE": "locker", "NO LOCKER AVAILABLE": "noLocker", "LOCKER INELIGIBLE": "lockerInelig", "LOCKER SPACE INSUFFICIENT": "lockerSpace", "MISSING OR INCORRECT ACCESS CODE": "accessCode", "MERCHANT UNAVAILABLE": "merchant", "AGE VERIFICATION FAILED": "ageVerif", "BAD WEATHER": "weather", "RESCHEDULED BY CUSTOMER": "resched", "OBJECT MISSING": "objMissing", "NO RTS CODE SELECTED": "noCode", "OTHER": "otherR" };
const rtsLabel = (code, c) => (code && RTS_CODE[code.toUpperCase()] && c[RTS_CODE[code.toUpperCase()]]) || code || "—";
// paquetes RTS → una fila por conductor: paquetes, con impacto en DCR, exentos, nº por motivo, coaching más frecuente
function groupRtsPackages(pkgs, c) {
  const byDrv = new Map(), byReason = new Map();
  for (const p of pkgs) {
    const k = p.transporter_id || p.da_name || "?";
    const g = byDrv.get(k) || { da_name: p.da_name, transporter_id: p.transporter_id, pkgs: 0, impacting: 0, exempted: 0, reasons: {}, coach: {} };
    g.pkgs += 1; if (p.impacting_dcr === "Y") g.impacting += 1; if (Number(p.exemption) > 0) g.exempted += 1;
    const r = (p.rts_reason_code || "—").toUpperCase(); g.reasons[r] = (g.reasons[r] || 0) + 1; byReason.set(r, (byReason.get(r) || 0) + 1);
    if (p.coaching) g.coach[p.coaching] = (g.coach[p.coaching] || 0) + 1;
    byDrv.set(k, g);
  }
  const reasons = [...byReason.entries()].sort((a, b) => b[1] - a[1]).map(([r]) => r);
  const rows = [...byDrv.values()].sort((a, b) => b.pkgs - a.pkgs).map(g => ({ ...g, coaching: Object.entries(g.coach).sort((a, b) => b[1] - a[1]).map(([x]) => x)[0] || "—", ...Object.fromEntries(reasons.map(r => ["r:" + r, g.reasons[r] || 0])) }));
  return { rows, reasons, cols: [["da_name", c.driver], ["pkgs", c.pkgs], ["impacting", c.impacting], ["exempted", c.exempted], ...reasons.map(r => ["r:" + r, rtsLabel(r, c)]), ["coaching", c.coaching, "txt"]] };
}
function MiniChart({ title, data, dataKey, kind, lang, fmt, color = "#2563eb" }) {
  const rows = data.map(d => ({ ...d, label: d.service_date.slice(8, 10) + "/" + d.service_date.slice(5, 7) }));
  const f = v => (fmt === "pct" ? pct(v, lang) : num(v, lang));
  const has = rows.some(r => r[dataKey] != null);
  return (
    <div style={{ ...card, padding: 12 }}>
      <div style={{ fontSize: 9, fontWeight: 700, color: "#374151", letterSpacing: 0.5, textTransform: "uppercase", fontFamily: F, marginBottom: 4 }}>{title}</div>
      {!has ? <div style={{ ...note, height: 130, display: "flex", alignItems: "center", justifyContent: "center" }}>—</div> : (
      <ResponsiveContainer width="100%" height={130}>
        {kind === "bar" ? (
          <BarChart data={rows} margin={{ top: 4, right: 6, left: -18, bottom: 0 }} barCategoryGap={2}><CartesianGrid vertical={false} stroke="#f3f4f6" /><XAxis dataKey="label" tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} /><YAxis tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} tickFormatter={v => fmt === "pct" ? Math.round(v * 100) + "%" : v} /><Tooltip cursor={{ fill: "#f3f4f6" }} contentStyle={{ fontSize: 10, fontFamily: F }} formatter={v => [f(v), title]} /><Bar dataKey={dataKey} fill={color} radius={[4, 4, 0, 0]} maxBarSize={22} /></BarChart>
        ) : (
          <LineChart data={rows} margin={{ top: 4, right: 6, left: -18, bottom: 0 }}><CartesianGrid vertical={false} stroke="#f3f4f6" /><XAxis dataKey="label" tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} /><YAxis tick={{ fontSize: 9, fill: "#6b7280" }} axisLine={false} tickLine={false} domain={fmt === "pct" ? [dMin => Math.max(0, Math.floor(dMin * 20) / 20), 1] : ["auto", "auto"]} tickFormatter={v => fmt === "pct" ? Math.round(v * 100) + "%" : v} /><Tooltip contentStyle={{ fontSize: 10, fontFamily: F }} formatter={v => [f(v), title]} /><Line type="monotone" dataKey={dataKey} stroke={color} strokeWidth={2} dot={{ r: 3 }} activeDot={{ r: 5 }} connectNulls={false} /></LineChart>
        )}
      </ResponsiveContainer>)}
    </div>
  );
}
function QualityView({ station, rangeFrom, rangeTo, lang, c, isMobile, canDrivers }) {
  const sc = useLoad(() => fetchScorecards(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const weeks = useMemo(() => (sc.data || []).filter(r => r.availability === "published"), [sc.data]);
  const [sel, setSel] = useState(null);
  const wk = weeks.length ? (weeks.find(w => w.year_week === sel) || weeks[weeks.length - 1]) : null;
  const i = wk ? weeks.indexOf(wk) : -1;
  const [dd, setDd] = useState("overview");
  const from = wk ? weekStartIso(wk.year_week) : null, to = wk ? weekEndIso(wk.year_week) : null;
  const qd = useLoad(() => wk ? fetchQualityDays(station, from, to) : [], [station, wk && wk.year_week]);
  const rts = useLoad(() => wk ? fetchRtsDays(station, from, to) : [], [station, wk && wk.year_week]);
  const met = useLoad(() => wk ? fetchStationDays(station, from, to) : [], [station, wk && wk.year_week]);
  const da = useLoad(() => wk && canDrivers ? fetchDaWeek(station, wk.year_week) : [], [station, wk && wk.year_week, canDrivers]);
  const daRts = useLoad(() => wk && canDrivers && dd === "dcr" ? fetchRtsPackages(station, wk.year_week) : [], [station, wk && wk.year_week, canDrivers, dd]);
  const daSupp = useLoad(() => wk && canDrivers && dd === "pod" ? fetchPerfRows(station, "da_dsp_station_weekly_supplemental_quality", wk.year_week) : [], [station, wk && wk.year_week, canDrivers, dd]);
  const days = qd.data || [], rtsDays = rts.data || [], metDays = met.data || [];
  const sumR = f => rtsDays.reduce((s, r) => s + Number(r[f] || 0), 0);
  const tabs = [["overview", c.qOverview], ["dcr", c.qDcr], ["dnr", c.qDnr], ["pod", c.qPod], ["cc", c.qCc]];
  const drvTable = (rows, cols, kpi) => !canDrivers ? <div style={note}>{c.driversRestricted}</div> : !rows.length ? <div style={note}>{c.none}</div> : (
    <table data-kpi={kpi} style={{ borderCollapse: "collapse", width: "100%" }}>
      <thead><tr>{cols.map(([k, l, t]) => <th key={k} style={k === "da_name" ? { ...th, ...left } : th}>{l}</th>)}</tr></thead>
      <tbody>{rows.map((r, j) => <tr key={j}>{cols.map(([k, l, t]) => <td key={k} style={k === "da_name" ? { ...td, ...left } : td}>{k === "da_name" ? (r[k] || r.transporter_id || r.row_key) : t === "pct" ? pct(r[k], lang) : t === "txt" ? (r[k] == null ? "—" : String(r[k])) : num(r[k], lang)}</td>)}</tr>)}</tbody>
    </table>);
  const payloadRows = res => (res.data || []).map(x => ({ ...x.payload, row_key: x.row_key }));
  return (
    <>
      <Status st={sc} c={c} />
      {sc.state === "ready" && !wk && <div style={{ ...card, ...note }}>{c.noWeeks}</div>}
      {wk && (
        <>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
            <h3 style={{ ...h3, margin: 0, marginRight: 8 }}>{c.qTitle} · {station}</h3>
            <button className="dsp-pill" data-kpi="q-prev" disabled={i <= 0} onClick={() => setSel(weeks[i - 1].year_week)} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i <= 0 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i <= 0 ? "#9ca3af" : "#111827" }}>◀</button>
            <select data-kpi="q-week" value={wk.year_week} onChange={e => setSel(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff" }}>
              {weeks.map(w => <option key={w.year_week} value={w.year_week}>{w.year_week} · {dmy(weekStartIso(w.year_week))} – {dmy(weekEndIso(w.year_week))}</option>)}
            </select>
            <button className="dsp-pill" data-kpi="q-next" disabled={i >= weeks.length - 1} onClick={() => setSel(weeks[i + 1].year_week)} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i >= weeks.length - 1 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i >= weeks.length - 1 ? "#9ca3af" : "#111827" }}>▶</button>
            <span style={{ ...note, marginLeft: "auto" }}>{c.amazonUpdated}: {when(wk.source_last_updated, lang)}</span>
          </div>
          <div style={{ marginBottom: 12 }}>
            <h3 style={h3}>{c.qSummary} · {wk.year_week}</h3>
            <div data-kpi="q-tiles" style={{ display: "grid", gridTemplateColumns: isMobile ? "repeat(2,1fr)" : "repeat(4,1fr)", gap: 8 }}>
              <Tile kpi="q-dcr" label={c.dcrLong} value={pct(wk.dcr, lang)} tier={wk.dcr_tier} />
              <Tile kpi="q-dnr" label={c.dnrLong} value={num(wk.dnr_dpmo, lang)} tier={wk.dnr_dpmo_tier} />
              <Tile kpi="q-dsc" label={c.dscLong} value={num(wk.dsc_dpmo, lang)} tier={wk.dsc_dpmo_tier} />
              <Tile kpi="q-lor" label={c.lor} value={num(wk.ndnr_dpmo, lang)} tier={wk.ndnr_dpmo_tier} />
              <Tile kpi="q-cdf" label={c.cdfDpmoLong} value={num(wk.cdf_dpmo, lang)} tier={wk.cdf_dpmo_tier} sub={`${c.cdfLong}: ${pct(wk.customer_delivery_feedback, lang)}`} />
              <Tile kpi="q-ced" label={c.ced} value={wk.payload && wk.payload.ced_dpmo != null ? num(wk.payload.ced_dpmo, lang) : "—"} />
              <Tile kpi="q-pod" label={c.podLong} value={pct(wk.pod, lang)} tier={wk.pod_tier} />
              <Tile kpi="q-cc" label={c.ccLong} value={pct(wk.cc, lang)} tier={wk.cc_tier} />
            </div>
          </div>
          <div style={{ ...card }}>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 10 }}>
              <h3 style={{ ...h3, margin: 0 }}>{c.qDeepDive}</h3>
              <div role="group" style={{ display: "flex", gap: 2, background: "#f3f4f6", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
                {tabs.map(([k, l]) => <button key={k} className="dsp-pill" data-dd={k} aria-pressed={dd === k} onClick={() => setDd(k)} style={{ background: dd === k ? "#ffffff" : "transparent", border: dd === k ? "1px solid #e5e7eb" : "1px solid transparent", color: "#111827", borderRadius: 4, padding: "4px 10px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F }}>{l}</button>)}
              </div>
              <span style={note}>{c.dailyOf} {wk.year_week}</span>
            </div>
            <Status st={qd} c={c} /><Status st={met} c={c} />
            {qd.state === "ready" && met.state === "ready" && (
              <>
                {dd === "overview" && (<>
                  <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "repeat(3,1fr)", gap: 10, marginBottom: 12 }}>
                    <MiniChart title={c.dcrLong} data={days} dataKey="dcr" kind="line" fmt="pct" lang={lang} />
                    <MiniChart title={c.delivered} data={metDays} dataKey="delivered" kind="bar" lang={lang} />
                    <MiniChart title={c.dispatched} data={metDays} dataKey="dispatched" kind="bar" lang={lang} color="#9ca3af" />
                  </div>
                  {drvTable(da.data || [], [["da_name", c.driver], ["delivered", c.delivered], ["dcr", "DCR", "pct"], ["dnr_dpmo", "DNR DPMO"], ["dsc_dpmo", "DSC"], ["ndnr_dpmo", "LoR"], ["pod", "POD", "pct"], ["cc", "CC", "pct"], ["escalations_count", c.ce], ["cdf_dpmo", "CDF DPMO"], ["dnr", "DNR"]], "q-drv-overview")}
                </>)}
                {dd === "dcr" && (<>
                  <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "repeat(3,1fr)", gap: 10, marginBottom: 12 }}>
                    <MiniChart title={c.dcrLong} data={days} dataKey="dcr" kind="line" fmt="pct" lang={lang} />
                    <MiniChart title={c.rtsAll} data={rtsDays} dataKey="rts_all" kind="bar" lang={lang} color="#dc2626" />
                    <MiniChart title={c.rtsCtrl} data={rtsDays} dataKey="rts_all_controllable" kind="bar" lang={lang} color="#d97706" />
                  </div>
                  <div style={{ overflowX: "auto", marginBottom: 12 }}>
                    <div style={{ ...note, fontWeight: 700, marginBottom: 4 }}>{c.rtsReasons}</div>
                    {!rtsDays.length ? <div style={note}>{c.noData}</div> : (
                      <table data-kpi="q-rts" style={{ borderCollapse: "collapse", width: "100%" }}>
                        <thead><tr><th style={{ ...th, ...left }}>{c.reason}</th>{rtsDays.map(d => <th key={d.service_date} style={th}>{d.service_date.slice(8, 10)}/{d.service_date.slice(5, 7)}</th>)}<th style={th}>{c.total}</th></tr></thead>
                        <tbody>
                          {[["rts_all", c.rtsAll], ["rts_all_controllable", c.rtsCtrl], ["rts_all_exempted", c.rtsExempt], ...RTS_FIELDS.map(([f, k]) => [f, c[k]])].map(([f, l]) => (
                            <tr key={f} style={f.startsWith("rts_all") ? { background: "#fafafa" } : undefined}><td style={{ ...td, ...left, fontWeight: f === "rts_all" ? 700 : 400 }}>{l}</td>{rtsDays.map(d => <td key={d.service_date} style={td}>{num(d[f], lang)}</td>)}<td style={{ ...td, fontWeight: 700 }}>{num(sumR(f), lang)}</td></tr>))}
                        </tbody>
                      </table>)}
                  </div>
                  <div style={{ ...note, fontWeight: 700, marginBottom: 4 }}>{c.drivers} · RTS</div>
                  <Status st={daRts} c={c} />
                  <div style={{ ...note, marginBottom: 4 }}>{c.rtsPkgsNote}</div>
                  <div style={{ overflowX: "auto" }}>{(() => { const g = groupRtsPackages(daRts.data || [], c); return drvTable(g.rows, g.cols, "q-drv-rts"); })()}</div>
                </>)}
                {dd === "dnr" && (<>
                  <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "repeat(2,1fr)", gap: 10, marginBottom: 12 }}>
                    <MiniChart title={c.qDnr} data={metDays} dataKey="dnr" kind="bar" lang={lang} color="#dc2626" />
                    <MiniChart title={c.dnrLong} data={metDays} dataKey="dnr_dpmo" kind="line" lang={lang} color="#dc2626" />
                  </div>
                  {drvTable([...(da.data || [])].sort((a, b) => Number(b.dnr || 0) - Number(a.dnr || 0)), [["da_name", c.driver], ["dnr", "DNR"], ["dnr_dpmo", "DNR DPMO"], ["delivered", c.delivered]], "q-drv-dnr")}
                </>)}
                {dd === "pod" && (<>
                  <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "repeat(4,1fr)", gap: 10, marginBottom: 12 }}>
                    <MiniChart title={c.podRate} data={metDays} dataKey="pod_success_rate" kind="line" fmt="pct" lang={lang} />
                    <MiniChart title={c.podSuccess} data={metDays} dataKey="pod_success" kind="bar" lang={lang} />
                    <MiniChart title={c.podOpp} data={metDays} dataKey="pod_opportunity" kind="bar" lang={lang} color="#9ca3af" />
                    <MiniChart title={c.podBypass} data={metDays} dataKey="pod_bypass" kind="bar" lang={lang} color="#d97706" />
                  </div>
                  <Status st={daSupp} c={c} />
                  {drvTable(payloadRows(daSupp).sort((a, b) => Number(a.pod_success_rate || 0) - Number(b.pod_success_rate || 0)), [["da_name", c.driver], ["pod_success_rate", c.podRate, "pct"], ["pod_success", c.podSuccess], ["pod_opportunity", c.podOpp]], "q-drv-pod")}
                </>)}
                {dd === "cc" && (<>
                  <div style={{ display: "grid", gridTemplateColumns: isMobile ? "1fr" : "repeat(4,1fr)", gap: 10, marginBottom: 12 }}>
                    <MiniChart title={c.ccLong} data={days} dataKey="cc" kind="line" fmt="pct" lang={lang} />
                    <MiniChart title={c.contacts} data={days} dataKey="contacts" kind="bar" lang={lang} />
                    <MiniChart title={c.contactOpp} data={days} dataKey="contact_opportunity" kind="bar" lang={lang} color="#9ca3af" />
                    <MiniChart title={c.contactMiss} data={days} dataKey="contact_miss" kind="bar" lang={lang} color="#dc2626" />
                  </div>
                  {drvTable([...(da.data || [])].sort((a, b) => Number(a.cc || 0) - Number(b.cc || 0)), [["da_name", c.driver], ["cc", "CC", "pct"], ["delivered", c.delivered]], "q-drv-cc")}
                </>)}
                {!days.length && !metDays.length && <div style={{ ...note, marginTop: 8 }}>{c.noData}</div>}
              </>
            )}
          </div>
        </>
      )}
    </>
  );
}

// ── Panoramica delle consegne (réplica de «dsp_delivery_overview»: tabla métricas × periodos, pestañas semanal/diaria) ──
const DELIVERY_ROWS = [
  ["gRoutes", null], ["mCompleted", "completed_routes"], ["mNextDay", "next_day_routes"],
  ["gPackages", null], ["mDispatched", "dispatched"], ["mDelivered", "delivered"], ["mDelSuccess", "delivery_success", "pct"], ["mDelSuccessDsp", "delivery_success_dsp", "pct"], ["mFirstDay", "first_day_delivery_success_pct", "pct"], ["mAttempt", "delivery_attempt"], ["mAttemptPct", "delivery_attempt_pct", "pct"], ["mSph", "shipment_zone_per_hour", "dec"], ["mNotOnVan", "packages_not_on_van"],
  ["gDnr", null], ["mDnrDpmo", "dnr_dpmo"], ["mDnr", "dnr"],
  ["gRts", null], ["mRtsDpmo", "rts_dpmo"], ["mRtsAll", "rts_all"], ["mRtsAllPct", "rts_all_pct", "pct"], ["mRescued", "transferred_out"], ["mUta", "rts_uta", "p:rts_uta_percent"], ["mCu", "rts_cu", "p:rts_cu_percent"], ["mUtl", "rts_utl", "p:rts_utl_percent"], ["mNsl", "rts_nsl", "p:rts_nsl_percent"], ["mOodt", "rts_oodt", "p:rts_oodt_percent"], ["mBc", "rts_bc", "p:rts_bc_percent"], ["mOther", "rts_other", "p:rts_other_percent"],
  ["gPod", null], ["mPodOpp", "pod_opportunity"], ["mPodSuccess", "pod_success"], ["mPodRate", "pod_success_rate", "pct"],
];
function DeliveryView({ station: stationProp, rangeFrom, rangeTo, lang, c, isMobile }) {
  const [grain, setGrain] = useState("week");
  const [scope, setScope] = useState("station");          // station | company (pseudo-estación «ALL» = station=ALL de la consola)
  const station = scope === "company" ? "ALL" : stationProp;
  const wkRows = useLoad(() => fetchMetricsWeekly(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const weeks = wkRows.data || [];
  const [sel, setSel] = useState(null);
  const wk = weeks.length ? (weeks.find(w => w.year_week === sel) || weeks[weeks.length - 1]) : null;
  const i = wk ? weeks.indexOf(wk) : -1;
  const dayRows = useLoad(() => wk && grain === "day" ? fetchMetricsDaily(station, weekStartIso(wk.year_week), weekEndIso(wk.year_week)) : [], [station, wk && wk.year_week, grain]);
  const cols = grain === "week" ? weeks.map(w => ({ key: w.year_week, label: w.year_week, row: w })) : (dayRows.data || []).map(d => ({ key: d.service_date, label: dmy(d.service_date).slice(0, 5), row: d }));
  const cell = (row, field, fmt) => {
    if (!row) return "—";
    if (fmt && fmt.startsWith("p:")) { const pf = fmt.slice(2); const v = row.payload && row.payload[pf] != null ? Number(row.payload[pf]) : null; return `${num(row[field], lang)}${v == null ? "" : ` (${(v > 1 ? v : v * 100).toLocaleString(LOC[lang] || "en-GB", { maximumFractionDigits: 2 })}%)`}`; }
    const v = row[field];
    if (v == null) return "—";
    return fmt === "pct" ? pct(v, lang) : fmt === "dec" ? num(v, lang, 2) : num(v, lang);
  };
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <h3 style={{ ...h3, margin: 0, marginRight: 8 }}>{c.dTitle} · {scope === "company" ? "LSRL" : station}</h3>
        <div role="group" style={{ display: "flex", gap: 2, background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
          {[["station", `${c.scopeStation} ${stationProp}`], ["company", c.scopeCompany]].map(([k, l]) => <button key={k} className="dsp-pill" data-dscope={k} aria-pressed={scope === k} onClick={() => setScope(k)} style={{ background: scope === k ? "#e5e7eb" : "transparent", border: "none", color: "#111827", borderRadius: 4, padding: "4px 10px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F }}>{l}</button>)}
        </div>
        <div role="group" style={{ display: "flex", gap: 2, background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
          {["week", "day"].map(g => <button key={g} className="dsp-pill" data-dgrain={g} aria-pressed={grain === g} onClick={() => setGrain(g)} style={{ background: grain === g ? "#e5e7eb" : "transparent", border: "none", color: "#111827", borderRadius: 4, padding: "4px 10px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F }}>{c[g]}</button>)}
        </div>
        {grain === "day" && wk && (<>
          <button className="dsp-pill" data-kpi="d-prev" disabled={i <= 0} onClick={() => setSel(weeks[i - 1].year_week)} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i <= 0 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i <= 0 ? "#9ca3af" : "#111827" }}>◀</button>
          <select data-kpi="d-week" value={wk.year_week} onChange={e => setSel(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff" }}>
            {weeks.map(w => <option key={w.year_week} value={w.year_week}>{w.year_week} · {dmy(weekStartIso(w.year_week))} – {dmy(weekEndIso(w.year_week))}</option>)}
          </select>
          <button className="dsp-pill" data-kpi="d-next" disabled={i >= weeks.length - 1} onClick={() => setSel(weeks[i + 1].year_week)} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i >= weeks.length - 1 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i >= weeks.length - 1 ? "#9ca3af" : "#111827" }}>▶</button>
        </>)}
        <span style={{ ...note, marginLeft: "auto" }}>{c.amazonUpdated}: {when((cols[cols.length - 1] || {}).row?.source_last_updated, lang)}</span>
      </div>
      {scope === "company" && <div style={{ ...note, marginBottom: 8 }}>{c.companyNote}</div>}
      <Status st={wkRows} c={c} />{grain === "day" && <Status st={dayRows} c={c} />}
      {(wkRows.state === "ready" && (grain === "week" || dayRows.state === "ready")) && (!cols.length ? <div style={{ ...card, ...note }}>{c.none}</div> : (
        <div style={{ ...card, overflowX: "auto" }}>
          <table data-kpi={`delivery-${grain}`} style={{ borderCollapse: "collapse", width: "100%" }}>
            <thead><tr><th style={{ ...th, ...left, position: "sticky", left: 0, background: "#ffffff" }}>{c.metric}</th>{cols.map(col => <th key={col.key} style={th}>{col.label}</th>)}</tr></thead>
            <tbody>{DELIVERY_ROWS.map(([k, field, fmt]) => field == null ? (
              <tr key={k}><td colSpan={cols.length + 1} style={{ ...td, ...left, background: "#f9fafb", fontWeight: 700, fontSize: 9, letterSpacing: 1, textTransform: "uppercase", color: "#6b7280" }}>{c[k]}</td></tr>
            ) : (
              <tr key={k} data-metric={field}><td style={{ ...td, ...left, position: "sticky", left: 0, background: "#ffffff" }}>{c[k]}</td>{cols.map(col => <td key={col.key} style={td}>{cell(col.row, field, fmt)}</td>)}</tr>
            ))}</tbody>
          </table>
        </div>
      ))}
    </>
  );
}

// ── Addetti alla consegna (réplica de «delivery_associate»: tabla por conductor, semanal y diaria; sólo ops/admin por RLS) ──
function DriversView({ station, rangeFrom, rangeTo, lang, c, isMobile }) {
  const [grain, setGrain] = useState("week");
  const [q, setQ] = useState("");
  // semanas de reporting del rango (dsp.reporting_weeks vía v_station_week: calendario Amazon dom–sáb, p. ej. 27/12/2026 → 2027-W1)
  const wkRows = useLoad(() => fetchStationWeeks(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const weeksAll = useMemo(() => (wkRows.data || []).map(w => w.year_week), [wkRows.data]);
  const [sel, setSel] = useState(null);
  const wk = weeksAll.includes(sel) ? sel : weeksAll[weeksAll.length - 1];
  const i = weeksAll.indexOf(wk);
  const days = useMemo(() => wk ? Array.from({ length: 7 }, (_, j) => { const d = new Date(weekStartIso(wk) + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + j); return d.toISOString().slice(0, 10); }) : [], [wk]);
  const [daySel, setDaySel] = useState(null);
  const day = days.includes(daySel) ? daySel : days[days.length - 1];
  const wrows = useLoad(() => wk && grain === "week" ? fetchDaWeekRows(station, wk) : [], [station, wk, grain]);
  const drows = useLoad(() => day && grain === "day" ? fetchDaDayRows(station, day) : [], [station, day, grain]);
  const st = wkRows.state !== "ready" ? wkRows : grain === "week" ? wrows : drows;
  const rows = (st.data || []).filter(r => !q || (r.da_name || r.transporter_id || "").toLowerCase().includes(q.toLowerCase()));
  const cols = grain === "week"
    ? [["da_name", c.driver], ["delivered", c.delivered], ["dispatched", c.dispatched], ["dcr", "DCR", "pct"], ["rts_all", c.rtsAll], ["dnr", c.qDnr], ["dnr_dpmo", c.mDnrDpmo], ["rts_all_pct", c.rtsPct, "pct"], ["rts_dpmo", c.rtsDpmo], ["pod_success_rate", c.podRate, "pct"]]
    : [["da_name", c.driver], ["delivered", c.delivered], ["dispatched", c.dispatched], ["delivery_success", c.delSuccess, "pct"], ["rts_all", c.rtsAll], ["dnr", c.qDnr], ["dnr_dpmo", c.mDnrDpmo], ["rts_all_pct", c.rtsPct, "pct"], ["rts_dpmo", c.rtsDpmo], ["pod_success_rate", c.podRate, "pct"]];
  const tot = f => rows.reduce((s, r) => s + Number(r[f] || 0), 0);
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <h3 style={{ ...h3, margin: 0, marginRight: 8 }}>{c.daTitle} · {station}</h3>
        <div role="group" style={{ display: "flex", gap: 2, background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
          {[["week", c.week], ["day", c.day]].map(([g, l]) => <button key={g} className="dsp-pill" data-dagrain={g} aria-pressed={grain === g} onClick={() => setGrain(g)} style={{ background: grain === g ? "#e5e7eb" : "transparent", border: "none", color: "#111827", borderRadius: 4, padding: "4px 10px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F }}>{l}</button>)}
        </div>
        <button className="dsp-pill" data-kpi="da-prev" disabled={i <= 0} onClick={() => setSel(weeksAll[i - 1])} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i <= 0 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i <= 0 ? "#9ca3af" : "#111827" }}>◀</button>
        <select data-kpi="da-week" value={wk || ""} onChange={e => setSel(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff" }}>
          {weeksAll.map(w => <option key={w} value={w}>{w} · {dmy(weekStartIso(w))} – {dmy(weekEndIso(w))}</option>)}
        </select>
        <button className="dsp-pill" data-kpi="da-next" disabled={i >= weeksAll.length - 1} onClick={() => setSel(weeksAll[i + 1])} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "4px 10px", cursor: i >= weeksAll.length - 1 ? "not-allowed" : "pointer", fontFamily: F, fontSize: 11, color: i >= weeksAll.length - 1 ? "#9ca3af" : "#111827" }}>▶</button>
        {grain === "day" && <select data-kpi="da-day" value={day || ""} onChange={e => setDaySel(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff" }}>{days.map(d => <option key={d} value={d}>{dmy(d)}</option>)}</select>}
        <input data-kpi="da-search" value={q} onChange={e => setQ(e.target.value)} placeholder={c.search} style={{ fontSize: 11, fontFamily: F, padding: "5px 8px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff", marginLeft: "auto", minWidth: 160 }} />
      </div>
      {grain === "day" && <div style={{ ...note, marginBottom: 8 }}>{c.delSuccessNote}</div>}
      <Status st={st} c={c} />
      {st.state === "ready" && (!rows.length ? <div style={{ ...card, ...note }}>{c.none}</div> : (
        <div style={{ ...card, overflowX: "auto" }}>
          <table data-kpi={`da-${grain}`} style={{ borderCollapse: "collapse", width: "100%" }}>
            <thead><tr>{cols.map(([k, l]) => <th key={k} style={k === "da_name" ? { ...th, ...left } : th}>{l}</th>)}</tr></thead>
            <tbody>
              {rows.map(r => <tr key={r.transporter_id}>{cols.map(([k, l, t]) => <td key={k} style={k === "da_name" ? { ...td, ...left } : td}>{k === "da_name" ? (r.da_name || r.transporter_id) : t === "pct" ? pct(r[k], lang) : num(r[k], lang)}</td>)}</tr>)}
              <tr style={{ background: "#f9fafb", fontWeight: 700 }}>{cols.map(([k, l, t]) => <td key={k} style={k === "da_name" ? { ...td, ...left } : td}>{k === "da_name" ? `${c.total} (${rows.length})` : t === "pct" || k.endsWith("dpmo") ? "" : num(tot(k), lang)}</td>)}</tr>
            </tbody>
          </table>
        </div>
      ))}
    </>
  );
}

// ── Report supplementari (réplica de «dsp_supp_reports»: lista semanal de informes; descarga con URL firmada; ops/admin) ──
function ReportsView({ station, rangeFrom, rangeTo, lang, c }) {
  const st = useLoad(() => fetchReports(station, rangeFrom, rangeTo), [station, rangeFrom, rangeTo]);
  const [busy, setBusy] = useState(null);
  const open = async r => { setBusy(r.storage_path); try { const u = await signedReportUrl(r.storage_path); window.open(u, "_blank", "noopener"); } catch (e) { alert(String(e.message || e)); } finally { setBusy(null); } };
  const size = b => b == null ? "—" : b < 1024 * 1024 ? `${num(b / 1024, lang, 0)} KB` : `${num(b / 1048576, lang, 1)} MB`;
  return (
    <>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <h3 style={{ ...h3, margin: 0 }}>{c.rTitle} · {station}</h3><span style={note}>{rangeFrom} → {rangeTo}</span>
      </div>
      <Status st={st} c={c} />
      {st.state === "ready" && (!(st.data || []).length ? <div style={{ ...card, ...note }}>{c.rNone}</div> : (
        <div style={{ ...card, overflowX: "auto" }}>
          <table data-kpi="reports" style={{ borderCollapse: "collapse", width: "100%" }}>
            <thead><tr><th style={{ ...th, ...left }}>{c.weekCol}</th><th style={{ ...th, ...left }}>{c.rName}</th><th style={{ ...th, ...left }}>{c.rCreated}</th><th style={th}>{c.rSize}</th><th style={{ ...th, ...left }}>{c.rSource}</th><th style={th}></th></tr></thead>
            <tbody>{st.data.map(r => (
              <tr key={`${r.year_week}|${r.dataset}|${r.name}`} data-report={r.name}>
                <td style={{ ...td, ...left }}><b>{r.year_week}</b></td><td style={{ ...td, ...left }}>{r.name}</td>
                <td style={{ ...td, ...left }}>{r.created_label || (r.created_at ? when(r.created_at, lang) : "—")}</td><td style={td}>{size(r.byte_size)}</td>
                <td style={{ ...td, ...left, ...note }}>{r.dataset.includes("quicksight") ? "QuickSight" : "Supp. reports"}</td>
                <td style={td}>{r.storage_path ? <button className="dsp-pill" disabled={busy === r.storage_path} onClick={() => open(r)} style={{ background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: "3px 10px", cursor: "pointer", fontFamily: F, fontSize: 10, fontWeight: 700 }}>{c.rDownload}</button> : <span style={note}>{c.rNotStored}</span>}</td>
              </tr>))}</tbody>
          </table>
        </div>
      ))}
    </>
  );
}

export default function ConsoleTab({ profile, stations, station, setStation, rangeFrom, rangeTo, lang, isMobile }) {
  const c = CT[lang] || CT.en;
  const [sub, setSub] = useState("overview");
  const canFin = roleAllows(profile, "finance"), canHrs = roleAllows(profile, "finance", "ops"), canDrivers = roleAllows(profile, "ops");
  const canDrv = canDrivers;
  const subs = [["overview", c.overview], ["quality", c.quality], ["delivery", c.delivery], canDrv && ["drivers", c.daPage], ["station", c.station], canFin && ["finance", c.finance], canHrs && ["hours", c.hours], canDrv && ["reports", c.reportsPage]].filter(Boolean);
  const active = subs.some(s => s[0] === sub) ? sub : "overview";
  if (!rangeFrom || !rangeTo) return <div style={{ ...card, ...note }}>{c.none}</div>;
  return (
    <div data-view="console">
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <select data-kpi="console-station" value={station} onChange={e => setStation(e.target.value)} style={{ fontSize: 11, fontWeight: 700, fontFamily: F, padding: "6px 10px", borderRadius: 6, border: "1px solid #e5e7eb", background: "#ffffff", color: "#111827" }}>
          {(stations.length ? stations : [{ code: station, service_area_name: station }]).map(s => <option key={s.code} value={s.code}>{s.code} · {s.service_area_name}{s.program ? ` (${s.program})` : ""}</option>)}
        </select>
        <div role="group" style={{ display: "flex", gap: 2, background: "#ffffff", border: "1px solid #e5e7eb", borderRadius: 6, padding: 2 }}>
          {subs.map(([k, l]) => <button key={k} className="dsp-pill" data-sub={k} aria-pressed={active === k} onClick={() => setSub(k)} style={{ background: active === k ? "#111827" : "transparent", border: "none", color: active === k ? "#ffffff" : "#4b5563", borderRadius: 4, padding: "5px 12px", cursor: "pointer", fontSize: 9, fontWeight: 700, fontFamily: F, letterSpacing: 0.5 }}>{l}</button>)}
        </div>
        <span style={{ ...note, marginLeft: isMobile ? 0 : "auto" }}>{c.source}</span>
      </div>
      {active === "overview" && <OverviewView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} isMobile={isMobile} canDrivers={canDrivers} />}
      {active === "quality" && <QualityView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} isMobile={isMobile} canDrivers={canDrivers} />}
      {active === "delivery" && <DeliveryView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} isMobile={isMobile} />}
      {active === "drivers" && canDrv && <DriversView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} isMobile={isMobile} />}
      {active === "reports" && canDrv && <ReportsView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} />}
      {active === "station" && <StationView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} isMobile={isMobile} />}
      {active === "finance" && (canFin ? <FinanceView station={station} lang={lang} c={c} /> : <div style={note}>{c.noAccess}</div>)}
      {active === "hours" && (canHrs ? <HoursView station={station} rangeFrom={rangeFrom} rangeTo={rangeTo} lang={lang} c={c} /> : <div style={note}>{c.noAccess}</div>)}
    </div>
  );
}
