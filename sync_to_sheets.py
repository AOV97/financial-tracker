import os
import sqlite3
from collections import defaultdict
from datetime import datetime
from googleapiclient.discovery import build
from google.oauth2 import service_account
from dotenv import load_dotenv

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
SHEET_ID = os.environ.get("SHEET_ID")
CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")
DB_PATH = os.path.join(os.path.dirname(__file__), "data", "tracker.db")
LAST_SYNC_FILE = os.path.join(os.path.dirname(__file__), "data", "last_sync_id.txt")
HEADERS = ["Date", "Location", "Amount", "Category", "Notes"]
# ─────────────────────────────────────────────────────────────────────────────


def get_last_synced_id():
    if not os.path.exists(LAST_SYNC_FILE):
        return 0
    with open(LAST_SYNC_FILE) as f:
        return int(f.read().strip() or 0)


def save_last_synced_id(last_id):
    with open(LAST_SYNC_FILE, "w") as f:
        f.write(str(last_id))


def get_new_transactions(last_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.execute(
        "SELECT id, date, name, amount, category, notes FROM transactions "
        "WHERE id > ? ORDER BY id ASC",
        (last_id,)
    )
    rows = cur.fetchall()
    conn.close()
    return rows


def group_by_month(rows):
    """Returns {tab_name: [rows]} e.g. {'January 2026': [...]}"""
    groups = defaultdict(list)
    for row in rows:
        dt = datetime.strptime(row["date"], "%Y-%m-%d")
        tab = dt.strftime("%B %Y")   # e.g. "January 2026"
        groups[tab].append(row)
    return groups


def get_existing_tabs(service):
    sheet = service.spreadsheets().get(spreadsheetId=SHEET_ID).execute()
    return {s["properties"]["title"] for s in sheet["sheets"]}


def create_tab(service, tab_name):
    service.spreadsheets().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={"requests": [{"addSheet": {"properties": {"title": tab_name}}}]}
    ).execute()
    # Write header row
    service.spreadsheets().values().update(
        spreadsheetId=SHEET_ID,
        range=f"'{tab_name}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": [HEADERS]}
    ).execute()
    print(f"  Created tab: {tab_name}")


def append_rows_to_tab(service, tab_name, rows):
    values = [
        [row["date"], row["name"], row["amount"], row["category"], row["notes"]]
        for row in rows
    ]
    service.spreadsheets().values().append(
        spreadsheetId=SHEET_ID,
        range=f"'{tab_name}'!A:E",
        valueInputOption="USER_ENTERED",
        insertDataOption="INSERT_ROWS",
        body={"values": values}
    ).execute()


def main():
    if not os.path.exists(CREDENTIALS_FILE):
        print(f"ERROR: credentials.json not found at {CREDENTIALS_FILE}")
        print("Follow the setup instructions to create a Google Service Account.")
        return

    if not SHEET_ID:
        print("ERROR: SHEET_ID is not set. Add it to your .env file.")
        return

    last_id = get_last_synced_id()
    rows = get_new_transactions(last_id)

    if not rows:
        print("Nothing to sync — no new transactions since last run.")
        return

    creds = service_account.Credentials.from_service_account_file(
        CREDENTIALS_FILE,
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    service = build("sheets", "v4", credentials=creds)

    groups = group_by_month(rows)
    existing_tabs = get_existing_tabs(service)

    total = 0
    for tab_name, tab_rows in groups.items():
        if tab_name not in existing_tabs:
            create_tab(service, tab_name)
        append_rows_to_tab(service, tab_name, tab_rows)
        print(f"  Synced {len(tab_rows)} row(s) → {tab_name}")
        total += len(tab_rows)

    save_last_synced_id(rows[-1]["id"])
    print(f"Done. {total} transaction(s) synced.")


if __name__ == "__main__":
    main()
