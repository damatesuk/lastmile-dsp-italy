-- Totales de la empresa: la consola admite station=ALL en la página «Panoramica delle consegne» (todas las estaciones del DSP).
-- El colector los guarda como pseudo-estación «ALL» en station_metrics_weekly/_daily (inactiva: no aparece en el desplegable de estaciones;
-- el dashboard la ofrece como conmutador «empresa» dentro de la vista de consegne). UUID fijo porque service_area_id es not null unique.
insert into dsp.stations (code, service_area_id, service_area_name, operating_entity, program, dsp_code, active, time_zone)
values ('ALL', '00000000-0000-4000-8000-00000000a11a', 'LSRL — all stations (company totals)', 'AMZL OPS', 'AMZL', 'LSRL', false, 'Europe/Rome')
on conflict (code) do nothing;
