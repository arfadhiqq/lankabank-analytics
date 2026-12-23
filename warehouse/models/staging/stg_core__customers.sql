-- Cleaning happens HERE, once, so every downstream model gets consistent values.
with latest as ( {{ latest_version(source('raw', 'customers'), 'customer_id') }} )
select
    customer_id,
    customer_code,
    trim(first_name) || ' ' || trim(last_name)                  as full_name,
    case gender when 'M' then 'Male' when 'F' then 'Female' else 'Unknown' end as gender,
    date_of_birth,
    date_diff('year', date_of_birth, current_date)              as age_years,
    nullif(lower(trim(email)), '')                              as email,
    -- normalise '+94 77 1234567' and '0771234567' to one format: 0771234567
    case
        when regexp_replace(phone, '[^0-9]', '', 'g') like '94%'
            then '0' || substr(regexp_replace(phone, '[^0-9]', '', 'g'), 3)
        else regexp_replace(phone, '[^0-9]', '', 'g')
    end                                                         as phone,
    -- 'COLOMBO' -> 'Colombo'
    upper(substr(trim(city), 1, 1)) || lower(substr(trim(city), 2)) as city,
    upper(segment)                                              as segment,
    upper(risk_rating)                                          as risk_rating,
    home_branch_id,
    created_at,
    updated_at
from latest
