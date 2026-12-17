alter table public.holiday_masters
  add column if not exists holiday_flag integer;

alter table public.holiday_masters
  add column if not exists is_holiday boolean not null default true;

alter table public.holiday_masters
  add column if not exists is_active boolean not null default true;

alter table public.holiday_masters
  add column if not exists created_by character varying(20) not null default 'SYSTEM'::character varying;

alter table public.holiday_masters
  add column if not exists updated_by character varying(20) not null default 'SYSTEM'::character varying;

do $$
begin
  if exists (
    select 1
    from information_schema.columns
    where table_schema = 'public'
      and table_name = 'holiday_masters'
      and column_name = 'is_holiday'
  ) then
    update public.holiday_masters
    set holiday_flag = case
      when is_holiday is false then 0
      else 2
    end
    where holiday_flag is null;
  else
    update public.holiday_masters
    set holiday_flag = 2
    where holiday_flag is null;
  end if;
end $$;

alter table public.holiday_masters
  alter column holiday_flag set default 2;

alter table public.holiday_masters
  alter column holiday_flag set not null;

comment on column public.holiday_masters.holiday_flag is
  'Attendance calendar flag: 0 weekday, 1 Saturday, 2 holiday/company holiday, 3 Sunday, 4 workday override.';

notify pgrst, 'reload schema';
