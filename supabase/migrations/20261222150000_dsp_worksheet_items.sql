-- Elementos de la hoja de trabajo Harmony que no son órdenes de trabajo (observado en DIT8 el 22/12/2026):
--   DSP_SCHEDULING_AGREEMENT: acuerdo de bloque por tipo de servicio (duración planificada)
--   SHIPMENT_BY_SERVICE: envíos entregados y elegibles para pago por tipo de servicio y programa (base del pago por paquete)
create table if not exists dsp.worksheet_items (
  station text not null references dsp.stations(code),
  service_date date not null, year_week text not null references dsp.reporting_weeks(year_week),
  worksheet_id text not null, item_type text not null, service_type_id text not null default '',
  provider_id text,                                -- dspProviderId | providerId (DSP, no conductor)
  service_type_name text, program_type text, status text, suppressed boolean, version int,
  planned_duration interval, planned_minutes int,
  delivered_shipments int, delivered_shipments_swa int, payment_eligible_delivered int, payment_eligible_pickup int,
  program_eligible_for_payment boolean, package_total int,
  source_last_updated timestamptz, payload jsonb not null, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, service_date, worksheet_id, item_type, service_type_id)
);
alter table dsp.worksheet_items enable row level security;
create policy "ws items: ops/finance" on dsp.worksheet_items for select to authenticated using (dsp.has_role('ops','finance') and dsp.can_see_station(station));
grant select on dsp.worksheet_items to authenticated;
grant all on dsp.worksheet_items to service_role;
-- Vista diaria de pago por paquete (sin importes): envíos elegibles por día y tipo de servicio
create or replace view dsp.v_shipments_by_service_day with (security_invoker = true) as
select station, service_date, year_week, service_type_name, program_type, status,
       sum(delivered_shipments) as delivered_shipments, sum(payment_eligible_delivered) as payment_eligible_delivered,
       sum(payment_eligible_pickup) as payment_eligible_pickup, sum(package_total) as package_total, max(retrieved_at) as retrieved_at
from dsp.worksheet_items where item_type = 'SHIPMENT_BY_SERVICE'
group by station, service_date, year_week, service_type_name, program_type, status;
grant select on dsp.v_shipments_by_service_day to authenticated;
