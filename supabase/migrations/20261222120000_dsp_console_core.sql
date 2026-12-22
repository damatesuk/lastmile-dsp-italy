-- DSP Console (logistics.amazon.it/dspconsolev2) → Supabase — núcleo del esquema `dsp`
-- Convenciones: una fila por hecho de origen a su grano nativo; claves idempotentes; hash de contenido;
-- estado de origen conservado; el nivel conductor y las finanzas quedan restringidos por RLS.
create schema if not exists dsp;
grant usage on schema dsp to authenticated, service_role;

-- ── Roles de la app (reutilizados por el dashboard): admin > finance / ops > viewer ──
create table if not exists dsp.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  email text not null,
  role text not null default 'viewer' check (role in ('admin','finance','ops','viewer')),
  stations text[] not null default '{}',          -- vacío = todas las estaciones
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table dsp.profiles enable row level security;
drop policy if exists "profiles: own row" on dsp.profiles; create policy "profiles: own row" on dsp.profiles for select to authenticated using (user_id = auth.uid());

create or replace function dsp.role() returns text language sql stable security definer set search_path = dsp, public as
$$ select coalesce((select role from dsp.profiles where user_id = auth.uid()), 'none') $$;
create or replace function dsp.has_role(variadic roles text[]) returns boolean language sql stable as
$$ select dsp.role() = any(roles) or dsp.role() = 'admin' $$;
create or replace function dsp.can_see_station(st text) returns boolean language sql stable security definer set search_path = dsp, public as
$$ select exists (select 1 from dsp.profiles p where p.user_id = auth.uid() and (cardinality(p.stations) = 0 or st = any(p.stations))) $$;

-- ── Registro de estaciones / áreas de servicio ──
create table if not exists dsp.stations (
  code text primary key,                           -- DIT8
  service_area_id uuid not null unique,
  service_area_name text not null,                 -- "Rome (DIT8) - AMZL"
  region_id uuid, region_name text,
  operating_entity text, program text, time_zone text not null default 'Europe/Rome',
  dsp_code text not null default 'LSRL', dsp_id uuid, provider_id text,
  active boolean not null default true,
  first_service_date date,
  updated_at timestamptz not null default now()
);
alter table dsp.stations enable row level security;
drop policy if exists "stations: read" on dsp.stations; create policy "stations: read" on dsp.stations for select to authenticated using (true);

-- ── Periodos de reporting (semana Amazon dom–sáb en Europe/Rome) ──
create table if not exists dsp.reporting_weeks (
  year_week text primary key,                      -- '2026-W50'
  year int not null, week int not null,
  starts_on date not null, ends_on date not null,  -- domingo .. sábado
  unique (year, week)
);
alter table dsp.reporting_weeks enable row level security;
drop policy if exists "weeks: read" on dsp.reporting_weeks; create policy "weeks: read" on dsp.reporting_weeks for select to authenticated using (true);
create or replace function dsp.week_of(d date) returns text language plpgsql immutable as $$
declare y int := extract(year from d)::int; w1 date; n int;
begin
  -- W1 = semana dom–sáb que contiene el 1 de enero (misma regla que el dashboard: scSunday)
  w1 := make_date(y, 1, 1) - extract(dow from make_date(y, 1, 1))::int;
  if make_date(y + 1, 1, 1) - extract(dow from make_date(y + 1, 1, 1))::int <= d then y := y + 1; w1 := make_date(y, 1, 1) - extract(dow from make_date(y, 1, 1))::int; end if;
  n := ((d - w1) / 7) + 1;
  return y || '-W' || n;
end $$;
create or replace function dsp.fill_weeks(from_date date, to_date date) returns int language plpgsql as $$
declare d date := from_date - extract(dow from from_date)::int; c int := 0; yw text;
begin
  while d <= to_date loop
    yw := dsp.week_of(d);
    insert into dsp.reporting_weeks(year_week, year, week, starts_on, ends_on)
      values (yw, split_part(yw, '-W', 1)::int, split_part(yw, '-W', 2)::int, d, d + 6)
      on conflict (year_week) do nothing;
    c := c + 1; d := d + 7;
  end loop; return c;
