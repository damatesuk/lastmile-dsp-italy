-- Semana sin scorecard: «pending» mientras la semana no ha cerrado (Amazon publica días después del sábado); «missing» si ya cerró
create or replace view dsp.v_station_week with (security_invoker = true) as
select k.station, k.year_week, w.starts_on, w.ends_on,
       m.dispatched, m.delivered, m.dnr, m.dnr_dpmo, m.rts_all, m.rts_all_pct, m.rts_dpmo, m.completed_routes, m.delivery_success, m.pod_success_rate, m.shipment_zone_per_hour,
       s.overall_score, s.overall_tier, s.dcr, s.dcr_tier, s.cc, s.cc_tier, s.pod, s.pod_tier, s.dnr_dpmo as sc_dnr_dpmo, s.dnr_dpmo_tier, s.cdf_dpmo, s.dsc_dpmo, s.dvic_compliance, s.vsa_score,
       s.delivered as sc_delivered, s.dispatched as sc_dispatched,
       case when s.availability is not null then s.availability when w.ends_on >= (now() at time zone 'Europe/Rome')::date then 'pending' else 'missing' end as scorecard_availability,
       (m.station is not null) as metrics_available,
       s.source_last_updated as scorecard_updated, m.source_last_updated as metrics_updated, greatest(m.retrieved_at, s.retrieved_at) as retrieved_at
from (select station, year_week from dsp.station_metrics_weekly union select station, year_week from dsp.station_week_scorecard) k
join dsp.reporting_weeks w on w.year_week = k.year_week
left join dsp.station_metrics_weekly m on m.station = k.station and m.year_week = k.year_week
left join dsp.station_week_scorecard s on s.station = k.station and s.year_week = k.year_week;
