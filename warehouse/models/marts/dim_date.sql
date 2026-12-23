-- A calendar dimension. Every analytics warehouse has one.
-- Lets BI tools group by month, quarter, weekday, month-end etc. without date maths.
with days as (
    select unnest(generate_series(date '2020-01-01', date '2030-12-31', interval 1 day))::date as date_day
)
select
    cast(strftime(date_day, '%Y%m%d') as integer)  as date_key,
    date_day,
    year(date_day)                                 as year,
    quarter(date_day)                              as quarter,
    month(date_day)                                as month,
    strftime(date_day, '%b')                       as month_name,
    strftime(date_day, '%Y-%m')                    as year_month,
    day(date_day)                                  as day_of_month,
    isodow(date_day)                               as day_of_week,      -- 1 = Monday
    strftime(date_day, '%a')                       as day_name,
    isodow(date_day) in (6, 7)                     as is_weekend,
    date_day = last_day(date_day)                  as is_month_end
from days