end $$;

-- ── Ejecuciones del colector y artefactos de origen ──
create table if not exists dsp.import_runs (
  id uuid primary key default gen_random_uuid(),
  command text not null,                           -- backfill | sync | discover | reconcile
  args jsonb not null default '{}',
  started_at timestamptz not null default now(), finished_at timestamptz,
  status text not null default 'running' check (status in ('running','succeeded','failed','needs_login','partial')),
  summary jsonb not null default '{}', error text,
  host text, collector_version text
);
create table if not exists dsp.source_artifacts (
  id uuid primary key default gen_random_uuid(),
  run_id uuid references dsp.import_runs(id) on delete set null,
  source_key text not null,                        -- performance.dsp_station_weekly_quality | harmony.worksheets | invoices.table | …
  station text references dsp.stations(code),
  period_kind text not null check (period_kind in ('week','day','range','snapshot','batch')),
  period_key text,                                 -- '2026-W50' | '2026-12-21' | '2026-W46..2026-W51' | batchId
  request jsonb not null default '{}',             -- endpoint + parámetros (sin cookies)
  http_status int, content_type text, byte_size int, sha256 text not null,
  storage_path text,                               -- bucket privado dsp-raw (opcional)
  row_count int, retrieved_at timestamptz not null default now(),
  outcome text not null default 'ok' check (outcome in ('ok','empty','error','needs_login','unavailable')),
  note text
);
create index if not exists source_artifacts_key_idx on dsp.source_artifacts (source_key, station, period_key, retrieved_at desc);
alter table dsp.import_runs enable row level security; alter table dsp.source_artifacts enable row level security;
drop policy if exists "runs: ops read" on dsp.import_runs; create policy "runs: ops read" on dsp.import_runs for select to authenticated using (dsp.has_role('ops','finance','viewer'));
drop policy if exists "artifacts: ops read" on dsp.source_artifacts; create policy "artifacts: ops read" on dsp.source_artifacts for select to authenticated using (dsp.has_role('ops','finance','viewer'));

-- ── Manifiesto de informes y métricas ──
create table if not exists dsp.metric_manifest (
  metric_key text primary key,                     -- e.g. performance.dsp_station_weekly_quality.dcr_metric
  source_key text not null, field text not null,
  portal_label text, unit text, grain text, period_basis text, breakdowns text[],
  extraction text not null default 'api_json',
  restricted boolean not null default false,
  first_seen timestamptz not null default now(), last_success timestamptz, unavailable_reason text,
  review_status text not null default 'auto' check (review_status in ('auto','mapped','unmapped','ignored'))
);
alter table dsp.metric_manifest enable row level security;
drop policy if exists "manifest: read" on dsp.metric_manifest; create policy "manifest: read" on dsp.metric_manifest for select to authenticated using (true);

-- ── Scorecard semanal de estación (Riepilogo delle performance) ──
create table if not exists dsp.station_week_scorecard (
  station text not null references dsp.stations(code),
  year_week text not null references dsp.reporting_weeks(year_week),
  overall_score numeric(6,2), overall_tier text, final_tier text,
  dcr numeric(6,4), dcr_tier text,
  dnr_dpmo int, dnr_dpmo_tier text, ndnr_dpmo int, ndnr_dpmo_tier text,
  pod numeric(6,4), pod_tier text,
  cc numeric(6,4), cc_tier text,                   -- SWC contact compliance
  cdf_dpmo int, cdf_dpmo_tier text, customer_delivery_feedback numeric(6,4), customer_delivery_feedback_tier text,
  dsc_dpmo int, dsc_dpmo_tier text,
  quality_score numeric(6,2), quality_metric numeric(6,2), quality_tier text,
  safety_score numeric(6,2), safety_tier text, team_tier text,
  dvic_compliance numeric(6,2), dvic_score numeric(6,2), dvic_tier text, vsa_score numeric(6,2), safety_status text,
  delivered int, dispatched int,
  source_last_updated timestamptz, safety_last_updated timestamptz,
  payload jsonb not null, safety_payload jsonb,
  content_hash text not null, artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  availability text not null default 'published' check (availability in ('published','missing','pending')),
  primary key (station, year_week)
);
create table if not exists dsp.station_week_scorecard_history (like dsp.station_week_scorecard including all, superseded_at timestamptz not null default now());
alter table dsp.station_week_scorecard_history drop constraint if exists station_week_scorecard_history_pkey;
alter table dsp.station_week_scorecard enable row level security; alter table dsp.station_week_scorecard_history enable row level security;
drop policy if exists "scorecard: read" on dsp.station_week_scorecard; create policy "scorecard: read" on dsp.station_week_scorecard for select to authenticated using (dsp.can_see_station(station));
drop policy if exists "scorecard hist: read" on dsp.station_week_scorecard_history; create policy "scorecard hist: read" on dsp.station_week_scorecard_history for select to authenticated using (dsp.can_see_station(station));

