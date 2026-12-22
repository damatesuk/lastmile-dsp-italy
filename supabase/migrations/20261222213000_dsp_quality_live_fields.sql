-- Campos reales de la página Qualità de la consola, verificados en vivo el 22/12/2026 (DIT8, W49–W52):
--   dsp_station_daily_quality: dcr_metric, dcr_tier, dnr_count, dnr_dpmo_metric, dnr_dpmo_tier, cc_metric, cc_tier, contacts,
--     contact_opportunity, contact_miss, pod_metric, pod_tier, delivered_count, dispatched_count (NO existen dc_dpmo / ndnr / dsc / cdf)
--   dsp_daily_rts: además rts_age_verification_failed, rts_locker_ineligible, rts_locker_space_insufficient, rts_merchant_unavailable,
--     rts_missing_or_incorrect_access_code, rts_no_locker_available (NO existen rescued_pkgs / transferred_out)
--   da_dsp_weekly_rts_deep_dive / da_dsp_daily_rts_deep_dive: UNA FILA POR PAQUETE (tracking_id, delivery_planned_date, rts_reason_code,
--     impacting_dcr, weekly|daily_exemption[_reason], weekly_coaching, transporter_id, da_name) — no es una tabla por conductor.
-- Las vistas se reemplazan conservando nombre, tipo y posición de las columnas existentes (create or replace view sólo añade al final).

create or replace view dsp.v_station_quality_day with (security_invoker = true) as
select station, service_date, year_week,
       (payload->>'dcr_metric')::numeric as dcr, (payload->>'dnr_count')::int as dnr, (payload->>'dnr_dpmo_metric')::int as dnr_dpmo, null::int as dc_dpmo,
       (payload->>'cc_metric')::numeric as cc, (payload->>'contacts')::int as contacts, (payload->>'contact_opportunity')::int as contact_opportunity, (payload->>'contact_miss')::int as contact_miss,
       (payload->>'pod_metric')::numeric as pod, (payload->>'delivered_count')::int as delivered, (payload->>'dispatched_count')::int as dispatched,
       null::int as ndnr_dpmo, null::int as dsc_dpmo, null::int as cdf_dpmo,
       source_last_updated, retrieved_at, payload,
       payload->>'dcr_tier' as dcr_tier, payload->>'dnr_dpmo_tier' as dnr_dpmo_tier, payload->>'cc_tier' as cc_tier, payload->>'pod_tier' as pod_tier
from dsp.perf_rows where dataset = 'dsp_station_daily_quality';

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
       source_last_updated, retrieved_at, payload,
       (payload->>'rts_age_verification_failed')::int as rts_age_verification_failed, (payload->>'rts_locker_ineligible')::int as rts_locker_ineligible,
       (payload->>'rts_locker_space_insufficient')::int as rts_locker_space_insufficient, (payload->>'rts_merchant_unavailable')::int as rts_merchant_unavailable,
       (payload->>'rts_missing_or_incorrect_access_code')::int as rts_missing_or_incorrect_access_code, (payload->>'rts_no_locker_available')::int as rts_no_locker_available
from dsp.perf_rows where dataset = 'dsp_daily_rts';

-- Paquetes devueltos a estación (deep-dive por conductor/paquete). RLS de perf_rows (da_* → rol ops) se aplica vía security_invoker.
create or replace view dsp.v_rts_packages with (security_invoker = true) as
select station, grain, period_key, year_week, service_date, row_key,
       payload->>'tracking_id' as tracking_id, payload->>'transporter_id' as transporter_id, payload->>'da_name' as da_name,
       payload->>'rts_reason_code' as rts_reason_code, payload->>'impacting_dcr' as impacting_dcr,
       (payload->>'delivery_planned_date')::date as delivery_planned_date,
       coalesce(payload->>'weekly_coaching', payload->>'daily_coaching') as coaching,
       coalesce((payload->>'weekly_exemption')::int, (payload->>'daily_exemption')::int) as exemption,
       coalesce(payload->>'weekly_exemption_reason', payload->>'daily_exemption_reason') as exemption_reason,
       source_last_updated, retrieved_at
from dsp.perf_rows where dataset in ('da_dsp_weekly_rts_deep_dive', 'da_dsp_daily_rts_deep_dive');
grant select on dsp.v_rts_packages to authenticated;
