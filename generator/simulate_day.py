"""Simulate ONE new business day in the core banking system.

Usage:
    uv run python generator/simulate_day.py            # next day after the latest transaction
    uv run python generator/simulate_day.py --days 3   # three days in a row

Each simulated day:
  - inserts new transactions                 -> tests INCREMENTAL loads (append-only)
  - onboards a few new customers + accounts  -> new rows in dimensions
  - CHANGES some existing customers          -> segment / risk / city changes = SCD Type 2 material
  - updates loans (days past due, outstanding, NPL status)
  - makes some accounts DORMANT or CLOSED

Changed rows get updated_at = <simulated day> 18:00, which is what the incremental extractor
and the dbt snapshot use to detect changes.
"""
import argparse
import random
from datetime import datetime, timedelta

import numpy as np
from common import (
    ACCOUNT_TYPES,
    RISK,
    SEGMENTS,
    city_choice,
    copy_rows,
    generate_transactions_for_day,
    get_conn,
    make_person,
    wchoice,
)


def simulate_one_day(conn):
    last = conn.execute("SELECT max(txn_ts)::date FROM core.transactions").fetchone()[0]
    if last is None:
        raise SystemExit("No transactions yet - run generate_initial.py first.")
    day = last + timedelta(days=1)
    # Business clock: the simulated day's end-of-day batch runs at 18:00.
    # Using the simulated date (not the wall clock) keeps updated_at, created_at
    # and txn_ts on the same timeline, which SCD2 joins depend on.
    now = datetime.combine(day, datetime.min.time()) + timedelta(hours=18)
    onboard_ts = datetime.combine(day, datetime.min.time()) + timedelta(hours=7)
    stats = {}

    # ---- 1. new customers (+1 account each) ----
    branch_ids = [r[0] for r in conn.execute("SELECT branch_id FROM core.branches").fetchall()]
    next_code = conn.execute("SELECT count(*) FROM core.customers").fetchone()[0] + 1
    n_new = np.random.poisson(6)
    for i in range(n_new):
        p = make_person()
        cid = conn.execute("""
            INSERT INTO core.customers (customer_code, first_name, last_name, gender, date_of_birth,
                email, phone, city, segment, risk_rating, home_branch_id, created_at, updated_at)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING customer_id""",
            (f"C{next_code + i:08d}", p["first_name"], p["last_name"], p["gender"], p["date_of_birth"],
             p["email"], p["phone"], p["city"], p["segment"], p["risk_rating"],
             random.choice(branch_ids), onboard_ts, onboard_ts)).fetchone()[0]
        acct_no = conn.execute("SELECT max(account_number)::bigint + 1 FROM core.accounts").fetchone()[0]
        conn.execute("""
            INSERT INTO core.accounts (account_number, customer_id, branch_id, account_type, currency,
                status, opened_date, created_at, updated_at)
            SELECT %s, %s, home_branch_id, %s, 'LKR', 'ACTIVE', %s, %s, %s
            FROM core.customers WHERE customer_id = %s""",
            (str(acct_no), cid, wchoice(ACCOUNT_TYPES), day, onboard_ts, onboard_ts, cid))
    stats["new_customers"] = n_new

    # ---- 2. customer attribute changes (SCD2 material) ----
    ids = [r[0] for r in conn.execute(
        "SELECT customer_id FROM core.customers ORDER BY random() LIMIT 15").fetchall()]
    for cid in ids:
        change = random.choice(["segment", "risk_rating", "city", "phone"])
        if change == "segment":
            val = wchoice(SEGMENTS)
        elif change == "risk_rating":
            val = wchoice(RISK)
        elif change == "city":
            val = city_choice()
        else:
            val = f"07{random.choice('0124678')}{random.randint(1000000, 9999999)}"
        conn.execute(f"UPDATE core.customers SET {change} = %s, updated_at = %s WHERE customer_id = %s",
                     (val, now, cid))
    stats["customers_changed"] = len(ids)

    # ---- 3. loan updates ----
    res = conn.execute("""
        UPDATE core.loans l SET
            days_past_due = CASE WHEN random() < 0.6 THEN 0 ELSE l.days_past_due + 1 END,
            outstanding   = GREATEST(l.outstanding - round((l.principal / l.tenure_months / 30)::numeric, 2), 0),
            updated_at    = %s
        WHERE l.loan_id IN (SELECT loan_id FROM core.loans WHERE status <> 'CLOSED'
                            ORDER BY random() LIMIT 40)""", (now,))
    stats["loans_updated"] = res.rowcount
    conn.execute("""
        UPDATE core.loans SET
            status = CASE WHEN outstanding = 0 THEN 'CLOSED'
                          WHEN days_past_due >= 90 THEN 'NPL' ELSE 'ACTIVE' END,
            updated_at = %s
        WHERE updated_at = %s""", (now, now))

    # ---- 4. some accounts go dormant / closed ----
    res = conn.execute("""
        UPDATE core.accounts SET
            status = CASE WHEN random() < 0.3 THEN 'CLOSED' ELSE 'DORMANT' END,
            updated_at = %s
        WHERE account_id IN (SELECT account_id FROM core.accounts WHERE status = 'ACTIVE'
                             ORDER BY random() LIMIT 3)""", (now,))
    conn.execute("UPDATE core.accounts SET closed_date = %s WHERE status = 'CLOSED' AND closed_date IS NULL",
                 (day,))
    stats["accounts_status_changed"] = res.rowcount

    # ---- 5. today's transactions (only ACTIVE accounts transact) ----
    accts = conn.execute("""
        SELECT a.account_id, a.account_type, c.segment
        FROM core.accounts a JOIN core.customers c USING (customer_id)
        WHERE a.status = 'ACTIVE' AND a.opened_date < %s""", (day,)).fetchall()
    rows = ((*r, r[1] + timedelta(seconds=random.randint(1, 30)))
            for r in generate_transactions_for_day(day, accts))
    stats["transactions"] = copy_rows(conn, "core.transactions",
        ["account_id", "txn_ts", "txn_type", "channel", "direction", "amount", "description", "created_at"],
        rows)

    conn.commit()
    print(f"Simulated {day}: " + ", ".join(f"{k}={v}" for k, v in stats.items()))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--days", type=int, default=1)
    args = p.parse_args()
    with get_conn() as conn:
        for _ in range(args.days):
            simulate_one_day(conn)


if __name__ == "__main__":
    main()