-- ── Métricas de estación a grano nativo (dsp_daily/weekly_supplemental_quality) ──
create table if not exists dsp.station_metrics_daily (
  station text not null references dsp.stations(code),
  service_date date not null,
  year_week text not null references dsp.reporting_weeks(year_week),
  dispatched int, delivered int, dnr int, dnr_dpmo int,
  rts_all int, rts_all_pct numeric(8,6), rts_dpmo int,
  rts_bc int, rts_cu int, rts_nsl int, rts_oodt int, rts_uta int, rts_utl int, rts_other int,
  delivery_attempt int, delivery_attempt_pct numeric(8,6), delivery_success numeric(8,6), delivery_success_dsp numeric(8,6), first_day_delivery_success_pct numeric(8,6),
  pod_opportunity int, pod_success int, pod_bypass int, pod_success_rate numeric(8,6), pod_inappropriate_photos int, pde_photos_taken int,
  shipment_zone_per_hour numeric(10,4), completed_routes int, next_day_routes int,
  transferred_out int, rejected_packages int, packages_not_on_van int, address_not_found int, customer_not_available int, payment_not_ready int, unbucketed_delivery_misses int,
  source_last_updated timestamptz, payload jsonb not null, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, service_date)
);
create table if not exists dsp.station_metrics_weekly (
  station text not null references dsp.stations(code),
  year_week text not null references dsp.reporting_weeks(year_week),
  dispatched int, delivered int, dnr int, dnr_dpmo int,
  rts_all int, rts_all_pct numeric(8,6), rts_dpmo int,
  rts_bc int, rts_cu int, rts_nsl int, rts_oodt int, rts_uta int, rts_utl int, rts_other int,
  delivery_attempt int, delivery_attempt_pct numeric(8,6), delivery_success numeric(8,6), delivery_success_dsp numeric(8,6), first_day_delivery_success_pct numeric(8,6),
  pod_opportunity int, pod_success int, pod_bypass int, pod_success_rate numeric(8,6), pod_inappropriate_photos int, pde_photos_taken int,
  shipment_zone_per_hour numeric(10,4), completed_routes int, next_day_routes int,
  transferred_out int, rejected_packages int, packages_not_on_van int, address_not_found int, customer_not_available int, payment_not_ready int, unbucketed_delivery_misses int,
  source_last_updated timestamptz, payload jsonb not null, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, year_week)
);
alter table dsp.station_metrics_daily enable row level security; alter table dsp.station_metrics_weekly enable row level security;
drop policy if exists "metrics daily: read" on dsp.station_metrics_daily; create policy "metrics daily: read" on dsp.station_metrics_daily for select to authenticated using (dsp.can_see_station(station));
drop policy if exists "metrics weekly: read" on dsp.station_metrics_weekly; create policy "metrics weekly: read" on dsp.station_metrics_weekly for select to authenticated using (dsp.can_see_station(station));

