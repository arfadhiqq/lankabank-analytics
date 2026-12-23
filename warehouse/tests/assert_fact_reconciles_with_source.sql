-- Reconciliation test (very common in banks): the fact must hold every raw transaction,
-- and total amounts must match to the cent.
with raw_side as (
    select count(*) as n, sum(amount) as total from {{ source('raw', 'transactions') }}
),
fact_side as (
    select count(*) as n, sum(amount) as total from {{ ref('fct_transactions') }}
)
select * from raw_side, fact_side
where raw_side.n <> fact_side.n or raw_side.total <> fact_side.total
