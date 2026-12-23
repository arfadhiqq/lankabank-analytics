-- Reporting mart: loan book quality by product and branch.
select
    b.province,
    b.branch_name,
    f.product,
    count(*)                                                        as loans,
    sum(f.outstanding)                                              as outstanding,
    sum(case when f.is_npl then f.outstanding else 0 end)           as npl_outstanding,
    sum(case when f.is_npl then f.outstanding else 0 end)
        / nullif(sum(f.outstanding), 0)                             as npl_ratio
from {{ ref('fct_loans') }} f
join {{ ref('dim_branch') }} b on b.branch_id = f.branch_id
where f.loan_status <> 'CLOSED'
group by all