-- ── Tabla semanal de conductores (restringida: ops/admin) ──
create table if not exists dsp.da_week_metrics (
  station text not null references dsp.stations(code),
  year_week text not null references dsp.reporting_weeks(year_week),
  transporter_id text not null,
  da_name text, provider_id text,
  delivered int, dispatched int, dnr int, dnr_dpmo int, ndnr_dpmo int,
  dcr numeric(6,4), pod numeric(6,4), cc numeric(6,4), cdf_dpmo int, customer_delivery_feedback numeric(6,4), dsc_dpmo int, escalations_count int,
  source_last_updated timestamptz, payload jsonb not null, content_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, year_week, transporter_id)
);
alter table dsp.da_week_metrics enable row level security;
drop policy if exists "da metrics: ops" on dsp.da_week_metrics; create policy "da metrics: ops" on dsp.da_week_metrics for select to authenticated using (dsp.has_role('ops') and dsp.can_see_station(station));

-- ── Operativa diaria (home: getWorkSummaries, cortex, planificación) ──
create table if not exists dsp.work_summaries_daily (
  station text not null references dsp.stations(code),
  service_date date not null, year_week text not null references dsp.reporting_weeks(year_week),
  completed int, scheduled int, dsp_late_cancel int, amzl_late_cancel int, training_day int, delta int,
  payload jsonb not null, content_hash text not null, artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, service_date)
);
create table if not exists dsp.operational_snapshots (
  station text not null references dsp.stations(code),
  observed_at timestamptz not null, snapshot_date date not null,
  source_key text not null,                        -- home.cortex | home.weekly_summary | fleet.capacity | fleet.vehicles
  payload jsonb not null, content_hash text not null, artifact_id uuid references dsp.source_artifacts(id),
  primary key (station, source_key, observed_at)
);
alter table dsp.work_summaries_daily enable row level security; alter table dsp.operational_snapshots enable row level security;
drop policy if exists "work summaries: read" on dsp.work_summaries_daily; create policy "work summaries: read" on dsp.work_summaries_daily for select to authenticated using (dsp.can_see_station(station));
drop policy if exists "snapshots: read" on dsp.operational_snapshots; create policy "snapshots: read" on dsp.operational_snapshots for select to authenticated using (dsp.can_see_station(station));

-- ── Harmony (Strumento di riepilogo del lavoro) ──
create table if not exists dsp.worksheet_status_daily (
  station text not null references dsp.stations(code),
  service_date date not null, year_week text not null references dsp.reporting_weeks(year_week), provider_id text not null,
  unverified int, completed int, submitted int, disputed int, dispute_resolved int,
  payload jsonb not null, content_hash text not null, artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, service_date, provider_id)
);
create table if not exists dsp.worksheet_routes (                -- restringida (ids de conductor)
  work_order_id text primary key,
  station text not null references dsp.stations(code),
  service_date date not null, year_week text not null references dsp.reporting_weeks(year_week),
  worksheet_id text, version int, route_code text, service_type_id text, service_type_name text,
  shipments_planned int, planned_duration interval, planned_minutes int, distance_planned_km numeric(10,2), reimbursable_km numeric(10,2),
  status text, suppressed boolean, worksheet_issue text, created_by jsonb, source_last_updated timestamptz,
  payload jsonb not null, content_hash text not null, artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now()
);
create table if not exists dsp.worksheet_route_executions (      -- restringida
  work_order_id text not null references dsp.worksheet_routes(work_order_id) on delete cascade,
  executing_provider_id text not null,             -- transporter id
  parent_provider_id text, check_in timestamptz, check_out timestamptz,
  shipments_delivered int, shipments_delivered_from_sheet int, shipments_returned int, shipments_swa int,
  payment_eligible_delivered int, payment_eligible_pickup int, payment_eligible_total int, package_total int,
  payload jsonb not null,
  primary key (work_order_id, executing_provider_id)
);
create table if not exists dsp.harmony_weekly_files (            -- miembros del ZIP semanal, una fila por línea CSV
  station text not null references dsp.stations(code),
  week_sunday date not null, year_week text not null references dsp.reporting_weeks(year_week),
  member text not null,                            -- weekly_report | service_details | package_report | unplanned_delay
  line_no int not null,
  service_date date, row jsonb not null, row_hash text not null,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (station, week_sunday, member, line_no)
);
alter table dsp.worksheet_status_daily enable row level security; alter table dsp.worksheet_routes enable row level security;
alter table dsp.worksheet_route_executions enable row level security; alter table dsp.harmony_weekly_files enable row level security;
drop policy if exists "ws status: read" on dsp.worksheet_status_daily; create policy "ws status: read" on dsp.worksheet_status_daily for select to authenticated using (dsp.can_see_station(station));
drop policy if exists "ws routes: ops" on dsp.worksheet_routes; create policy "ws routes: ops" on dsp.worksheet_routes for select to authenticated using (dsp.has_role('ops','finance') and dsp.can_see_station(station));
drop policy if exists "ws exec: ops" on dsp.worksheet_route_executions; create policy "ws exec: ops" on dsp.worksheet_route_executions for select to authenticated using (dsp.has_role('ops','finance'));
drop policy if exists "weekly files: ops/finance" on dsp.harmony_weekly_files; create policy "weekly files: ops/finance" on dsp.harmony_weekly_files for select to authenticated using (dsp.has_role('ops','finance') and dsp.can_see_station(station));

