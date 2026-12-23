-- Type 1 dimension: we only keep the current state of each account.
select
    account_id,
    account_number,
    customer_id,
    branch_id,
    account_type,
    currency,
    account_status,
    opened_date,
    closed_date
from {{ ref('stg_core__accounts') }}
