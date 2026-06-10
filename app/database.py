"""
Database layer — SQLite with sqlite3
Tables: customers, campaigns, flagged_reviews, audit_log
"""

import sqlite3
import pandas as pd
import os
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(os.path.dirname(os.path.abspath(__file__))).parent
DB_PATH  = BASE_DIR / "churn_intelligence.db"
DATA_DIR = BASE_DIR / "data"


def get_conn():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    """Create all tables and import scored customers."""
    conn = get_conn()
    c = conn.cursor()

    # ── customers table ───────────────────────────────────────────────────────
    c.execute("""
    CREATE TABLE IF NOT EXISTS customers (
        customer_id          TEXT PRIMARY KEY,
        city                 TEXT,
        age                  REAL,
        gender               TEXT,
        acquisition_channel  TEXT,
        has_app              INTEGER,
        is_loyalty_member    INTEGER,
        tenure_days          REAL,
        total_orders         REAL,
        total_spend          REAL,
        avg_order_value      REAL,
        recency_days         REAL,
        ticket_count         REAL,
        avg_csat             REAL,
        last_active_days     REAL,
        return_rate          REAL,
        churn_probability    REAL,
        churn_predicted      INTEGER,
        risk_label           TEXT,
        segment              TEXT,
        orders_last_30d      REAL,
        negative_ticket_pct  REAL,
        unresolved_tickets   REAL,
        updated_at           TEXT DEFAULT (datetime('now'))
    )
    """)

    # ── campaigns table ───────────────────────────────────────────────────────
    c.execute("""
    CREATE TABLE IF NOT EXISTS campaigns (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id      TEXT NOT NULL,
        campaign_type    TEXT NOT NULL,
        campaign_name    TEXT,
        discount_pct     INTEGER DEFAULT 0,
        notes            TEXT,
        status           TEXT DEFAULT 'pending',
        created_by       TEXT DEFAULT 'analyst',
        created_at       TEXT DEFAULT (datetime('now')),
        updated_at       TEXT DEFAULT (datetime('now')),
        FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
    )
    """)

    # ── flagged_reviews table ─────────────────────────────────────────────────
    c.execute("""
    CREATE TABLE IF NOT EXISTS flagged_reviews (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id  TEXT NOT NULL UNIQUE,
        reason       TEXT,
        priority     TEXT DEFAULT 'medium',
        status       TEXT DEFAULT 'open',
        assigned_to  TEXT DEFAULT 'unassigned',
        notes        TEXT,
        created_by   TEXT DEFAULT 'analyst',
        created_at   TEXT DEFAULT (datetime('now')),
        resolved_at  TEXT,
        FOREIGN KEY(customer_id) REFERENCES customers(customer_id)
    )
    """)

    # ── audit_log table ───────────────────────────────────────────────────────
    c.execute("""
    CREATE TABLE IF NOT EXISTS audit_log (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id  TEXT,
        action       TEXT NOT NULL,
        details      TEXT,
        performed_by TEXT DEFAULT 'analyst',
        performed_at TEXT DEFAULT (datetime('now'))
    )
    """)

    conn.commit()

    # ── Import scored customers if table is empty ──────────────────────────────
    count = c.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
    if count == 0:
        print("Importing scored customers into database...")
        df = pd.read_csv(DATA_DIR / "scored_customers.csv").fillna(0)
        df['updated_at'] = datetime.now().isoformat()
        df.to_sql('customers', conn, if_exists='append', index=False)
        print(f"Imported {len(df)} customers into database.")
    else:
        print(f"Database already has {count} customers.")

    conn.close()


def log_action(customer_id: str, action: str, details: str, performed_by: str = "analyst"):
    conn = get_conn()
    conn.execute(
        "INSERT INTO audit_log (customer_id, action, details, performed_by) VALUES (?,?,?,?)",
        (customer_id, action, details, performed_by)
    )
    conn.commit()
    conn.close()
