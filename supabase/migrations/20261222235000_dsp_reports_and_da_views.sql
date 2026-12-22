-- Página «Report supplementari» (dsp_supp_reports): informes semanales descargables por estación → dsp.station_reports
-- (ficheros en el bucket privado dsp-raw bajo reports/<estación>/<semana>/<nombre>; lectura por ops/admin con URL firmada).
-- Página «Addetti alla consegna» (delivery_associate): vistas por conductor y día / semana sobre dsp.perf_rows (+ da_week_metrics).

create table if not exists dsp.station_reports (
  station text not null references dsp.stations(code),
  year_week text not null references dsp.reporting_weeks(year_week),
  dataset text not null,                      -- dsp_station_weekly_supp_reports | dsp_station_weekly_quicksight_reports
  name text not null,
  created_at timestamptz, created_label text, -- formattedCreationDate tal cual lo muestra la consola
  sha256 text, byte_size int, content_type text, storage_path text, download_status text,
  source_last_updated timestamptz, payload jsonb not null default '{}'::jsonb, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, year_week, dataset, name)
);
alter table dsp.station_reports enable row level security;
create policy "reports: ops" on dsp.station_reports for select to authenticated using (dsp.has_role('ops') and dsp.can_see_station(station));
grant select on dsp.station_reports to authenticated;
grant all on dsp.station_reports to service_role;

-- Storage: los ficheros de informes los leen ops/admin (el dashboard pide una URL firmada); el resto del bucket sigue privado.
create policy "dsp-raw reports: ops read" on storage.objects for select to authenticated
  using (bucket_id = 'dsp-raw' and name like 'reports/%' and dsp.has_role('ops'));

-- Conductores por día (da_dsp_station_daily_supplemental_quality; campos verificados en vivo el 22/12/2026)
create or replace view dsp.v_da_day with (security_invoker = true) as
select station, service_date, year_week, row_key as transporter_id, payload->>'da_name' as da_name,
       (payload->>'delivered')::int as delivered, (payload->>'dispatched')::int as dispatched, (payload->>'delivery_success')::numeric as delivery_success,
       (payload->>'dnr')::int as dnr, (payload->>'dnr_dpmo')::int as dnr_dpmo,
       (payload->>'return_to_station_all')::int as rts_all, (payload->>'rts_all_percent')::numeric as rts_all_pct, (payload->>'rts_dpmo')::int as rts_dpmo,
       (payload->>'pod_success_rate')::numeric as pod_success_rate, (payload->>'pod_success')::int as pod_success, (payload->>'pod_opportunity')::int as pod_opportunity,
       (payload->>'return_to_station_bc')::int as rts_bc, (payload->>'return_to_station_cu')::int as rts_cu, (payload->>'return_to_station_nsl')::int as rts_nsl,
       (payload->>'return_to_station_oodt')::int as rts_oodt, (payload->>'return_to_station_uta')::int as rts_uta, (payload->>'return_to_station_utl')::int as rts_utl,
       (payload->>'rts_other')::int as rts_other, (payload->>'transferred_out')::int as transferred_out,
       source_last_updated, retrieved_at
from dsp.perf_rows where dataset = 'da_dsp_station_daily_supplemental_quality';

-- Conductores por semana: suplemental semanal (volúmenes, RTS, POD) + da_week_metrics (DCR, CC, CDF… de la tabla de calidad)
create or replace view dsp.v_da_week with (security_invoker = true) as
select p.station, p.period_key as year_week, p.row_key as transporter_id, coalesce(p.payload->>'da_name', m.da_name) as da_name,
       coalesce((p.payload->>'delivered')::int, m.delivered) as delivered, coalesce((p.payload->>'dispatched')::int, m.dispatched) as dispatched,
       (p.payload->>'delivery_success')::numeric as delivery_success, m.dcr, m.pod, m.cc, m.cdf_dpmo, m.dsc_dpmo,
       coalesce((p.payload->>'dnr')::int, m.dnr) as dnr, coalesce((p.payload->>'dnr_dpmo')::int, m.dnr_dpmo) as dnr_dpmo,
       (p.payload->>'return_to_station_all')::int as rts_all, (p.payload->>'rts_all_percent')::numeric as rts_all_pct, (p.payload->>'rts_dpmo')::int as rts_dpmo,
       (p.payload->>'pod_success_rate')::numeric as pod_success_rate, (p.payload->>'pod_success')::int as pod_success, (p.payload->>'pod_opportunity')::int as pod_opportunity,
       (p.payload->>'return_to_station_bc')::int as rts_bc, (p.payload->>'return_to_station_cu')::int as rts_cu, (p.payload->>'return_to_station_nsl')::int as rts_nsl,
       (p.payload->>'return_to_station_oodt')::int as rts_oodt, (p.payload->>'return_to_station_uta')::int as rts_uta, (p.payload->>'return_to_station_utl')::int as rts_utl,
       (p.payload->>'rts_other')::int as rts_other, (p.payload->>'transferred_out')::int as transferred_out,
       p.source_last_updated, p.retrieved_at
from dsp.perf_rows p
left join dsp.da_week_metrics m on m.station = p.station and m.year_week = p.period_key and m.transporter_id = p.row_key
where p.dataset = 'da_dsp_station_weekly_supplemental_quality';

-- Motivos RTS por conductor y día (da_dsp_daily_rts) — mismos campos rts_* que dsp_daily_rts
create or replace view dsp.v_da_rts_day with (security_invoker = true) as
select station, service_date, year_week, row_key as transporter_id, payload->>'da_name' as da_name,
       (payload->>'rts_all')::int as rts_all, (payload->>'rts_all_controllable')::int as rts_all_controllable, (payload->>'rts_all_exempted')::int as rts_all_exempted,
       payload, source_last_updated, retrieved_at
from dsp.perf_rows where dataset = 'da_dsp_daily_rts';

grant select on dsp.v_da_day, dsp.v_da_week, dsp.v_da_rts_day to authenticated;
