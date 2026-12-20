"""Shared helpers for the LankaBank synthetic data generator.

Everything here is FAKE data. No real customers, no real bank data.
"""
import io
import os
import random
from datetime import date, datetime, timedelta

import numpy as np
import psycopg
from dotenv import load_dotenv

load_dotenv()

# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------
def get_conn() -> psycopg.Connection:
    return psycopg.connect(
        host=os.getenv("SOURCE_DB_HOST", "localhost"),
        port=int(os.getenv("SOURCE_DB_PORT", "5433")),
        dbname=os.getenv("SOURCE_DB_NAME", "corebank"),
        user=os.getenv("SOURCE_DB_USER", "bank"),
        password=os.getenv("SOURCE_DB_PASSWORD", "bank"),
    )


def copy_rows(conn: psycopg.Connection, table: str, columns: list[str], rows) -> int:
    """Bulk-load rows with Postgres COPY (much faster than INSERT per row)."""
    n = 0
    cols = ", ".join(columns)
    with conn.cursor() as cur:
        with cur.copy(f"COPY {table} ({cols}) FROM STDIN") as cp:
            for r in rows:
                cp.write_row(r)
                n += 1
    return n


# --------------------------------------------------------------------------
# Reference data (Sri Lanka flavoured)
# --------------------------------------------------------------------------
# (city, district, province, weight)  weight ~ how busy / populated
CITIES = [
    ("Colombo", "Colombo", "Western", 10),
    ("Dehiwala", "Colombo", "Western", 4),
    ("Maharagama", "Colombo", "Western", 3),
    ("Negombo", "Gampaha", "Western", 4),
    ("Gampaha", "Gampaha", "Western", 3),
    ("Kalutara", "Kalutara", "Western", 3),
    ("Panadura", "Kalutara", "Western", 2),
    ("Beruwala", "Kalutara", "Western", 2),
    ("Kandy", "Kandy", "Central", 5),
    ("Akurana", "Kandy", "Central", 2),
    ("Matale", "Matale", "Central", 1),
    ("Galle", "Galle", "Southern", 3),
    ("Matara", "Matara", "Southern", 2),
    ("Kurunegala", "Kurunegala", "North Western", 3),
    ("Puttalam", "Puttalam", "North Western", 1),
    ("Jaffna", "Jaffna", "Northern", 2),
    ("Batticaloa", "Batticaloa", "Eastern", 2),
    ("Kattankudy", "Batticaloa", "Eastern", 2),
    ("Trincomalee", "Trincomalee", "Eastern", 1),
    ("Ampara", "Ampara", "Eastern", 1),
    ("Anuradhapura", "Anuradhapura", "North Central", 1),
    ("Ratnapura", "Ratnapura", "Sabaragamuwa", 1),
    ("Badulla", "Badulla", "Uva", 1),
]

FIRST_NAMES_M = ["Mohamed", "Ahamed", "Fazil", "Rizwan", "Imran", "Kasun", "Nuwan", "Chamara",
                 "Dilshan", "Suresh", "Arun", "Prakash", "Ruwan", "Tharindu", "Nimal", "Kamal",
                 "Rifkhan", "Arshad", "Shehan", "Lahiru", "Kavinda", "Ishan", "Sajith", "Hasan"]
FIRST_NAMES_F = ["Fathima", "Aysha", "Shifna", "Rizna", "Nadeesha", "Dilini", "Sachini", "Kavya",
                 "Priya", "Nirosha", "Tharushi", "Ishara", "Hansini", "Amaya", "Zainab", "Rukshana",
                 "Shalini", "Anjali", "Malsha", "Hiruni", "Nuha", "Sanduni", "Maryam", "Kumari"]
LAST_NAMES = ["Perera", "Fernando", "Silva", "Jayasuriya", "Bandara", "Wickramasinghe", "Rathnayake",
              "Mohamed", "Iqbal", "Cader", "Marikar", "Lebbe", "Farook", "Rahuman", "Nizar",
              "Rajapaksha", "Kumarasinghe", "Sivakumar", "Selvaraj", "Navaratnam", "Herath",
              "Dissanayake", "Gunawardena", "Senanayake", "Ismail", "Hameed", "Raheem"]

SEGMENTS = (["RETAIL", "PREMIER", "SME"], [0.80, 0.08, 0.12])
RISK = (["LOW", "MEDIUM", "HIGH"], [0.70, 0.24, 0.06])

ACCOUNT_TYPES = (["SAVINGS", "CURRENT", "TERM_DEPOSIT"], [0.70, 0.18, 0.12])