-- ── Facturas (restringidas: finance/admin) ──
create table if not exists dsp.invoices (
  batch_id uuid primary key,
  draft_invoice_number text, batch_version int, amzl_unique_id text, final_invoice_number text, tax_invoice_number text, dsp_invoice_number text,
  station text references dsp.stations(code), service_area_id uuid, tenant_id text,
  invoice_type text, drafting_flow text, display_label text,
  invoice_date date, invoice_date_raw text, invoice_date_epoch_ms bigint,
  invoice_week int, service_period_start date, service_period_end date, service_period_start_v2 date, service_period_end_v2 date, service_period_label text,
  amount numeric(14,2), currency text,
  workflow_tab text,                               -- AZIONE IN SOSPESO | IN FASE DI REVISIONE | PRONTO PER IL PAGAMENTO | COMPLETATO
  approval_status text, status text,               -- APPROVED | PENDING_PAYMENT_V2 / PAID_V2 …
  govt_approval_status text, payment_date date, payment_date_raw text, expected_payment_date date,
  dispute_due_date date, dispute_due_epoch_ms bigint, dispute_window_status text,
  creation_date timestamptz, resolution_date timestamptz,
  table_payload jsonb, batch_payload jsonb, details_payload jsonb, disputes_payload jsonb,
  content_hash text not null, artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now()
);
create table if not exists dsp.invoice_status_observations (
  batch_id uuid not null references dsp.invoices(batch_id) on delete cascade,
  observed_at timestamptz not null default now(),
  workflow_tab text, approval_status text, status text, govt_approval_status text, payment_date date, amount numeric(14,2), currency text,
  artifact_id uuid references dsp.source_artifacts(id),
  primary key (batch_id, observed_at)
);
create table if not exists dsp.invoice_documents (
  batch_id uuid not null references dsp.invoices(batch_id) on delete cascade,
  draft_invoice_number text not null,
  sha256 text not null, byte_size int, storage_path text, parsed boolean not null default false, parse_note text,
  artifact_id uuid references dsp.source_artifacts(id), retrieved_at timestamptz not null default now(),
  primary key (batch_id, draft_invoice_number)
);
create table if not exists dsp.invoice_lines (
  batch_id uuid not null references dsp.invoices(batch_id) on delete cascade,
  draft_invoice_number text not null, section text not null check (section in ('summary','detail')), line_no int not null,
  service_date date, description text, quantity numeric(14,3), unit_price numeric(14,4), tax_rate numeric(6,2),
  net_amount numeric(14,2), tax_amount numeric(14,2), total_amount numeric(14,2), currency text default 'EUR',
  raw text, primary key (batch_id, draft_invoice_number, section, line_no)
);
alter table dsp.invoices enable row level security; alter table dsp.invoice_status_observations enable row level security;
alter table dsp.invoice_documents enable row level security; alter table dsp.invoice_lines enable row level security;
drop policy if exists "invoices: finance" on dsp.invoices; create policy "invoices: finance" on dsp.invoices for select to authenticated using (dsp.has_role('finance') and dsp.can_see_station(station));
drop policy if exists "invoice obs: finance" on dsp.invoice_status_observations; create policy "invoice obs: finance" on dsp.invoice_status_observations for select to authenticated using (dsp.has_role('finance'));
drop policy if exists "invoice docs: finance" on dsp.invoice_documents; create policy "invoice docs: finance" on dsp.invoice_documents for select to authenticated using (dsp.has_role('finance'));
drop policy if exists "invoice lines: finance" on dsp.invoice_lines; create policy "invoice lines: finance" on dsp.invoice_lines for select to authenticated using (dsp.has_role('finance'));

