-- GRAIN: one row per loan, current state (an "accumulating snapshot" style fact).
select
    l.loan_id,
    l.loan_number,
    l.customer_id,
    c.customer_sk,
    l.branch_id,
    cast(strftime(l.disbursed_date, '%Y%m%d') as integer) as disbursed_date_key,
    l.product,
    l.principal,
    l.outstanding,
    l.annual_rate,
    l.tenure_months,
    l.days_past_due,
    l.dpd_bucket,
    l.loan_status,
    l.loan_status = 'NPL' as is_npl
from {{ ref('stg_core__loans') }} l
left join {{ ref('dim_customer') }} c
       on c.customer_id = l.customer_id and c.is_current
