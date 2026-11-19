# Financial Tracker

A self-hosted personal spending tracker built with Python Flask + SQLite.

---

## Setup

### 1. Clone the repo

```bash
git clone <your-repo-url>
cd financial-tracker
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv financial
source financial/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

```
SHEET_ID=your_google_sheet_id_here
SHEET_TAB=your_sheet_tab_name_here
```

---

## Google Sheets Sync Setup (one-time)

### Step 1 — Enable the Google Sheets API

1. Go to [console.cloud.google.com](https://console.cloud.google.com)
2. Create a new project (or select an existing one)
3. Go to **APIs & Services → Enable APIs & Services**
4. Search for **Google Sheets API** and enable it

### Step 2 — Create a Service Account

1. Go to **APIs & Services → Credentials → Create Credentials → Service Account**
2. Give it a name (e.g. `finance-sync`) and finish the wizard
3. Click the service account you just created
4. Go to the **Keys** tab → **Add Key → Create new key → JSON**
5. Download the file and save it as `credentials.json` in the project root

> `credentials.json` is gitignored and must never be committed.

### Step 3 — Share your Google Sheet with the service account

1. Open `credentials.json` and copy the `client_email` value
   (looks like `finance-sync@your-project.iam.gserviceaccount.com`)
2. Open your Google Sheet → **Share** → paste that email → set role to **Editor**

### Step 4 — Prepare your Google Sheet

Make sure row 1 of your sheet has these headers in order:

```
Date | Where Spent | Amount | Category | Notes
```

### Step 5 — Get your Sheet ID

From your Google Sheet URL:
```
https://docs.google.com/spreadsheets/d/SHEET_ID_IS_HERE/edit
```

Copy the ID and paste it into your `.env` file as `SHEET_ID`.

---

## Running the App

```bash
source financial/bin/activate
python run.py
```

App runs at `http://localhost:1120`.

To access it from another device on your Tailscale network, open:
```
http://<tailscale-ip>:1120
```

Find your Tailscale IP with:
```bash
tailscale ip
```

---

## Google Sheets Sync

Run manually to test:
```bash
python sync_to_sheets.py
```

The app is the source of truth: each run rebuilds every month tab whose transactions changed since the
last sync — new, **edited**, **deleted**, or moved to a different month. Unchanged months aren't touched.
A month whose transactions were all deleted keeps its tab, with the rows cleared. Tabs that aren't
month names (e.g. `Notes`) are never modified.

> Don't hand-edit columns A–E of a month tab — the next sync of that month will overwrite them.

What was last synced is tracked in `data/sync_state.json`. To force a rebuild of every month from the database:
```bash
python sync_to_sheets.py --full
```

Each month tab also gets a summary block in columns **G:H** — **Total Spent** plus a total for every
category. These are live `SUM`/`SUMIF` formulas, so they stay correct as rows are added or edited in the sheet.

To add or refresh the summary on every existing month tab (e.g. tabs created before this feature, or after adding
a new category), run:
```bash
python sync_to_sheets.py --refresh-summaries
```

### Automate weekly (every Sunday at 9am)

```bash
crontab -e
```

Add:
```
0 9 * * 0 cd /path/to/financial-tracker && financial/bin/python sync_to_sheets.py >> data/sync.log 2>&1
```

---

## Running as a Service on Ubuntu (NUC)

This keeps the app running in the background automatically, even after reboots or SSH disconnects.

### Step 1 — Find your Python path

```bash
which python
```

Note the full path (e.g. `/home/youruser/financial-tracker/financial/bin/python`).

### Step 2 — Create the service file

```bash
sudo nano /etc/systemd/system/financial-tracker.service
```

Paste the following (replace `/home/youruser/financial-tracker` with your actual path):

```ini
[Unit]
Description=Financial Tracker
After=network.target

[Service]
User=youruser
WorkingDirectory=/home/youruser/financial-tracker
ExecStart=/home/youruser/financial-tracker/financial/bin/python run.py
Restart=always

[Install]
WantedBy=multi-user.target
```

### Step 3 — Enable and start the service

```bash
sudo systemctl daemon-reload
sudo systemctl enable financial-tracker
sudo systemctl start financial-tracker
```

### Step 4 — Check it's running

```bash
sudo systemctl status financial-tracker
```

### Useful service commands

| Action | Command |
|---|---|
| Stop | `sudo systemctl stop financial-tracker` |
| Restart | `sudo systemctl restart financial-tracker` |
| View logs | `sudo journalctl -u financial-tracker -f` |

---

## Troubleshooting

### Port 1120 already in use

On macOS, AirPlay Receiver occupies port 1120 by default.

**Fix:** Go to **System Settings → General → AirDrop & Handoff** and turn off **AirPlay Receiver**.

Alternatively, change the port in `run.py`:
```python
app.run(debug=False, host='0.0.0.0', port=5001)
```
Then access the app at `http://localhost:5001`.

### Stopping the app

Press **Ctrl+C** in the terminal to shut down Flask and release the port.

### Killing a stuck port

If the app didn't stop cleanly and the port is still occupied:
```bash
kill $(lsof -t -i :1120)
```

---

## Data

The SQLite database is stored at `data/tracker.db` (gitignored, auto-created on first run).
