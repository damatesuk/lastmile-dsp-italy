# -*- coding: utf-8 -*-
"""Pagamenti → Fatture: tabla por pestaña y región, detalle de lote, detalle de factura, disputas, PDF + líneas."""
import datetime as dt
import json
import re

from ..artifacts import content_hash, sha256
from ..parsing import date_us, date_yyyymmdd, date_dmy_mon, epoch_ms_to_dt, pdf_text, parse_invoice_pdf_text
from ..session import ApiError

BASE = "/flexpayments/invoices"
# pestaña de la UI → (approvalStatus, status) — observado el 22/12/2026
TABS = {
    "AZIONE IN SOSPESO": ("PENDING_DSP_ACTION", "EMPTY"),
    "IN FASE DI REVISIONE": ("PENDING_AMZL_ACTION", "DISPUTED_V2"),
    "PRONTO PER IL PAGAMENTO": ("APPROVED", "READY_FOR_PAYMENT_V2"),
    "COMPLETATO": ("APPROVED", "PAID_V2"),
}


def fetch_regions(sess, store):
    data, body = sess.get_json(f"{BASE}/getAllRegionOfCurrentDSP")
    store.save("invoices.regions", None, "snapshot", "regions", {"path": f"{BASE}/getAllRegionOfCurrentDSP"}, body, row_count=len(data or []))
    return data or []


def fetch_table(sess, store, region_id, region_name=None):
    """Todas las pestañas de una región → [(tab, row)]; el filtro por estación se hace después sobre serviceArea."""
    out = []
    for tab, (appr, st) in TABS.items():
        params = {"approvalStatus": appr, "batchType": "EMPTY", "regionId": region_id, "status": st}
        data, body = sess.get_json(f"{BASE}/getDSPInvoiceViewTableByRegionAndStatus", params)
        rows = (data or {}).get("rows") or []
        store.save("invoices.table", None, "snapshot", f"{region_name or region_id}:{tab}", {"path": f"{BASE}/getDSPInvoiceViewTableByRegionAndStatus", "params": params}, body,
                   row_count=len(rows), outcome="ok" if rows else "empty")
        out.extend((tab, r) for r in rows)
    return out


def fetch_batch(sess, store, station, batch_id, draft_number, with_pdf=True):
    """Detalle de lote + detalle de factura + disputas + PDF (bytes) de un lote."""
    res = {"batch": None, "details": None, "disputes": None, "pdf": None, "pdf_rec": None}
    for key, path, params in (("batch", "getBatchDetails", {"batchId": batch_id}), ("details", "getInvoiceDetails", {"invoiceNumber": draft_number}),
                              ("disputes", "listDisputesFromMostRecentDraftOfBatch", {"batchId": batch_id})):
        try:
            data, body = sess.get_json(f"{BASE}/{path}", params)
            store.save(f"invoices.{path}", station, "batch", batch_id, {"path": f"{BASE}/{path}", "params": params}, body)
            res[key] = data
        except ApiError as e:
            store.save(f"invoices.{path}", station, "batch", batch_id, {"path": f"{BASE}/{path}", "params": params}, b"", http_status=e.status, outcome="error", note=str(e)[:200])
    if with_pdf and draft_number:
        params = {"draftInvoiceNumber": draft_number}
        try:
            status, body, headers = sess.get(f"{BASE}/getInvoiceDocument", params, expect="pdf")
            ok = body[:4] == b"%PDF"
            res["pdf"] = body if ok else None
            res["pdf_rec"] = store.save("invoices.getInvoiceDocument", station, "batch", draft_number, {"path": f"{BASE}/getInvoiceDocument", "params": params}, body, ext="pdf",
                                        content_type=headers.get("content-type"), outcome="ok" if ok else "error", note=None if ok else "no es un PDF")
        except ApiError as e:
            res["pdf_rec"] = store.save("invoices.getInvoiceDocument", station, "batch", draft_number, {"path": f"{BASE}/getInvoiceDocument", "params": params}, b"", http_status=e.status, outcome="error", note=str(e)[:200])
    return res


def _amount(s):
    """'26600.98 EUR' → (Decimal-like str, 'EUR')"""
    if not s:
        return None, None
    m = re.match(r"\s*(-?[\d.,]+)\s*([A-Z]{3})?", str(s))
    if not m:
        return None, None
    v = m.group(1).replace(",", "")
    return v, m.group(2)


