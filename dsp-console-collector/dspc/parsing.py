# -*- coding: utf-8 -*-
"""Parsers puros (sin red): filas tableData, fechas de cada origen, duraciones, CSV del ZIP semanal, líneas del PDF de factura."""
import csv
import datetime as dt
import io
import re
import zipfile

MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}


# ── getData / tableData ──
def table_rows(payload):
    """{tableData: {<table>: {rows: ['{json}', …]}}} → {table: [dict, …]}"""
    out = {}
    for name, t in ((payload or {}).get("tableData") or {}).items():
        rows = []
        for r in (t or {}).get("rows") or []:
            if isinstance(r, str):
                import json
                r = json.loads(r)
            rows.append(r)
        out[name] = rows
    return out


# ── fechas ──
def date_yyyymmdd(s):
    """'20261205' → date"""
    if not s:
        return None
    s = str(s)
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def date_us(s):
    """Fatture muestra 'MM/DD/YYYY' ('12/05/2026' = 5 de diciembre). Se valida contra batchPropertiesMap.INVOICE_DATE cuando existe."""
    if not s:
        return None
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s.strip())
    if not m:
        return None
    mo, d, y = map(int, m.groups())
    return dt.date(y, mo, d)


def date_dmy_mon(s):
    """'17-Dec-2026' → date"""
    if not s:
        return None
    m = re.fullmatch(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})", s.strip())
    if not m:
        return None
    d, mon, y = m.groups()
    return dt.date(int(y), MONTHS[mon.title()], int(d))


def epoch_ms_to_dt(ms):
    if ms in (None, "", 0):
        return None
    return dt.datetime.fromtimestamp(int(ms) / 1000, tz=dt.timezone.utc)


def iso_dt(s):
    if not s:
        return None
    s = str(s)
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    # recorta nanosegundos a microsegundos
    s = re.sub(r"(\.\d{6})\d+", r"\1", s)
    return dt.datetime.fromisoformat(s)


def week_key_from_data_date(s):
    """'2026-W50' se mantiene; '2026-50' (safety.date) → '2026-W50'"""
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-W?(\d{1,2})", s)
    return f"{m.group(1)}-W{int(m.group(2))}" if m else s


# ── duraciones ──
def iso_duration_minutes(s):
    """'PT4H' → 240, 'PT3H30M' → 210, 'PT45M' → 45"""
    if not s:
        return None
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", s)
    if not m:
        return None
    d, h, mi, sec = (int(x) if x else 0 for x in m.groups())
    return d * 1440 + h * 60 + mi + (1 if sec >= 30 else 0)


def italian_duration_minutes(s):
    """'3 ora' → 180, '4 ora' → 240, '2 ore 30 minuti' / '2,5 ora' → 150"""
    if not s:
        return None
    s = s.strip().lower().replace(",", ".")
    m = re.match(r"(\d+(?:\.\d+)?)\s*or[ae](?:\s*(\d+)\s*min)?", s)
    if m:
        return int(round(float(m.group(1)) * 60)) + (int(m.group(2)) if m.group(2) else 0)
    m = re.match(r"(\d+)\s*min", s)
    return int(m.group(1)) if m else None


# ── ZIP semanal de Harmony ──
MEMBER_KEYS = [("Unplanned Delay Weekly Report", "unplanned_delay"), ("Package Report", "package_report"),
               ("Service Details Report", "service_details"), ("Weekly Report", "weekly_report")]


def member_key(name):
    for needle, key in MEMBER_KEYS:   # el orden importa: 'Weekly Report' también aparece en 'Unplanned Delay Weekly Report'
        if needle in name:
            return key
    return "other"


def read_weekly_zip(data: bytes):
    """ZIP → [{member, key, sunday, header:[…], rows:[dict…]}]"""
    out = []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            text = z.read(info).decode("utf-8-sig", "replace")
            rows = list(csv.DictReader(io.StringIO(text)))
            header = rows[0].keys() if rows else next(csv.reader(io.StringIO(text)), [])
            m = re.search(r"(\d{4}-\d{2}-\d{2})", info.filename)
            out.append({"member": info.filename, "key": member_key(info.filename), "sunday": m.group(1) if m else None,
                        "header": list(header), "rows": rows, "bytes": info.file_size})
    return out


# ── PDF de factura (Apache FOP): líneas de resumen y de detalle ──
NUM = r"-?\d+(?:[.,]\d{3})*(?:[.,]\d{1,4})?"


