"""Create the initial history for the LankaBank source database.

Usage (from the project root):
    uv run python generator/generate_initial.py --customers 3000 --days 180 --reset

What it does:
  1. (optional) empties every core.* table
  2. creates branches, customers, accounts, loans
  3. creates `--days` days of transaction history ending yesterday
"""
import argparse
import random
import time
from datetime import date, datetime, timedelta

import numpy as np
from common import (
    ACCOUNT_TYPES,
    CITIES,
    LOAN_PRODUCTS,
    copy_rows,
    generate_transactions_for_day,
    get_conn,
    make_person,
    wchoice,
)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--customers", type=int, default=3000)
    p.add_argument("--days", type=int, default=180, help="days of transaction history")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--reset", action="store_true", help="truncate all tables first")
    return p.parse_args()


def reset(conn):
    conn.execute("""TRUNCATE core.transactions, core.loans, core.accounts,
                    core.customers, core.branches RESTART IDENTITY CASCADE""")
    print("  tables truncated")


def load_branches(conn) -> list[int]:
    rows = []
    for i, (city, district, province, weight) in enumerate(CITIES, start=1):
        # busy cities get more than one branch
        n_branches = 3 if weight >= 10 else 2 if weight >= 4 else 1
        for j in range(n_branches):
            suffix = "" if j == 0 else f" {['', 'North', 'South'][j]}"
            opened = date(2010, 1, 1) + timedelta(days=random.randint(0, 3650))
            rows.append((f"BR{i:02d}{j}", f"{city}{suffix} Branch", city, district, province, opened))
    copy_rows(conn, "core.branches",
              ["branch_code", "branch_name", "city", "district", "province", "opened_date"], rows)
    return [r[0] for r in conn.execute("SELECT branch_id FROM core.branches ORDER BY 1").fetchall()]


def main():
    args = parse_args()
    random.seed(args.seed)
    np.random.seed(args.seed)
    t0 = time.time()

    end_day = date.today() - timedelta(days=1)
    start_day = end_day - timedelta(days=args.days - 1)

    with get_conn() as conn:
        if args.reset:
            reset(conn)

        # ---------------- branches ----------------
        branch_ids = load_branches(conn)
        branch_city = dict(conn.execute("SELECT branch_id, city FROM core.branches").fetchall())
        print(f"  branches:     {len(branch_ids):>9,}")

        # ---------------- customers ----------------
        cust_rows = []
        for i in range(1, args.customers + 1):
            p = make_person()
            # 85% joined before the history window, 15% joined during it
            if random.random() < 0.85:
                joined = start_day - timedelta(days=random.randint(1, 5 * 365))
            else:
                joined = start_day + timedelta(days=random.randint(0, args.days - 1))
            joined_ts = datetime.combine(joined, datetime.min.time()) + timedelta(hours=random.randint(9, 16))
            # home branch: prefer a branch in the customer's city
            local = [b for b, c in branch_city.items() if c.lower() == p["city"].lower()]
            home = random.choice(local) if local else random.choice(branch_ids)
            cust_rows.append((f"C{i:08d}", p["first_name"], p["last_name"], p["gender"],
                              p["date_of_birth"], p["email"], p["phone"], p["city"], p["segment"],
                              p["risk_rating"], home, joined_ts, joined_ts))
        copy_rows(conn, "core.customers",
                  ["customer_code", "first_name", "last_name", "gender", "date_of_birth", "email",
                   "phone", "city", "segment", "risk_rating", "home_branch_id", "created_at", "updated_at"],
                  cust_rows)
        customers = conn.execute(
            "SELECT customer_id, home_branch_id, segment, created_at::date FROM core.customers").fetchall()
        print(f"  customers:    {len(customers):>9,}")

        # ---------------- accounts ----------------
        acct_rows, acct_no = [], 0
        for cid, branch, segment, joined in customers:
            n_accts = np.random.choice([1, 2, 3], p=[0.6, 0.3, 0.1])
            for _ in range(n_accts):
                acct_no += 1
                a_type = "CURRENT" if segment == "SME" and random.random() < 0.7 else wchoice(ACCOUNT_TYPES)
                opened = joined + timedelta(days=random.randint(0, 60))
                opened = min(opened, end_day)
                ts = datetime.combine(opened, datetime.min.time()) + timedelta(hours=10)
                acct_rows.append((f"{100000000000 + acct_no}", cid, branch, a_type, "LKR",
                                  "ACTIVE", opened, None, ts, ts))
        copy_rows(conn, "core.accounts",
                  ["account_number", "customer_id", "branch_id", "account_type", "currency", "status",
                   "opened_date", "closed_date", "created_at", "updated_at"], acct_rows)
        print(f"  accounts:     {len(acct_rows):>9,}")

        # ---------------- loans ----------------
        loan_rows, loan_no = [], 0
        for cid, branch, segment, joined in customers:
            if random.random() > (0.45 if segment == "SME" else 0.28):
                continue
            loan_no += 1
            product = "SME" if segment == "SME" and random.random() < 0.7 else \
                random.choices(["HOME", "VEHICLE", "PERSONAL"], weights=[0.2, 0.3, 0.5])[0]
            mu, sigma, (rlo, rhi), tenures = LOAN_PRODUCTS[product]
            principal = round(float(np.random.lognormal(mu, sigma)), -3)
            tenure = random.choice(tenures)
            disbursed = joined + timedelta(days=random.randint(30, 900))
            disbursed = min(disbursed, end_day)
            months_elapsed = max(0, (end_day - disbursed).days // 30)
            paid_frac = min(months_elapsed / tenure, 1.0)
            outstanding = round(principal * (1 - paid_frac), 2)
            dpd = int(np.random.choice([0, 0, 0, 0, 0, 0, 0, 0, 15, 35, 65, 95, 120]))
            status = "CLOSED" if outstanding == 0 else ("NPL" if dpd >= 90 else "ACTIVE")
            if status == "CLOSED":
                dpd = 0
            ts = datetime.combine(disbursed, datetime.min.time()) + timedelta(hours=11)
            loan_rows.append((f"LN{loan_no:010d}", cid, branch, product, principal,
                              round(random.uniform(rlo, rhi), 2), tenure, disbursed,
                              outstanding, dpd, status, ts, ts))
        copy_rows(conn, "core.loans",
                  ["loan_number", "customer_id", "branch_id", "product", "principal", "annual_rate",
                   "tenure_months", "disbursed_date", "outstanding", "days_past_due", "status",
                   "created_at", "updated_at"], loan_rows)
        print(f"  loans:        {len(loan_rows):>9,}")

        # ---------------- transactions (day by day) ----------------
        accts = conn.execute("""
            SELECT a.account_id, a.account_type, c.segment, a.opened_date
            FROM core.accounts a JOIN core.customers c USING (customer_id)""").fetchall()
        cols = ["account_id", "txn_ts", "txn_type", "channel", "direction", "amount",
                "description", "created_at"]
        total = 0
        day = start_day
        while day <= end_day:
            # accounts transact from the day AFTER they open (keeps txns after the customer's valid_from)
            open_accts = [(a, t, s) for a, t, s, o in accts if o < day]
            rows = ((*r, r[1] + timedelta(seconds=random.randint(1, 30)))
                    for r in generate_transactions_for_day(day, open_accts))
            total += copy_rows(conn, "core.transactions", cols, rows)
            day += timedelta(days=1)
        print(f"  transactions: {total:>9,}  ({start_day} -> {end_day})")

    print(f"Done in {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
