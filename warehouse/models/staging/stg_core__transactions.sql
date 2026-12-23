-- Append-only source: no dedup needed (the loader guarantees unique transaction_id).
select
    transaction_id,
    account_id,
    txn_ts,
    cast(txn_ts as date)                                    as txn_date,
    txn_type,
    channel,
    direction,
    amount,
    case when direction = 'CR' then amount else -amount end as signed_amount,
    description,
    created_at,
    _loaded_at
from {{ source('raw', 'transactions') }}
