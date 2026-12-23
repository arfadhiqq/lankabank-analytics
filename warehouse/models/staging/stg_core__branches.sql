with latest as ( {{ latest_version(source('raw', 'branches'), 'branch_id') }} )
select
    branch_id,
    branch_code,
    branch_name,
    city,
    district,
    province,
    opened_date,
    updated_at
from latest
