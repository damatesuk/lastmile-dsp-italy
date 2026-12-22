-- Bloques facturables por día y tipo de servicio, derivados de las hojas de trabajo (regla validada con la factura W49 de DIT8, 22/12/2026):
--   cantidad facturada por tipo de bloque = nº de órdenes de trabajo SUBMITTED no suprimidas de ese tipo de servicio y duración
--   «FuelAllowance» (cantidad) = Σ km reembolsables de esas mismas órdenes (0,21 €/km)
-- La vista no calcula importes ni «horas aprobadas»: cuenta rutas y km por estado de la hoja y marca de supresión.
create or replace view dsp.v_billable_blocks_day with (security_invoker = true) as
select r.station, r.service_date, r.year_week, r.status, r.service_type_name, r.planned_minutes,
       count(*) as routes_total,
       count(*) filter (where coalesce(r.suppressed, false)) as routes_suppressed,
       count(*) filter (where not coalesce(r.suppressed, false)) as routes_billable,
       sum(r.planned_minutes) filter (where not coalesce(r.suppressed, false)) / 60.0 as billable_block_hours,
       sum(r.reimbursable_km) filter (where not coalesce(r.suppressed, false)) as reimbursable_km_billable,
       sum(r.reimbursable_km) as reimbursable_km_total,
       sum(r.shipments_planned) filter (where not coalesce(r.suppressed, false)) as shipments_planned_billable,
       max(r.retrieved_at) as retrieved_at
from dsp.worksheet_routes r
group by r.station, r.service_date, r.year_week, r.status, r.service_type_name, r.planned_minutes;
grant select on dsp.v_billable_blocks_day to authenticated;
