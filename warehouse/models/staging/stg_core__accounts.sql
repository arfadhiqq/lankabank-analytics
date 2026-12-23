with latest as ( {{ latest_version(source('raw', 'accounts'), 'account_id') }} )
select
    account_id,
    account_number,
    customer_id,
    branch_id,
    account_type,
    currency,
    status        as account_status,
    opened_date,
    closed_date,
    created_at,
    updated_at
from latest
