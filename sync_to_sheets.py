"""
Mirror the tracker database into Google Sheets, one tab per month.

The app is the source of truth: each run rebuilds every month tab whose
transactions changed since the last sync (new, edited, deleted, or moved to a
different month). Unchanged months are not touched.

Usage:
    python sync_to_sheets.py                      # sync changed months
    python sync_to_sheets.py --full               # rebuild every month from the database
    python sync_to_sheets.py --refresh-summaries  # also rewrite totals on every month tab
"""
import hashlib
import json
import os
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime
from googleapiclient.discovery import build
from google.oauth2 import service_account
from dotenv import load_dotenv

from app import CATEGORIES

load_dotenv()

# ── Config ────────────────────────────────────────────────────────────────────
SHEET_ID = os.environ.get("SHEET_ID")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CREDENTIALS_FILE = os.path.join(BASE_DIR, "credentials.json")
DB_PATH = os.path.join(BASE_DIR, "data", "tracker.db")
# Remembers a fingerprint of each month's rows as of the last successful sync.
STATE_FILE = os.path.join(BASE_DIR, "data", "sync_state.json")
HEADERS = ["Date", "Location", "Amount", "Category", "Notes"]
# Transactions live in A:E (C = Amount, D = Category).
# Summary block sits in G:H (column F left blank as a gap).
SUMMARY_RANGE_START = "G1"
# ─────────────────────────────────────────────────────────────────────────────


# ── Local state ───────────────────────────────────────────────────────────────

def load_state():
    """Returns {tab_name: fingerprint} from the last successful sync."""
    if not os.path.exists(STATE_FILE):
        return {}
    with open(STATE_FILE) as f:
        return json.load(f)


def save_state(state):
    tmp = STATE_FILE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, indent=2, sort_keys=True)
    os.replace(tmp, STATE_FILE)


# ── Database ──────────────────────────────────────────────────────────────────

def get_all_transactions():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT id, date, name, amount, category, notes FROM transactions "
        "ORDER BY date ASC, id ASC"
    ).fetchall()
    conn.close()
    return rows


def row_values(row):
    return [row["date"], row["name"], row["amount"], row["category"], row["notes"] or ""]


def group_by_month(rows):
    """Returns {tab_name: [sheet row values]} e.g. {'January 2026': [...]}"""
    groups = defaultdict(list)
    for row in rows:
        tab = datetime.strptime(row["date"], "%Y-%m-%d").strftime("%B %Y")
        groups[tab].append(row_values(row))
    return groups


def fingerprint(values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


# ── Google Sheets ─────────────────────────────────────────────────────────────

def is_month_tab(tab_name):
    try:
        datetime.strptime(tab_name, "%B %Y")
        return True
    except ValueError:
        return False


def get_sheet_ids(service):
    sheet = service.spreadsheets().get(spreadsheetId=SHEET_ID).execute()
    return {s["properties"]["title"]: s["properties"]["sheetId"] for s in sheet["sheets"]}


def create_tab(service, tab_name):
    resp = service.spreadsheets().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={"requests": [{"addSheet": {"properties": {"title": tab_name}}}]}
    ).execute()
    print(f"  Created tab: {tab_name}")
    return resp["replies"][0]["addSheet"]["properties"]["sheetId"]


def write_transactions(service, tab_name, values):
    """Replace everything in A:E with the header row + the given rows."""
    service.spreadsheets().values().clear(
        spreadsheetId=SHEET_ID,
        range=f"'{tab_name}'!A:E",
        body={}
    ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=SHEET_ID,
        range=f"'{tab_name}'!A1",
        valueInputOption="USER_ENTERED",
        body={"values": [HEADERS] + values}
    ).execute()


def write_summary(service, tab_name, sheet_id):
    """Write Total Spent + per-category totals in G:H as live formulas."""
    values = [["Category", "Total"], ["Total Spent", "=SUM(C:C)"]]
    for cat in CATEGORIES:
        values.append([cat, f'=SUMIF(D:D,"{cat}",C:C)'])

    service.spreadsheets().values().update(
        spreadsheetId=SHEET_ID,
        range=f"'{tab_name}'!{SUMMARY_RANGE_START}",
        valueInputOption="USER_ENTERED",
        body={"values": values}
    ).execute()

    last_row = len(values)
    service.spreadsheets().batchUpdate(
        spreadsheetId=SHEET_ID,
        body={"requests": [
            # Bold header row and the Total Spent row
            {"repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 0, "endRowIndex": 2,
                          "startColumnIndex": 6, "endColumnIndex": 8},
                "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                "fields": "userEnteredFormat.textFormat.bold"
            }},
            # Currency format for the totals column
            {"repeatCell": {
                "range": {"sheetId": sheet_id, "startRowIndex": 1, "endRowIndex": last_row,
                          "startColumnIndex": 7, "endColumnIndex": 8},
                "cell": {"userEnteredFormat": {"numberFormat": {"type": "CURRENCY", "pattern": "$#,##0.00"}}},
                "fields": "userEnteredFormat.numberFormat"
            }},
        ]}
    ).execute()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    full = "--full" in sys.argv
    refresh_summaries = "--refresh-summaries" in sys.argv

    if not os.path.exists(CREDENTIALS_FILE):
        print(f"ERROR: credentials.json not found at {CREDENTIALS_FILE}")
        print("Follow the setup instructions to create a Google Service Account.")
        return

    if not SHEET_ID:
        print("ERROR: SHEET_ID is not set. Add it to your .env file.")
        return

    groups = group_by_month(get_all_transactions())
    current = {tab: fingerprint(values) for tab, values in groups.items()}
    state = {} if full else load_state()

    # Months whose rows changed (or are new), and months that no longer have any rows
    changed = [tab for tab in current if state.get(tab) != current[tab]]
    emptied = [tab for tab in state if tab not in current]

    if not changed and not emptied and not refresh_summaries:
        print("Nothing to sync — no changes since last run.")
        return

    creds = service_account.Credentials.from_service_account_file(
        CREDENTIALS_FILE,
        scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    service = build("sheets", "v4", credentials=creds)
    sheet_ids = get_sheet_ids(service)

    for tab in sorted(changed, key=lambda t: datetime.strptime(t, "%B %Y")):
        if tab not in sheet_ids:
            sheet_ids[tab] = create_tab(service, tab)
        write_transactions(service, tab, groups[tab])
        write_summary(service, tab, sheet_ids[tab])
        state[tab] = current[tab]
        save_state(state)  # save as we go so a failure part-way doesn't redo finished months
        print(f"  Synced {len(groups[tab])} row(s) → {tab}")

    for tab in emptied:
        # All of this month's transactions were deleted or moved: keep the tab, clear its rows
        if tab in sheet_ids:
            write_transactions(service, tab, [])
            write_summary(service, tab, sheet_ids[tab])
            print(f"  Cleared → {tab} (no transactions left)")
        del state[tab]
        save_state(state)

    if refresh_summaries:
        for tab, sheet_id in sheet_ids.items():
            if is_month_tab(tab) and tab not in changed and tab not in emptied:
                write_summary(service, tab, sheet_id)
                print(f"  Updated totals → {tab}")

    print(f"Done. {len(changed)} month(s) updated, {len(emptied)} month(s) cleared.")


if __name__ == "__main__":
    main()