def invoice_row(tab, r, batch=None, details=None, disputes=None, artifact_id=None, retrieved_at=None):
    """Fila de dsp.invoices a partir de la fila de tabla (+ detalles). Las fechas se validan contra batchPropertiesMap."""
    props = (r.get("batchPropertiesMap") or {}) | ((batch or {}).get("batchPropertiesMap") or {})
    inv_date_props = date_yyyymmdd(props.get("INVOICE_DATE"))
    inv_date_us = date_us(r.get("invoiceDate"))
    inv_date_epoch = epoch_ms_to_dt(r.get("invoiceDateInEpochMillis"))
    invoice_date = inv_date_props or (inv_date_epoch.astimezone(dt.timezone(dt.timedelta(hours=1))).date() if inv_date_epoch else inv_date_us)
    if inv_date_props and inv_date_us and inv_date_props != inv_date_us:
        pass  # la tabla muestra MM/DD/YYYY; manda INVOICE_DATE del lote; el texto original se conserva en invoice_date_raw
    amount, cur = _amount(r.get("amount"))
    if details and (details.get("draftInvoiceDetails") or {}).get("amount"):
        a = details["draftInvoiceDetails"]["amount"]
        amount, cur = str(a.get("amount")), a.get("unit") or cur
    dd = (details or {}).get("draftInvoiceDetails") or {}
    row = {
        "batch_id": r.get("batchId"), "draft_invoice_number": r.get("draftInvoiceNumber"),
        "batch_version": int(dd.get("batchVersion")) if dd.get("batchVersion") else ((batch or {}).get("version")),
        "amzl_unique_id": r.get("amzlUniqueId"), "final_invoice_number": (batch or {}).get("finalInvoiceNumber"),
        "tax_invoice_number": r.get("taxInvoiceNumber") or (batch or {}).get("taxInvoiceNumber"), "dsp_invoice_number": r.get("dspInvoiceNumber"),
        "station": r.get("serviceArea"), "service_area_id": (batch or {}).get("serviceArea"), "tenant_id": r.get("tenantId") or (batch or {}).get("tenantId"),
        "invoice_type": r.get("invoiceType") or (batch or {}).get("batchType"), "drafting_flow": r.get("invoiceDraftingFlow") or (batch or {}).get("batchDraftingFlow"),
        "display_label": (batch or {}).get("displayLabel"),
        "invoice_date": invoice_date.isoformat() if invoice_date else None, "invoice_date_raw": r.get("invoiceDate"), "invoice_date_epoch_ms": r.get("invoiceDateInEpochMillis"),
        "invoice_week": int(props["INVOICE_WEEK"]) if props.get("INVOICE_WEEK") else None,
        "service_period_start": (date_yyyymmdd(props.get("SERVICE_PERIOD_START_DATE")) or dt.date.min).isoformat() if props.get("SERVICE_PERIOD_START_DATE") else None,
        "service_period_end": date_yyyymmdd(props.get("SERVICE_PERIOD_END_DATE")).isoformat() if props.get("SERVICE_PERIOD_END_DATE") else None,
        "service_period_start_v2": date_yyyymmdd(props.get("SERVICE_PERIOD_START_DATE_V2")).isoformat() if props.get("SERVICE_PERIOD_START_DATE_V2") else None,
        "service_period_end_v2": date_yyyymmdd(props.get("SERVICE_PERIOD_END_DATE_V2")).isoformat() if props.get("SERVICE_PERIOD_END_DATE_V2") else None,
        "service_period_label": r.get("servicePeriodFull") or r.get("servicePeriod"),
        "amount": amount, "currency": cur or r.get("currencyUnit"),
        "workflow_tab": tab, "approval_status": r.get("approvalStatus") or (batch or {}).get("approvalStatus"), "status": r.get("status") or (batch or {}).get("status"),
        "govt_approval_status": dd.get("govtApprovalStatus"),
        # paymentDate de la tabla = fecha pagada si PAID_V2; si está pendiente es la fecha PREVISTA (nunca se registra como pago)
        "payment_date": date_dmy_mon(r.get("paymentDate")).isoformat() if date_dmy_mon(r.get("paymentDate")) and (r.get("status") or "") == "PAID_V2" else None,
        "payment_date_raw": r.get("paymentDate"),
        "expected_payment_date": date_dmy_mon(r.get("paymentDate")).isoformat() if date_dmy_mon(r.get("paymentDate")) and (r.get("status") or "") != "PAID_V2" else None,
        "dispute_due_date": date_dmy_mon(r.get("disputeDueDate")).isoformat() if date_dmy_mon(r.get("disputeDueDate")) else None,
        "dispute_due_epoch_ms": r.get("disputeDueDateInEpochMillis"), "dispute_window_status": r.get("disputeWindowStatus"),
        "creation_date": epoch_ms_to_dt(dd.get("creationDate")).isoformat() if dd.get("creationDate") else None,
        "resolution_date": epoch_ms_to_dt(dd.get("resolutionDate")).isoformat() if dd.get("resolutionDate") else None,
        "table_payload": r, "batch_payload": batch, "details_payload": details, "disputes_payload": disputes,
    }
    row["content_hash"] = content_hash({"t": r, "b": batch, "d": details, "x": disputes})
    if artifact_id:
        row["artifact_id"] = artifact_id
    if retrieved_at:
        row["retrieved_at"] = retrieved_at
    return row