-- ── Guard de concurrencia por fuente/estación/periodo ──
create table if not exists dsp.sync_locks (
  lock_key text primary key, run_id uuid references dsp.import_runs(id) on delete cascade, locked_at timestamptz not null default now(), expires_at timestamptz not null
);
alter table dsp.sync_locks enable row level security;
create or replace function dsp.acquire_lock(p_key text, p_run uuid, p_ttl_minutes int default 30) returns boolean language plpgsql security definer set search_path = dsp as $$
begin
  delete from dsp.sync_locks where lock_key = p_key and expires_at < now();
  insert into dsp.sync_locks(lock_key, run_id, expires_at) values (p_key, p_run, now() + make_interval(mins => p_ttl_minutes));
  return true;
exception when unique_violation then return false;
end $$;
create or replace function dsp.release_lock(p_key text, p_run uuid) returns void language sql security definer set search_path = dsp as
$$ delete from dsp.sync_locks where lock_key = p_key and run_id = p_run $$;

-- ── Publicación de un scorecard semanal con histórico de versiones (la fila anterior se archiva si el hash cambia) ──
create or replace function dsp.upsert_scorecard(p jsonb) returns text language plpgsql security definer set search_path = dsp as $$
declare old dsp.station_week_scorecard; new_row dsp.station_week_scorecard;
begin
  new_row := jsonb_populate_record(null::dsp.station_week_scorecard, p);
  select * into old from dsp.station_week_scorecard where station = new_row.station and year_week = new_row.year_week;
  if old.station is not null and old.content_hash = new_row.content_hash then return 'unchanged'; end if;
  if old.station is not null then insert into dsp.station_week_scorecard_history select old.*, now(); end if;
  insert into dsp.station_week_scorecard select new_row.* on conflict (station, year_week) do update set
    overall_score = excluded.overall_score, overall_tier = excluded.overall_tier, final_tier = excluded.final_tier, dcr = excluded.dcr, dcr_tier = excluded.dcr_tier,
    dnr_dpmo = excluded.dnr_dpmo, dnr_dpmo_tier = excluded.dnr_dpmo_tier, ndnr_dpmo = excluded.ndnr_dpmo, ndnr_dpmo_tier = excluded.ndnr_dpmo_tier,
    pod = excluded.pod, pod_tier = excluded.pod_tier, cc = excluded.cc, cc_tier = excluded.cc_tier, cdf_dpmo = excluded.cdf_dpmo, cdf_dpmo_tier = excluded.cdf_dpmo_tier,
    customer_delivery_feedback = excluded.customer_delivery_feedback, customer_delivery_feedback_tier = excluded.customer_delivery_feedback_tier,
    dsc_dpmo = excluded.dsc_dpmo, dsc_dpmo_tier = excluded.dsc_dpmo_tier, quality_score = excluded.quality_score, quality_metric = excluded.quality_metric, quality_tier = excluded.quality_tier,
    safety_score = excluded.safety_score, safety_tier = excluded.safety_tier, team_tier = excluded.team_tier, dvic_compliance = excluded.dvic_compliance, dvic_score = excluded.dvic_score,
    dvic_tier = excluded.dvic_tier, vsa_score = excluded.vsa_score, safety_status = excluded.safety_status, delivered = excluded.delivered, dispatched = excluded.dispatched,
    source_last_updated = excluded.source_last_updated, safety_last_updated = excluded.safety_last_updated, payload = excluded.payload, safety_payload = excluded.safety_payload,
    content_hash = excluded.content_hash, artifact_id = excluded.artifact_id, retrieved_at = excluded.retrieved_at, availability = excluded.availability;
  return case when old.station is null then 'inserted' else 'updated' end;
end $$;

