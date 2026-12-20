-- Run these after seeding:  make psql   then paste them one by one.
-- Goal: understand your source data BEFORE you model it. (Every real DE job starts here.)

-- 1. How big is each table?
SELECT 'branches' t, count(*) FROM core.branches UNION ALL
SELECT 'customers',  count(*) FROM core.customers UNION ALL
SELECT 'accounts',   count(*) FROM core.accounts  UNION ALL
SELECT 'loans',      count(*) FROM core.loans     UNION ALL
SELECT 'transactions', count(*) FROM core.transactions;

-- 2. Daily transaction volume (notice weekends and month-end)
SELECT txn_ts::date AS day, to_char(txn_ts, 'Dy') AS dow, count(*) AS txns,
       round(sum(amount) FILTER (WHERE direction = 'CR')) AS money_in,
       round(sum(amount) FILTER (WHERE direction = 'DR')) AS money_out
FROM core.transactions GROUP BY 1, 2 ORDER BY 1 DESC LIMIT 14;

-- 3. Data quality: find the dirty rows the generator planted
SELECT customer_id, email, phone, city FROM core.customers
WHERE email <> lower(trim(email)) OR email IS NULL OR phone LIKE '+94%' OR city = upper(city)
LIMIT 20;

-- 4. NPL ratio by product (a real bank KPI)
SELECT product,
       count(*) AS loans,
       round(100.0 * sum(outstanding) FILTER (WHERE status = 'NPL') / nullif(sum(outstanding), 0), 2) AS npl_ratio_pct
FROM core.loans WHERE status <> 'CLOSED' GROUP BY 1 ORDER BY 3 DESC;

-- 5. Window function practice: each customer's top-spending day
WITH daily AS (
  SELECT a.customer_id, t.txn_ts::date AS day, sum(t.amount) AS spent
  FROM core.transactions t JOIN core.accounts a USING (account_id)
  WHERE t.direction = 'DR' GROUP BY 1, 2
)
SELECT * FROM (
  SELECT *, row_number() OVER (PARTITION BY customer_id ORDER BY spent DESC) AS rn FROM daily
) x WHERE rn = 1 ORDER BY spent DESC LIMIT 10;

-- 6. After running `make simulate`: which customers changed today? (this is what SCD2 will capture)
SELECT customer_id, segment, risk_rating, city, created_at, updated_at
FROM core.customers WHERE updated_at > created_at ORDER BY updated_at DESC LIMIT 20;
