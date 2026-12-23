select
    branch_id,
    branch_code,
    branch_name,
    city,
    district,
    province,
    opened_date
from {{ ref('stg_core__branches') }}
