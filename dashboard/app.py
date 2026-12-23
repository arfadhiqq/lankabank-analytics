"""Phase 7 - Dashboard on the marts layer.

Run:  uv run streamlit run dashboard/app.py      ->  http://localhost:8501

It reads ONLY marts.* tables, never raw or staging. That is the contract:
the marts layer is the clean, tested interface the business uses.
"""
import os
from pathlib import Path

import duckdb
import plotly.express as px
import streamlit as st

DB = os.getenv("WAREHOUSE_PATH", str(Path(__file__).resolve().parents[1] / "data" / "warehouse.duckdb"))

st.set_page_config(page_title="LankaBank Analytics", layout="wide")


@st.cache_data(ttl=300)
def q(sql: str):
    # read_only + short-lived connection: DuckDB allows one writer, so we never hold a lock
    # while dbt / the pipeline is writing.
    with duckdb.connect(DB, read_only=True) as con:
        return con.execute(sql).df()


st.title("LankaBank Analytics")
st.caption("Synthetic data · Postgres → DuckDB → dbt → Streamlit")

provinces = q("select distinct province from marts.dim_branch order by 1")["province"].tolist()
pick = st.sidebar.multiselect("Province", provinces, default=provinces)
in_list = ", ".join(f"'{p}'" for p in pick) or "''"

# ------------------------------------------------------------------ KPIs
kpi = q(f"""
    select sum(txn_count) txns, sum(money_in) money_in, sum(money_out) money_out,
           avg(digital_share) digital
    from marts.rpt_branch_daily where province in ({in_list})
      and date_day >= (select max(date_day) - 29 from marts.rpt_branch_daily)""")
loan = q(f"""select sum(outstanding) os, sum(npl_outstanding) / nullif(sum(outstanding), 0) npl
             from marts.rpt_loan_portfolio where province in ({in_list})""")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Transactions (30d)", f"{int(kpi.txns[0] or 0):,}")
c2.metric("Money in (30d, LKR M)", f"{(kpi.money_in[0] or 0) / 1e6:,.1f}")
c3.metric("Money out (30d, LKR M)", f"{(kpi.money_out[0] or 0) / 1e6:,.1f}")
c4.metric("Loan book (LKR M)", f"{(loan.os[0] or 0) / 1e6:,.1f}")
c5.metric("NPL ratio", f"{(loan.npl[0] or 0):.1%}")

# ------------------------------------------------------------------ charts
left, right = st.columns(2)
daily = q(f"""select date_day, sum(txn_count) txns, sum(net_flow) / 1e6 net_flow_m
              from marts.rpt_branch_daily where province in ({in_list}) group by 1 order by 1""")
left.plotly_chart(px.line(daily, x="date_day", y="txns", title="Daily transactions"), width="stretch")
right.plotly_chart(px.bar(daily, x="date_day", y="net_flow_m", title="Net flow (LKR M)"), width="stretch")

left, right = st.columns(2)
npl = q(f"""select product, sum(npl_outstanding) / nullif(sum(outstanding), 0) npl_ratio
            from marts.rpt_loan_portfolio where province in ({in_list}) group by 1 order by 2 desc""")
left.plotly_chart(px.bar(npl, x="product", y="npl_ratio", title="NPL ratio by product"), width="stretch")
branches = q(f"""select branch_name, sum(money_in - money_out) / 1e6 net_m, sum(txn_count) txns
                 from marts.rpt_branch_daily where province in ({in_list})
                 group by 1 order by 2 desc limit 10""")
right.plotly_chart(px.bar(branches, x="net_m", y="branch_name", orientation="h",
                          title="Top 10 branches by net inflow (LKR M)"), width="stretch")

seg = q("""select segment, count(*) customers from marts.dim_customer where is_current group by 1""")
st.plotly_chart(px.pie(seg, names="segment", values="customers", title="Customers by segment (current)"),
                width="stretch")