-- ── Vistas para el dashboard (agregados por estación; sin datos de conductor ni importes) ──
create or replace view dsp.v_station_week with (security_invoker = true) as
-- una fila por estación × semana cuando existe scorecard O métricas semanales (ninguna de las dos se inventa)
select k.station, k.year_week, w.starts_on, w.ends_on,
       m.dispatched, m.delivered, m.dnr, m.dnr_dpmo, m.rts_all, m.rts_all_pct, m.rts_dpmo, m.completed_routes, m.delivery_success, m.pod_success_rate, m.shipment_zone_per_hour,
       s.overall_score, s.overall_tier, s.dcr, s.dcr_tier, s.cc, s.cc_tier, s.pod, s.pod_tier, s.dnr_dpmo as sc_dnr_dpmo, s.dnr_dpmo_tier, s.cdf_dpmo, s.dsc_dpmo, s.dvic_compliance, s.vsa_score,
       s.delivered as sc_delivered, s.dispatched as sc_dispatched,
       coalesce(s.availability, 'missing') as scorecard_availability, (m.station is not null) as metrics_available,
       s.source_last_updated as scorecard_updated, m.source_last_updated as metrics_updated, greatest(m.retrieved_at, s.retrieved_at) as retrieved_at
from (select station, year_week from dsp.station_metrics_weekly union select station, year_week from dsp.station_week_scorecard) k
join dsp.reporting_weeks w on w.year_week = k.year_week
left join dsp.station_metrics_weekly m on m.station = k.station and m.year_week = k.year_week
left join dsp.station_week_scorecard s on s.station = k.station and s.year_week = k.year_week;
create or replace view dsp.v_station_day with (security_invoker = true) as
select d.station, d.service_date, d.year_week, d.dispatched, d.delivered, d.dnr, d.dnr_dpmo, d.rts_all, d.rts_all_pct, d.rts_dpmo, d.completed_routes, d.delivery_success, d.pod_success_rate, d.shipment_zone_per_hour,
       ws.completed as routes_completed, ws.scheduled as routes_scheduled, ws.dsp_late_cancel, ws.amzl_late_cancel,
       d.source_last_updated as metrics_updated, d.retrieved_at
from dsp.station_metrics_daily d left join dsp.work_summaries_daily ws on ws.station = d.station and ws.service_date = d.service_date;
-- Horas: bloques planificados en hojas de trabajo, por estado de la hoja y exclusión (nunca horas «aprobadas» hasta que una regla validada lo diga)
create or replace view dsp.v_planned_block_hours_day with (security_invoker = true) as
select r.station, r.service_date, r.year_week, r.status,
       count(*) as routes, count(*) filter (where r.suppressed) as suppressed_routes,
       sum(r.planned_minutes) / 60.0 as planned_block_hours,
       sum(r.planned_minutes) filter (where not coalesce(r.suppressed, false)) / 60.0 as planned_block_hours_not_suppressed,
       sum(extract(epoch from (e.check_out - e.check_in)) / 3600.0) as clocked_hours
from dsp.worksheet_routes r left join dsp.worksheet_route_executions e on e.work_order_id = r.work_order_id
group by r.station, r.service_date, r.year_week, r.status;
grant select on all tables in schema dsp to authenticated;
grant select on dsp.v_station_week, dsp.v_station_day, dsp.v_planned_block_hours_day to authenticated;
alter default privileges in schema dsp grant select on tables to authenticated;
-- El colector escribe con la clave service_role (solo en servidor); en un esquema propio hay que concederlo explícitamente
grant all on all tables in schema dsp to service_role;
grant all on all sequences in schema dsp to service_role;
grant execute on all functions in schema dsp to service_role, authenticated;
alter default privileges in schema dsp grant all on tables to service_role;
alter default privileges in schema dsp grant all on sequences to service_role;
alter default privileges in schema dsp grant execute on functions to service_role, authenticated;
-- Nota: para que PostgREST exponga el esquema hay que añadirlo en Project Settings → API → Exposed schemas (o
--   alter role authenticator set pgrst.db_schemas = 'public, graphql_public, dsp'; notify pgrst, 'reload config';)
