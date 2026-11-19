import sqlite3
from flask import g, current_app


def get_db():
    if 'db' not in g:
        g.db = sqlite3.connect(
            current_app.config['DB_PATH'],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def init_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS transactions (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
            date       TEXT NOT NULL,
            name       TEXT NOT NULL,
            category   TEXT NOT NULL,
            amount     REAL NOT NULL,
            notes      TEXT DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_date     ON transactions(date);
        CREATE INDEX IF NOT EXISTS idx_category ON transactions(category);
    """)
    conn.commit()
    conn.close()


def insert_transaction(date, name, category, amount, notes=''):
    db = get_db()
    db.execute(
        "INSERT INTO transactions (date, name, category, amount, notes) VALUES (?, ?, ?, ?, ?)",
        (date, name, category, amount, notes)
    )
    db.commit()


def get_transaction(tx_id):
    return get_db().execute(
        "SELECT * FROM transactions WHERE id = ?", (tx_id,)
    ).fetchone()


def update_transaction(tx_id, date, name, category, amount, notes=''):
    db = get_db()
    db.execute(
        "UPDATE transactions SET date=?, name=?, category=?, amount=?, notes=? WHERE id=?",
        (date, name, category, amount, notes, tx_id)
    )
    db.commit()


def delete_transaction(tx_id):
    db = get_db()
    db.execute("DELETE FROM transactions WHERE id=?", (tx_id,))
    db.commit()


def get_recent_transactions(limit=10):
    return get_db().execute(
        "SELECT * FROM transactions ORDER BY date DESC, id DESC LIMIT ?", (limit,)
    ).fetchall()


def get_transactions(month=None, category=None):
    """Return transactions filtered by month (YYYY-MM) and/or category."""
    query = "SELECT * FROM transactions WHERE 1=1"
    params = []
    if month:
        query += " AND strftime('%Y-%m', date) = ?"
        params.append(month)
    if category:
        query += " AND category = ?"
        params.append(category)
    query += " ORDER BY date DESC, id DESC"
    return get_db().execute(query, params).fetchall()


def get_monthly_summary(month=None):
    """Return per-category totals for a given month (YYYY-MM), or all time if month is None."""
    query = "SELECT category, SUM(amount) as total FROM transactions"
    params = []
    if month:
        query += " WHERE strftime('%Y-%m', date) = ?"
        params.append(month)
    query += " GROUP BY category ORDER BY total DESC"
    return get_db().execute(query, params).fetchall()


def get_available_months():
    """Return list of distinct YYYY-MM strings that have transactions."""
    rows = get_db().execute(
        "SELECT DISTINCT strftime('%Y-%m', date) as month FROM transactions ORDER BY month DESC"
    ).fetchall()
    return [r['month'] for r in rows]