# txn_type -> (direction, allowed channels, lognormal mean, lognormal sigma, relative frequency)
TXN_TYPES = {
    "DEPOSIT":      ("CR", ["BRANCH", "ATM"],              np.log(25000), 1.0, 0.12),
    "WITHDRAWAL":   ("DR", ["BRANCH"],                     np.log(30000), 1.0, 0.05),
    "ATM":          ("DR", ["ATM"],                        np.log(8000),  0.6, 0.20),
    "POS":          ("DR", ["POS"],                        np.log(4500),  0.9, 0.30),
    "TRANSFER_IN":  ("CR", ["MOBILE", "INTERNET"],         np.log(15000), 1.1, 0.12),
    "TRANSFER_OUT": ("DR", ["MOBILE", "INTERNET"],         np.log(12000), 1.1, 0.15),
    "FEE":          ("DR", ["SYSTEM"],                     np.log(150),   0.4, 0.04),
    "PROFIT":       ("CR", ["SYSTEM"],                     np.log(900),   1.2, 0.02),
}

LOAN_PRODUCTS = {
    # product: (principal lognormal mean, sigma, rate range, tenures)
    "HOME":     (np.log(8_000_000), 0.5, (11.0, 14.5), [120, 180, 240]),
    "VEHICLE":  (np.log(4_000_000), 0.4, (13.0, 17.0), [36, 48, 60]),
    "PERSONAL": (np.log(800_000),   0.6, (15.0, 21.0), [12, 24, 36, 48]),
    "SME":      (np.log(5_000_000), 0.8, (13.0, 18.0), [12, 24, 36, 60]),
}


def wchoice(options_weights):
    options, weights = options_weights
    return random.choices(options, weights=weights, k=1)[0]


def city_choice():
    c = random.choices(CITIES, weights=[w for *_, w in CITIES], k=1)[0]
    return c[0]


def make_person(rng_dirty: float = 0.03) -> dict:
    """Make one fake customer. A small % get messy data on purpose,
    so the dbt staging layer has real cleaning work to do."""
    gender = random.choice(["M", "F"])
    first = random.choice(FIRST_NAMES_M if gender == "M" else FIRST_NAMES_F)
    last = random.choice(LAST_NAMES)
    age_days = random.randint(18 * 365, 75 * 365)
    dob = date.today() - timedelta(days=age_days)
    email = f"{first}.{last}{random.randint(1, 999)}@example.com".lower()
    phone = f"07{random.choice('0124678')}{random.randint(1000000, 9999999)}"
    city = city_choice()

    # --- deliberate dirty data (real source systems are messy) ---
    if random.random() < rng_dirty:
        email = f"  {email.upper()} "          # whitespace + upper case
    if random.random() < rng_dirty:
        phone = "+94 " + phone[1:3] + " " + phone[3:]  # different phone format
    if random.random() < rng_dirty:
        city = city.upper()                     # inconsistent casing
    if random.random() < rng_dirty / 2:
        email = None                            # missing value

    return dict(first_name=first, last_name=last, gender=gender, date_of_birth=dob,
                email=email, phone=phone, city=city,
                segment=wchoice(SEGMENTS), risk_rating=wchoice(RISK))


def random_ts_on(day: date) -> datetime:
    """Random timestamp on a day, weighted toward business hours."""
    hour = int(np.clip(np.random.normal(13, 3.5), 0, 23))
    return datetime(day.year, day.month, day.day, hour,
                    random.randint(0, 59), random.randint(0, 59))


def generate_transactions_for_day(day: date, accounts: list[tuple[int, str, str]],
                                  base_rate: float = 0.9):
    """Yield transaction rows for one business day.

    accounts: list of (account_id, account_type, segment)
    base_rate: average transactions per active account per day
    """
    types = list(TXN_TYPES.keys())
    freqs = np.array([TXN_TYPES[t][4] for t in types])
    freqs = freqs / freqs.sum()

    # weekends are quieter; month-end (salary) is busier
    mult = 0.6 if day.weekday() >= 5 else 1.0
    if day.day >= 25:
        mult *= 1.3

    for account_id, acct_type, segment in accounts:
        if acct_type == "TERM_DEPOSIT":
            # term deposits barely move: only a monthly profit credit
            if day.day == 1:
                yield (account_id, random_ts_on(day).replace(hour=0, minute=5), "PROFIT",
                       "SYSTEM", "CR", round(float(np.random.lognormal(np.log(6000), 0.8)), 2),
                       "Monthly profit credit")
            continue

        seg_mult = {"RETAIL": 1.0, "PREMIER": 1.6, "SME": 2.5}[segment]
        n = np.random.poisson(base_rate * mult * seg_mult)
        for _ in range(n):
            t = np.random.choice(types, p=freqs)
            direction, channels, mu, sigma, _ = TXN_TYPES[t]
            amt = float(np.random.lognormal(mu, sigma)) * (3 if segment == "SME" else 1)
            ch = random.choice(channels)
            yield (account_id, random_ts_on(day), t, ch, direction,
                   round(max(amt, 10.0), 2), f"{t.replace('_', ' ').title()} via {ch.lower()}")
