-- Filas de los conjuntos de datos de la consola a su grano nativo (getData), para las páginas Qualità/Sicurezza:
-- una fila por (estación, dataset, periodo, clave de fila). Los datasets por conductor (da_*) quedan restringidos a ops/admin.
create table if not exists dsp.perf_rows (
  station text not null references dsp.stations(code),
  dataset text not null,                           -- dsp_station_daily_quality | dsp_daily_rts | da_dsp_weekly_rts_deep_dive | …
  grain text not null check (grain in ('day','week')),
  period_key text not null,                        -- '2026-12-08' | '2026-W50'
  row_key text not null default '',                -- transporter_id para datasets da_*, '' para los de estación
  year_week text not null references dsp.reporting_weeks(year_week),
  service_date date,
  source_last_updated timestamptz,
  payload jsonb not null, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, dataset, period_key, row_key)
);
create index if not exists perf_rows_lookup_idx on dsp.perf_rows (station, dataset, year_week, service_date);
alter table dsp.perf_rows enable row level security;
create policy "perf rows: station" on dsp.perf_rows for select to authenticated using (dsp.can_see_station(station) and (dataset not like 'da\_%' or dsp.has_role('ops')));
grant select on dsp.perf_rows to authenticated;
grant all on dsp.perf_rows to service_role;

-- Calidad diaria de estación (dsp_station_daily_quality): DCR, DNR, DC DPMO, contactos (CC)
create or replace view dsp.v_station_quality_day with (security_invoker = true) as
select station, service_date, year_week,
       (payload->>'dcr_metric')::numeric as dcr, (payload->>'dnr')::int as dnr, (payload->>'dnr_dpmo_metric')::int as dnr_dpmo, (payload->>'dc_dpmo')::int as dc_dpmo,
       (payload->>'cc_metric')::numeric as cc, (payload->>'contacts')::int as contacts, (payload->>'contact_opportunity')::int as contact_opportunity, (payload->>'contact_miss')::int as contact_miss,
       (payload->>'pod_metric')::numeric as pod, (payload->>'delivered')::int as delivered, (payload->>'dispatched')::int as dispatched,
       (payload->>'ndnr_dpmo')::int as ndnr_dpmo, (payload->>'dsc_dpmo')::int as dsc_dpmo, (payload->>'cdf_dpmo')::int as cdf_dpmo,
       source_last_updated, retrieved_at, payload
from dsp.perf_rows where dataset = 'dsp_station_daily_quality';
-- Motivos de devolución a estación por día (dsp_daily_rts)
create or replace view dsp.v_station_rts_day with (security_invoker = true) as
select station, service_date, year_week,
       (payload->>'rts_all')::int as rts_all, (payload->>'rts_all_controllable')::int as rts_all_controllable, (payload->>'rts_all_exempted')::int as rts_all_exempted,
       (payload->>'rescued_pkgs')::int as rescued_pkgs, (payload->>'transferred_out')::int as transferred_out,
       (payload->>'rts_business_closed')::int as rts_business_closed, (payload->>'rts_customer_unavailable')::int as rts_customer_unavailable,
       (payload->>'rts_address_not_found')::int as rts_address_not_found, (payload->>'rts_no_secure_location')::int as rts_no_secure_location,
       (payload->>'rts_inaccessible_delivery_location')::int as rts_inaccessible_delivery_location, (payload->>'rts_oodt')::int as rts_oodt,
       (payload->>'rts_damaged')::int as rts_damaged, (payload->>'rts_otp_not_available')::int as rts_otp_not_available, (payload->>'rts_unsafe_due_to_dog')::int as rts_unsafe_due_to_dog,
       (payload->>'rts_locker_issue')::int as rts_locker_issue, (payload->>'rts_bad_weather')::int as rts_bad_weather, (payload->>'rts_rescheduled_by_customer')::int as rts_rescheduled_by_customer,
       (payload->>'rts_object_missing')::int as rts_object_missing, (payload->>'rts_other_category')::int as rts_other_category,
       source_last_updated, retrieved_at, payload
from dsp.perf_rows where dataset = 'dsp_daily_rts';
grant select on dsp.v_station_quality_day, dsp.v_station_rts_day to authenticated;
