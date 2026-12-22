-- Perfiles automáticos: cada usuario invitado (Authentication → Users → Invite) recibe un perfil «viewer» al crearse;
-- finance / ops / admin se asignan a mano (update dsp.profiles set role = … where email = …). El dashboard no crea usuarios.
create or replace function dsp.handle_new_user() returns trigger language plpgsql security definer set search_path = dsp, public as $$
begin
  insert into dsp.profiles (user_id, email, role) values (new.id, coalesce(new.email, ''), 'viewer') on conflict (user_id) do nothing;
  return new;
end $$;
revoke execute on function dsp.handle_new_user() from public, anon, authenticated;
create or replace trigger dsp_on_auth_user_created after insert on auth.users for each row execute function dsp.handle_new_user();
-- usuarios ya existentes sin perfil
insert into dsp.profiles (user_id, email, role) select u.id, coalesce(u.email, ''), 'viewer' from auth.users u left join dsp.profiles p on p.user_id = u.id where p.user_id is null;
-- administrador inicial (si ya existe en auth.users; si no, se aplica al invitarlo: ver seed)
update dsp.profiles set role = 'admin', updated_at = now() where lower(email) = 'ercilio@deliverymates.com';

-- Estación DIT8 (descubierta el 22/12/2026 en la consola; `dspc discover` la mantiene al día)
insert into dsp.stations (code, service_area_id, service_area_name, region_id, region_name, operating_entity, program, time_zone, dsp_code, dsp_id, provider_id, active, first_service_date)
values ('DIT8', 'd1867ba1-63dd-4e0f-9c4e-20a08529a382', 'Rome (DIT8) - AMZL', 'd98a869f-365e-4708-b0f0-6c991cb3c5d2', 'Rome', 'AMZL OPS', 'AMZL', 'Europe/Rome', 'LSRL', '50b787cf-7569-4fca-afeb-d2253f586ed3', 'amzn1.flex.provider.v1.f5199470-c48e-4f23-b4eb-22350df45fe7', true, '2026-12-03')
on conflict (code) do update set service_area_name = excluded.service_area_name, region_id = excluded.region_id, region_name = excluded.region_name, operating_entity = excluded.operating_entity, program = excluded.program, dsp_id = excluded.dsp_id, provider_id = excluded.provider_id, first_service_date = coalesce(dsp.stations.first_service_date, excluded.first_service_date), updated_at = now();
-- Semanas de reporting desde el arranque de DIT8 hasta fin de 2027 (idempotente)
select dsp.fill_weeks('2026-11-29', '2027-12-31');
