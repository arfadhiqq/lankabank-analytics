-- SCD Type 2 customer dimension, built from the dbt snapshot.
-- One row per customer VERSION. Facts join on the version valid at transaction time.
with snap as (
    select * from {{ ref('snap_customers') }}
),
versions as (
    select
        *,
        row_number() over (partition by customer_id order by dbt_valid_from) as version_no
    from snap
)
select
    md5(customer_id::varchar || '|' || dbt_valid_from::varchar) as customer_sk,   -- surrogate key
    customer_id,                                                                  -- natural / business key
    customer_code,
    full_name,
    gender,
    date_of_birth,
    email,
    phone,
    city,
    segment,
    risk_rating,
    home_branch_id,
    version_no,
    -- The FIRST version is open from the beginning of time. Otherwise transactions that
    -- happened before our first snapshot would find no matching customer version.
    case when version_no = 1 then timestamp '1900-01-01' else dbt_valid_from end   as valid_from,
    coalesce(dbt_valid_to, timestamp '9999-12-31')                                 as valid_to,
    dbt_valid_to is null                                                           as is_current
from versions
