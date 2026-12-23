-- Reporting mart: one row per branch per day. Dashboards read this directly.
select
    d.date_day,
    d.year_month,
    d.is_weekend,
    b.branch_name,
    b.city,
    b.province,
    count(*)                                                   as txn_count,
    count(distinct f.customer_id)                              as active_customers,
    sum(case when f.direction = 'CR' then f.amount else 0 end) as money_in,
    sum(case when f.direction = 'DR' then f.amount else 0 end) as money_out,
    sum(f.signed_amount)                                       as net_flow,
    sum(case when f.channel in ('MOBILE', 'INTERNET') then 1 else 0 end) * 1.0 / count(*) as digital_share
from {{ ref('fct_transactions') }} f
join {{ ref('dim_date') }}   d on d.date_key = f.date_key
join {{ ref('dim_branch') }} b on b.branch_id = f.branch_id
group by all
