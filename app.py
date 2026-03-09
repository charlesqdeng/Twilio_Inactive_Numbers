import json
import queue
import threading
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, render_template, request, stream_with_context
from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

app = Flask(__name__)


def get_all_accounts(client, root_sid):
    """
    Fetch the root account and all its subaccounts.
    client.api.accounts.list() returns all subaccounts of the authenticated account.
    Returns a list of dicts with sid, name, type, status.
    """
    results = []

    # Parent account
    parent = client.api.accounts(root_sid).fetch()
    results.append({
        "sid": parent.sid,
        "name": parent.friendly_name,
        "type": "Parent",
        "status": parent.status,
    })

    # All subaccounts (flat list — Twilio does not support nested subaccounts)
    try:
        for sub in client.api.accounts.list():
            if sub.sid != root_sid:
                results.append({
                    "sid": sub.sid,
                    "name": sub.friendly_name,
                    "type": "Subaccount",
                    "status": sub.status,
                })
    except TwilioRestException:
        pass

    return results


def has_activity(client, account_sid, phone_number, cutoff_dt):
    """
    Return True if the phone number had any call or message activity
    on or after cutoff_dt in the given account.
    Four checks: inbound calls, outbound calls, inbound SMS, outbound SMS.
    """
    # Outbound calls
    try:
        if client.api.accounts(account_sid).calls.list(
            from_=phone_number, start_time_after=cutoff_dt, limit=1
        ):
            return True
    except TwilioRestException:
        pass

    # Inbound calls
    try:
        if client.api.accounts(account_sid).calls.list(
            to=phone_number, start_time_after=cutoff_dt, limit=1
        ):
            return True
    except TwilioRestException:
        pass

    # Outbound messages
    try:
        if client.api.accounts(account_sid).messages.list(
            from_=phone_number, date_sent_after=cutoff_dt, limit=1
        ):
            return True
    except TwilioRestException:
        pass

    # Inbound messages
    try:
        if client.api.accounts(account_sid).messages.list(
            to=phone_number, date_sent_after=cutoff_dt, limit=1
        ):
            return True
    except TwilioRestException:
        pass

    return False


def run_analysis(account_sid, auth_token, days, progress_q):
    try:
        client = Client(account_sid, auth_token)
        cutoff_dt = datetime.now(timezone.utc) - timedelta(days=days)

        progress_q.put({"type": "progress", "message": "Connecting to Twilio..."})

        # Validate credentials
        try:
            parent = client.api.accounts(account_sid).fetch()
        except TwilioRestException as exc:
            progress_q.put({"type": "error", "message": f"Authentication failed: {exc.msg}"})
            return

        progress_q.put(
            {"type": "progress", "message": f"Connected to: {parent.friendly_name} ({account_sid})"}
        )

        # Discover accounts
        progress_q.put({"type": "progress", "message": "Discovering subaccounts..."})
        all_accounts = get_all_accounts(client, account_sid)

        sub_count = len(all_accounts) - 1
        progress_q.put(
            {
                "type": "progress",
                "message": f"Found {len(all_accounts)} account(s): 1 parent + {sub_count} subaccount(s)",
            }
        )

        inactive_numbers = []
        total_checked = 0
        total_numbers = 0

        for acc in all_accounts:
            if acc["status"] == "suspended":
                progress_q.put(
                    {"type": "progress", "message": f"  Skipping suspended account: {acc['name']} ({acc['sid']})"}
                )
                continue

            progress_q.put(
                {
                    "type": "progress",
                    "message": f"Scanning [{acc['type']}] {acc['name']} ({acc['sid']})...",
                }
            )

            try:
                numbers = client.api.accounts(acc["sid"]).incoming_phone_numbers.list()
            except TwilioRestException as exc:
                progress_q.put(
                    {"type": "warning", "message": f"  Could not list numbers for {acc['name']}: {exc.msg}"}
                )
                continue

            total_numbers += len(numbers)
            progress_q.put(
                {
                    "type": "progress",
                    "message": f"  Checking {len(numbers)} number(s) for activity since {cutoff_dt.strftime('%Y-%m-%d')}...",
                }
            )

            for num in numbers:
                total_checked += 1
                active = has_activity(client, acc["sid"], num.phone_number, cutoff_dt)

                if not active:
                    caps = num.capabilities or {}
                    inactive_numbers.append(
                        {
                            "phone_number": num.phone_number,
                            "friendly_name": num.friendly_name or num.phone_number,
                            "account_sid": acc["sid"],
                            "account_name": acc["name"],
                            "account_type": acc["type"],
                            "voice": bool(caps.get("voice")),
                            "sms": bool(caps.get("SMS")),
                            "mms": bool(caps.get("MMS")),
                            "date_created": str(num.date_created)[:10] if num.date_created else "N/A",
                        }
                    )

                progress_q.put(
                    {
                        "type": "number_result",
                        "phone_number": num.phone_number,
                        "active": active,
                        "checked": total_checked,
                        "total": total_numbers,
                    }
                )

        progress_q.put(
            {
                "type": "complete",
                "inactive_numbers": inactive_numbers,
                "total_numbers": total_numbers,
                "inactive_count": len(inactive_numbers),
                "days": days,
            }
        )

    except Exception as exc:  # noqa: BLE001
        progress_q.put({"type": "error", "message": str(exc)})


@app.route("/favicon.ico")
def favicon():
    return Response(status=204)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def analyze():
    data = request.get_json(force=True) or {}
    account_sid = (data.get("account_sid") or "").strip()
    auth_token = (data.get("auth_token") or "").strip()
    days_raw = data.get("days", 30)

    if not account_sid or not auth_token:
        return {"error": "account_sid and auth_token are required"}, 400

    try:
        days = max(1, int(days_raw))
    except (TypeError, ValueError):
        days = 30

    progress_q: queue.Queue = queue.Queue()

    thread = threading.Thread(
        target=run_analysis,
        args=(account_sid, auth_token, days, progress_q),
        daemon=True,
    )
    thread.start()

    def generate():
        while True:
            try:
                event = progress_q.get(timeout=120)
                yield f"data: {json.dumps(event)}\n\n"
                if event["type"] in ("complete", "error"):
                    break
            except queue.Empty:
                yield "data: {\"type\":\"ping\"}\n\n"

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    app.run(debug=True, port=5001)
