-- Avisos del linter de seguridad: search_path fijo en todas las funciones; sync_locks sin acceso desde la API (sólo service_role)
alter function dsp.fill_weeks(date, date) set search_path = dsp, pg_temp;
alter function dsp.has_role(text[]) set search_path = dsp, pg_temp;
alter function dsp.week_of(date) set search_path = pg_temp;
revoke all on dsp.sync_locks from authenticated, anon;