def status_observation(row, observed_at, artifact_id=None):
    return {"batch_id": row["batch_id"], "observed_at": observed_at, "workflow_tab": row["workflow_tab"], "approval_status": row["approval_status"],
            "status": row["status"], "govt_approval_status": row["govt_approval_status"], "payment_date": row["payment_date"], "amount": row["amount"],
            "currency": row["currency"], "artifact_id": artifact_id}


def document_and_lines(row, pdf_bytes, artifact_id=None):
    """→ (documento, líneas, nota) — las líneas no reconocidas se conservan en la nota de parseo (nunca se descartan en silencio)."""
    doc = {"batch_id": row["batch_id"], "draft_invoice_number": row["draft_invoice_number"], "sha256": sha256(pdf_bytes), "byte_size": len(pdf_bytes), "artifact_id": artifact_id, "parsed": False}
    lines = []
    try:
        text = pdf_text(pdf_bytes)
        p = parse_invoice_pdf_text(text)
        for i, l in enumerate(p["summary"], 1):
            lines.append({"batch_id": row["batch_id"], "draft_invoice_number": row["draft_invoice_number"], "section": "summary", "line_no": i,
                          "description": l["description"], "quantity": l["quantity"], "unit_price": l["unit_price"], "tax_rate": l.get("tax_rate"),
                          "net_amount": l.get("net_amount"), "tax_amount": l.get("tax_amount"), "total_amount": l.get("total_amount"), "raw": l["raw"], "currency": row.get("currency") or "EUR"})
        for i, l in enumerate(p["detail"], 1):
            lines.append({"batch_id": row["batch_id"], "draft_invoice_number": row["draft_invoice_number"], "section": "detail", "line_no": i,
                          "service_date": l["service_date"].isoformat(), "description": l["description"], "quantity": l["quantity"], "unit_price": l["unit_price"],
                          "tax_rate": l["tax_rate"], "net_amount": l["net_amount"], "tax_amount": l.get("tax_amount"), "total_amount": l["total_amount"], "raw": l["raw"], "currency": row.get("currency") or "EUR"})
        doc["parsed"] = bool(lines)
        # conciliación: suma de totales de línea vs total impreso vs importe de la consola (se registran las tres cifras; no se corrige ninguna)
        sum_summary = round(sum(float(l["total_amount"] or 0) for l in p["summary"]), 2)
        sum_detail = round(sum(float(l["total_amount"] or 0) for l in p["detail"]), 2)
        printed = p["totals"].get("importo totale")
        console_amt = float(row["amount"]) if row.get("amount") not in (None, "") else None
        recon = {"sum_summary_totals": sum_summary, "sum_detail_totals": sum_detail, "pdf_importo_totale": printed, "pdf_importo_dovuto": p["totals"].get("importo dovuto"),
                 "console_amount": console_amt,
                 "diff_console_vs_pdf_total": round(console_amt - printed, 2) if console_amt is not None and printed is not None else None,
                 "diff_console_vs_sum_summary": round(console_amt - sum_summary, 2) if console_amt is not None else None}
        doc["parse_note"] = json.dumps({"totals": p["totals"], "reconciliation": recon, "unparsed": p["unparsed"][:40], "raw_lines": p["raw_lines"]}, ensure_ascii=False)
    except Exception as e:  # noqa: BLE001
        doc["parse_note"] = f"error: {e}"
    return doc, lines
