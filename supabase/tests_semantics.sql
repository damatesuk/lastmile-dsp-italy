\set ON_ERROR_STOP on
-- 1) semanas Amazon (dom–sáb), W1 = semana que contiene el 1 de enero; cambio de año
select 'week_of' as t, d, dsp.week_of(d) from (values ('2026-12-06'::date),('2026-12-12'),('2026-12-13'),('2026-12-19'),('2026-12-20'),('2026-12-26'),('2026-12-27'),('2026-12-31'),('2027-01-01'),('2027-01-02'),('2027-01-03'),('2026-01-01'),('2025-12-28'),('2025-12-27')) v(d);
select dsp.fill_weeks('2026-11-29','2027-01-10') as weeks_filled;
select year_week, starts_on, ends_on from dsp.reporting_weeks order by starts_on;
-- 2) scorecard: insertado → sin cambios → actualizado con histórico
insert into dsp.stations(code, service_area_id, service_area_name) values ('DIT8','d1867ba1-63dd-4e0f-9c4e-20a08529a382','Rome (DIT8) - AMZL') on conflict do nothing;
select dsp.upsert_scorecard('{"station":"DIT8","year_week":"2026-W50","overall_score":42.84,"overall_tier":"POOR","dcr":0.8975,"cc":0.9775,"content_hash":"h1","availability":"published","retrieved_at":"2026-12-22T10:00:00Z","payload":{}}') as r1;
select dsp.upsert_scorecard('{"station":"DIT8","year_week":"2026-W50","overall_score":42.84,"overall_tier":"POOR","dcr":0.8975,"cc":0.9775,"content_hash":"h1","availability":"published","retrieved_at":"2026-12-22T11:00:00Z","payload":{}}') as r2;
select dsp.upsert_scorecard('{"station":"DIT8","year_week":"2026-W50","overall_score":43.10,"overall_tier":"POOR","dcr":0.8990,"cc":0.9775,"content_hash":"h2","availability":"published","retrieved_at":"2026-12-23T10:00:00Z","payload":{}}') as r3;
select station, year_week, overall_score, dcr, content_hash from dsp.station_week_scorecard;
select station, year_week, overall_score, content_hash, superseded_at is not null as archived from dsp.station_week_scorecard_history;
select dsp.upsert_scorecard('{"station":"DIT8","year_week":"2026-W51","content_hash":"missing","availability":"missing","retrieved_at":"2026-12-22T10:00:00Z","payload":{}}') as r4;
-- 3) bloqueo de concurrencia
insert into dsp.import_runs(id, command, status) values ('00000000-0000-0000-0000-000000000001','test','running'),('00000000-0000-0000-0000-000000000002','test','running');
select dsp.acquire_lock('DIT8','00000000-0000-0000-0000-000000000001') as first_lock, dsp.acquire_lock('DIT8','00000000-0000-0000-0000-000000000002') as second_lock_should_be_false;
select dsp.release_lock('DIT8','00000000-0000-0000-0000-000000000001');
select dsp.acquire_lock('DIT8','00000000-0000-0000-0000-000000000002') as after_release;
-- 4) RLS por rol
insert into auth.users(id,email) values ('10000000-0000-0000-0000-000000000001','viewer@x'),('10000000-0000-0000-0000-000000000002','finance@x'),('10000000-0000-0000-0000-000000000003','ops@x'),('10000000-0000-0000-0000-000000000004','nobody@x');
insert into dsp.profiles(user_id,email,role) values ('10000000-0000-0000-0000-000000000001','viewer@x','viewer'),('10000000-0000-0000-0000-000000000002','finance@x','finance'),('10000000-0000-0000-0000-000000000003','ops@x','ops');
insert into dsp.invoices(batch_id, station, draft_invoice_number, amount, currency, workflow_tab, status, content_hash) values ('20000000-0000-0000-0000-000000000001','DIT8','INV1',26600.98,'EUR','COMPLETATO','PAID_V2','h');
insert into dsp.da_week_metrics(station, year_week, transporter_id, payload, content_hash) values ('DIT8','2026-W50','TID1','{}','h');
set role authenticated;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000001',false); select 'viewer' as who, dsp.role(), (select count(*) from dsp.station_week_scorecard) sc, (select count(*) from dsp.invoices) inv, (select count(*) from dsp.da_week_metrics) da;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000002',false); select 'finance' as who, dsp.role(), (select count(*) from dsp.station_week_scorecard) sc, (select count(*) from dsp.invoices) inv, (select count(*) from dsp.da_week_metrics) da;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000003',false); select 'ops' as who, dsp.role(), (select count(*) from dsp.station_week_scorecard) sc, (select count(*) from dsp.invoices) inv, (select count(*) from dsp.da_week_metrics) da;
select set_config('request.jwt.claim.sub','10000000-0000-0000-0000-000000000004',false); select 'no profile' as who, dsp.role(), (select count(*) from dsp.station_week_scorecard) sc, (select count(*) from dsp.invoices) inv, (select count(*) from dsp.da_week_metrics) da;
reset role;
