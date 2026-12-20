-- =====================================================================
-- LankaBank "core banking" SOURCE database (OLTP, normalised)
-- This mimics the operational system that a bank's ETL reads from.
-- It is NOT the warehouse. The warehouse (DuckDB + dbt) comes later.
-- =====================================================================
CREATE SCHEMA IF NOT EXISTS core;

CREATE TABLE IF NOT EXISTS core.branches (
    branch_id     SERIAL PRIMARY KEY,
    branch_code   VARCHAR(10)  NOT NULL UNIQUE,
    branch_name   VARCHAR(100) NOT NULL,
    city          VARCHAR(50)  NOT NULL,
    district      VARCHAR(50)  NOT NULL,
    province      VARCHAR(50)  NOT NULL,
    opened_date   DATE         NOT NULL,
    created_at    TIMESTAMP    NOT NULL DEFAULT now(),
    updated_at    TIMESTAMP    NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.customers (
    customer_id     SERIAL PRIMARY KEY,
    customer_code   VARCHAR(12)  NOT NULL UNIQUE,
    first_name      VARCHAR(50)  NOT NULL,
    last_name       VARCHAR(50)  NOT NULL,
    gender          CHAR(1)      NOT NULL,
    date_of_birth   DATE         NOT NULL,
    email           VARCHAR(120),
    phone           VARCHAR(20),
    city            VARCHAR(50)  NOT NULL,
    segment         VARCHAR(20)  NOT NULL,   -- RETAIL / PREMIER / SME
    risk_rating     VARCHAR(10)  NOT NULL,   -- LOW / MEDIUM / HIGH
    home_branch_id  INT          NOT NULL REFERENCES core.branches(branch_id),
    created_at      TIMESTAMP    NOT NULL DEFAULT now(),
    updated_at      TIMESTAMP    NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.accounts (
    account_id      SERIAL PRIMARY KEY,
    account_number  VARCHAR(16)  NOT NULL UNIQUE,
    customer_id     INT          NOT NULL REFERENCES core.customers(customer_id),
    branch_id       INT          NOT NULL REFERENCES core.branches(branch_id),
    account_type    VARCHAR(20)  NOT NULL,   -- SAVINGS / CURRENT / TERM_DEPOSIT
    currency        CHAR(3)      NOT NULL DEFAULT 'LKR',
    status          VARCHAR(10)  NOT NULL,   -- ACTIVE / DORMANT / CLOSED
    opened_date     DATE         NOT NULL,
    closed_date     DATE,
    created_at      TIMESTAMP    NOT NULL DEFAULT now(),
    updated_at      TIMESTAMP    NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS core.transactions (
    transaction_id  BIGSERIAL PRIMARY KEY,
    account_id      INT           NOT NULL REFERENCES core.accounts(account_id),
    txn_ts          TIMESTAMP     NOT NULL,
    txn_type        VARCHAR(20)   NOT NULL,  -- DEPOSIT / WITHDRAWAL / TRANSFER_IN / TRANSFER_OUT / POS / ATM / FEE / PROFIT
    channel         VARCHAR(10)   NOT NULL,  -- BRANCH / ATM / MOBILE / INTERNET / POS / SYSTEM
    direction       CHAR(2)       NOT NULL,  -- CR (money in) / DR (money out)
    amount          NUMERIC(14,2) NOT NULL CHECK (amount > 0),
    description     VARCHAR(120),
    created_at      TIMESTAMP     NOT NULL DEFAULT now()
);

-- Islamic banks call these "financing facilities", conventional banks "loans".
CREATE TABLE IF NOT EXISTS core.loans (
    loan_id         SERIAL PRIMARY KEY,
    loan_number     VARCHAR(16)   NOT NULL UNIQUE,
    customer_id     INT           NOT NULL REFERENCES core.customers(customer_id),
    branch_id       INT           NOT NULL REFERENCES core.branches(branch_id),
    product         VARCHAR(20)   NOT NULL,  -- HOME / VEHICLE / PERSONAL / SME
    principal       NUMERIC(14,2) NOT NULL,
    annual_rate     NUMERIC(5,2)  NOT NULL,
    tenure_months   INT           NOT NULL,
    disbursed_date  DATE          NOT NULL,
    outstanding     NUMERIC(14,2) NOT NULL,
    days_past_due   INT           NOT NULL DEFAULT 0,
    status          VARCHAR(10)   NOT NULL,  -- ACTIVE / CLOSED / NPL
    created_at      TIMESTAMP     NOT NULL DEFAULT now(),
    updated_at      TIMESTAMP     NOT NULL DEFAULT now()
);

-- Indexes that an incremental extractor will rely on
CREATE INDEX IF NOT EXISTS ix_txn_created   ON core.transactions(created_at);
CREATE INDEX IF NOT EXISTS ix_txn_ts        ON core.transactions(txn_ts);
CREATE INDEX IF NOT EXISTS ix_cust_updated  ON core.customers(updated_at);
CREATE INDEX IF NOT EXISTS ix_acct_updated  ON core.accounts(updated_at);
CREATE INDEX IF NOT EXISTS ix_loan_updated  ON core.loans(updated_at);
