with latest as ( {{ latest_version(source('raw', 'loans'), 'loan_id') }} )
select
    loan_id,
    loan_number,
    customer_id,
    branch_id,
    product,
    principal,
    annual_rate,
    tenure_months,
    disbursed_date,
    outstanding,
    days_past_due,
    -- standard delinquency buckets used in bank credit reporting
    case
        when days_past_due = 0  then '0 - Current'
        when days_past_due < 30 then '1-29 DPD'
        when days_past_due < 60 then '30-59 DPD'
        when days_past_due < 90 then '60-89 DPD'
        else '90+ DPD'
    end           as dpd_bucket,
    status        as loan_status,
    updated_at
from latest
