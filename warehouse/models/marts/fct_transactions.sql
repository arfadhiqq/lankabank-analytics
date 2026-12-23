-- GRAIN: one row per transaction.
-- INCREMENTAL: each run only processes transactions newer than the ones already in the table.
{{ config(
    materialized='incremental',
    unique_key='transaction_id',
    on_schema_change='append_new_columns'
) }}

with txn as (
    select * from {{ ref('stg_core__transactions') }}
    {% if is_incremental() %}
      -- `this` = the existing fct_transactions table
      where transaction_id > (select coalesce(max(transaction_id), 0) from {{ this }})
    {% endif %}
),
acct as (
    select account_id, customer_id, branch_id, account_type from {{ ref('stg_core__accounts') }}
),
cust as (
    select customer_sk, customer_id, valid_from, valid_to from {{ ref('dim_customer') }}
)
select
    t.transaction_id,
    cast(strftime(t.txn_date, '%Y%m%d') as integer) as date_key,
    t.txn_ts,
    t.account_id,
    a.branch_id,
    c.customer_sk,                     -- the customer VERSION valid at txn time (point-in-time join)
    a.customer_id,
    a.account_type,
    t.txn_type,
    t.channel,
    t.direction,
    t.amount,
    t.signed_amount
from txn t
join acct a on a.account_id = t.account_id
left join cust c
       on c.customer_id = a.customer_id
      and t.txn_ts >= c.valid_from
      and t.txn_ts <  c.valid_to
