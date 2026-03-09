# Twilio Inactive Numbers Report

A web application that identifies Twilio phone numbers with no call or SMS activity across a parent account and all its subaccounts within a configurable time window.

---

## Features

### Account Discovery
- Authenticates with a Twilio parent account using Account SID and Auth Token
- Automatically discovers all subaccounts under the parent
- Skips suspended accounts to avoid unnecessary API errors

### Activity Detection
For each phone number found, four independent checks are performed against the Twilio API:
- Outbound calls (`from` the number)
- Inbound calls (`to` the number)
- Outbound SMS/MMS (`from` the number)
- Inbound SMS/MMS (`to` the number)

Each check uses `limit=1` so the API returns as soon as one record is found, minimising API call time. A number is marked **inactive** only if all four checks return no records within the selected time window.

### Real-Time Progress Streaming
- Results stream to the browser via **Server-Sent Events (SSE)** — no page refresh needed
- Live progress log with colour-coded messages (info, warning, error, inactive number found)
- Progress bar showing `checked / total numbers`
- Cancel button to abort a running scan

### Results Table
- Displays all inactive numbers with:
  - Phone number and friendly name
  - Account name, Account SID, and account type (Parent / Subaccount)
  - Capability badges: Voice, SMS, MMS
  - Date the number was provisioned
- Sort by any column (click column header)
- Live filter/search across number, name, account name, and Account SID

### Summary Statistics
After a scan completes, three summary counters are shown:
- Total inactive numbers found
- Total numbers checked
- Inactivity window (days)

### CSV Export
- One-click export of all inactive numbers to a dated CSV file
- Columns: Phone Number, Friendly Name, Account Name, Account SID, Account Type, Voice, SMS, MMS, Date Created

### Auth Token Protection
- Auth Token field is masked by default with a show/hide toggle

---

## Project Structure

```
Twilio_UsageAPI/
├── app.py              # Flask backend — Twilio API integration + SSE streaming
├── requirements.txt    # Python dependencies
├── start.sh            # Convenience script: starts Flask + ngrok together
└── templates/
    └── index.html      # Single-page frontend (HTML + CSS + JavaScript)
```

---

## Prerequisites

- Python 3.9+
- A Twilio account with Account SID and Auth Token
- [ngrok](https://ngrok.com) v3 installed and authenticated (for public access)

---

## Local Setup

**1. Install dependencies**

```bash
pip3 install -r requirements.txt
```

**2. Run the Flask app locally**

```bash
python3 app.py
```

The app will be available at `http://localhost:5001`.

---

## Public Deployment via ngrok

This project uses a reserved ngrok static domain (`your-domain.ngrok.io`).

### ngrok configuration (`~/.config/ngrok/ngrok.yml`)

```yaml
version: "3"
agent:
  authtoken: <your-ngrok-authtoken>

tunnels:
  twilio-usage-api:
    proto: http
    addr: 5001
    domain: your-domain.ngrok.io
```

> The static domain must be reserved in your [ngrok dashboard](https://dashboard.ngrok.com/domains) before use.

### Start everything with one command

```bash
./start.sh
```

This script:
1. Starts Flask on port 5001 in the background
2. Launches the ngrok tunnel pointing `your-domain.ngrok.io` → `localhost:5001`
3. On Ctrl+C, gracefully stops both processes

The app will be publicly accessible at **https://your-domain.ngrok.io**.

### Start services separately (two terminals)

```bash
# Terminal 1 — Flask
python3 app.py

# Terminal 2 — ngrok
ngrok start twilio-usage-api
```

### Monitor traffic

ngrok's local web inspector is available at `http://localhost:4040` while the tunnel is running.

---

## Usage

1. Open the app in a browser
2. Enter your Twilio **Account SID** and **Auth Token**
3. Set the **inactivity window** in days (default: 30)
4. Click **Run Report**
5. Watch the live progress log as each account and number is scanned
6. Review the results table when the scan completes
7. Click **Export CSV** to download the results

---

## Notes

- **Port 5000 is reserved by macOS ControlCenter (AirPlay Receiver)** on macOS Monterey and later. This app uses port 5001 to avoid that conflict.
- Scan time scales linearly with the number of phone numbers across all accounts. Each number requires up to 4 Twilio API calls.
- Credentials entered in the browser are sent only to the local Flask backend and from there directly to the Twilio API. They are never stored.