def _num(s):
    if s is None:
        return None
    s = s.strip()
    if not s:
        return None
    # formato IT 1.234,56 o EN 1,234.56
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})*,\d+", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"-?\d{1,3}(,\d{3})*\.\d+", s) or re.fullmatch(r"-?\d+(\.\d+)?", s):
        s = s.replace(",", "")
    elif re.fullmatch(r"-?\d+,\d+", s):
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_invoice_pdf_text(text):
    """Extrae las líneas del PDF de factura de Amazon (formato observado en DIT8 el 22/12/2026, números en formato italiano):
      cabecera resumen  «Descrizione Quantità Prezzo (€) Importo IVA (€) Totale (€)»
      línea resumen     <descripción> <cantidad> <precio> <importe IVA> <total>
      totales           «Sub-totale (€) n», «Importo IVA (€) n», «Importo totale (€) n», «Importo dovuto: n €»
      cabecera detalle  «Data Descrizione Quantità Prezzo (€) Tasse Rateo Importo IVA (€) Totale (€)»
      línea detalle     <dd/mm/yyyy> <descripción> <cantidad> <precio> VAT 22 22% <importe IVA> <total>
    El neto se deriva como total − IVA (no se imprime). Las líneas que no encajan van a 'unparsed' (nunca se descartan en silencio).
    Devuelve {'summary', 'detail', 'totals', 'unparsed', 'raw_lines'}."""
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    summary, detail, unparsed = [], [], []
    totals = {}
    section = None
    pct_num = r"(" + NUM + r")\s*%"
    for l in lines:
        low = l.lower()
        if low.startswith("riepilogo") or low.startswith("descrizione quantità") or low.startswith("descrizione quantita"):
            section = "summary"
            continue
        if low.startswith("dettagli") or low.startswith("dettaglio") or low.startswith("data descrizione"):
            section = "detail"
            continue
        m_tot = re.match(r"^(sub-?totale|subtotale|imponibile|importo iva|totale iva|iva|importo totale|importo dovuto|totale)\s*(?:\(€\))?\s*[:\s]\s*(?:€\s*)?(" + NUM + r")\s*(?:€)?$", low)
        if m_tot:
            key = m_tot.group(1).replace("sub-totale", "subtotale")
            totals[key] = _num(m_tot.group(2))
            continue
        if section == "detail":
            # «… <cantidad> <precio> VAT 22 22% <IVA> <total>»: el código de impuesto (VAT 22) es opcional; la tasa lleva %
            m = re.match(r"^(\d{2}/\d{2}/\d{4})\s+(.+?)\s+(" + NUM + r")\s+(" + NUM + r")\s+(?:[A-Za-z]+\s+\S+\s+)?" + pct_num + r"\s+(" + NUM + r")\s+(" + NUM + r")$", l)
            if m:
                d, desc, qty, price, tax_rate, vat, total = m.groups()
                vat_v, total_v = _num(vat), _num(total)
                detail.append({"service_date": dt.datetime.strptime(d, "%d/%m/%Y").date(), "description": desc.strip(), "quantity": _num(qty),
                               "unit_price": _num(price), "tax_rate": _num(tax_rate), "tax_amount": vat_v,
                               "net_amount": round(total_v - vat_v, 2) if total_v is not None and vat_v is not None else None, "total_amount": total_v, "raw": l})
                continue
        if section == "summary":
            m = re.match(r"^(.+?)\s+(" + NUM + r")\s+(" + NUM + r")\s+(" + NUM + r")\s+(" + NUM + r")$", l)
            if m:
                desc, qty, price, vat, total = m.groups()
                vat_v, total_v = _num(vat), _num(total)
                summary.append({"description": desc.strip(), "quantity": _num(qty), "unit_price": _num(price), "tax_amount": vat_v, "total_amount": total_v,
                                "net_amount": round(total_v - vat_v, 2) if total_v is not None and vat_v is not None else None, "tax_rate": None, "raw": l})
                continue
        if section:
            unparsed.append(l)
    return {"summary": summary, "detail": detail, "totals": totals, "unparsed": unparsed, "raw_lines": len(lines)}


def pdf_text(data: bytes):
    """Texto del PDF con pdfplumber (layout) o pypdf como respaldo."""
    try:
        import pdfplumber
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            return "\n".join((p.extract_text(layout=False) or "") for p in pdf.pages)
    except Exception:  # noqa: BLE001
        from pypdf import PdfReader
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
